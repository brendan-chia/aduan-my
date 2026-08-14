"""Bounded corrective graph paths, topology, and safety tests."""

from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from tests.fakes.workflow import (
    SequencedHybridRetriever,
    StaticHybridRetriever,
    workflow_initial_state,
    workflow_retrieval_result,
)

from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.llm.prompting import LanguageModelTask
from aduan_my.application.language_model_schemas import DraftCitedComplaintResponse
from aduan_my.workflow.graph import (
    DisputeWorkflowGraph,
    build_dispute_workflow,
    render_workflow_mermaid,
)
from aduan_my.workflow.runtime import start_workflow
from aduan_my.workflow.state import (
    DisputeWorkflowState,
    validate_workflow_state,
    workflow_state_from_json,
    workflow_state_to_json,
)


def build_test_graph(
    *,
    retriever: StaticHybridRetriever | SequencedHybridRetriever | None = None,
    language_model: DeterministicFakeLanguageModel | None = None,
) -> DisputeWorkflowGraph:
    return build_dispute_workflow(
        retriever=retriever or StaticHybridRetriever((workflow_retrieval_result(),)),
        language_model=language_model or DeterministicFakeLanguageModel(),
        checkpointer=InMemorySaver(),
    )


def trace(state: DisputeWorkflowState) -> list[str]:
    """Return the content-free state-transition trace recorded by nodes."""

    return [event["node"] for event in state["events"]]


def uncited_draft_json() -> str:
    """Build a schema-valid draft that deterministic citation validation must reject."""

    return DraftCitedComplaintResponse(
        subject="Synthetic complaint",
        chronology=("Synthetic order was not delivered.",),
        issue_summary="Synthetic non-delivery dispute.",
        requested_resolution="Delivery or a refund.",
        cited_claims=(),
        evidence_ids=("synthetic-evidence-1",),
        disclaimer="Educational information only.",
    ).model_dump_json()


def test_successful_path_reaches_user_approval_required() -> None:
    result = start_workflow(
        build_test_graph(), workflow_initial_state(), thread_id="unit-successful"
    )
    final = result.state

    assert final["outcome"] == "USER_APPROVAL_REQUIRED"
    assert result.interrupted is True
    assert result.next_nodes == ("await_user_approval",)
    assert final["retrieval_attempts"] == 1
    assert final["citation_attempts"] == 1
    assert final["rendered_text"] is not None
    assert trace(final) == [
        "validate_case",
        "extract_facts",
        "retrieve_guidance",
        "draft_complaint",
        "validate_citations",
        "USER_APPROVAL_REQUIRED",
    ]
    assert workflow_state_from_json(workflow_state_to_json(final)) == final


def test_no_evidence_routes_to_needs_evidence() -> None:
    empty = validate_workflow_state(
        {**workflow_initial_state(), "evidence": [], "confirmed_facts": []}
    )

    result = start_workflow(build_test_graph(), empty, thread_id="unit-no-evidence")
    final = result.state

    assert final["outcome"] == "NEEDS_EVIDENCE"
    assert result.interrupted is True
    assert result.next_nodes == ("await_missing_evidence",)
    assert "supplied_evidence" in final["missing_evidence_fields"]
    assert final["retrieval_attempts"] == 0
    assert trace(final) == ["validate_case", "NEEDS_EVIDENCE"]


def test_weak_retrieval_is_rewritten_then_succeeds() -> None:
    retriever = SequencedHybridRetriever(((), (workflow_retrieval_result(),)))

    final = start_workflow(
        build_test_graph(retriever=retriever),
        workflow_initial_state(),
        thread_id="unit-rewrite-success",
    ).state

    assert final["outcome"] == "USER_APPROVAL_REQUIRED"
    assert final["retrieval_attempts"] == 2
    assert len(final["attempted_queries"]) == 2
    assert final["attempted_queries"][0] != final["attempted_queries"][1]
    assert [attempt["sufficient"] for attempt in final["retrieval_history"]] == [False, True]


def test_exhausted_retrieval_preserves_attempts_and_requires_human_research() -> None:
    retriever = SequencedHybridRetriever(((), ()))

    final = start_workflow(
        build_test_graph(retriever=retriever),
        workflow_initial_state(),
        thread_id="unit-retrieval-exhausted",
    ).state

    assert final["outcome"] == "HUMAN_RESEARCH_REQUIRED"
    assert final["retrieval_attempts"] == 2
    assert len(final["retrieval_history"]) == 2
    assert all(attempt["retrieved_chunks"] == [] for attempt in final["retrieval_history"])
    assert trace(final) == [
        "validate_case",
        "extract_facts",
        "retrieve_guidance",
        "rewrite_query",
        "retrieve_guidance",
        "HUMAN_RESEARCH_REQUIRED",
    ]


def test_invalid_citation_triggers_one_regeneration_then_succeeds() -> None:
    model = DeterministicFakeLanguageModel(
        {LanguageModelTask.DRAFT_CITED_COMPLAINT: (uncited_draft_json(),)}
    )

    final = start_workflow(
        build_test_graph(language_model=model),
        workflow_initial_state(),
        thread_id="unit-citation-regeneration",
    ).state

    assert final["outcome"] == "USER_APPROVAL_REQUIRED"
    assert final["citation_attempts"] == 2
    assert trace(final).count("draft_complaint") == 2
    assert trace(final).count("validate_citations") == 2


def test_second_citation_failure_requires_human_review() -> None:
    invalid = uncited_draft_json()
    model = DeterministicFakeLanguageModel(
        {LanguageModelTask.DRAFT_CITED_COMPLAINT: (invalid, invalid)}
    )

    final = start_workflow(
        build_test_graph(language_model=model),
        workflow_initial_state(),
        thread_id="unit-citation-exhausted",
    ).state

    assert final["outcome"] == "HUMAN_REVIEW_REQUIRED"
    assert final["citation_attempts"] == 2
    assert trace(final)[-1] == "HUMAN_REVIEW_REQUIRED"


def test_graph_contains_every_declared_business_edge_and_no_submission_edge() -> None:
    edges = {(edge.source, edge.target) for edge in build_test_graph().get_graph().edges}
    expected = {
        ("__start__", "validate_case"),
        ("validate_case", "extract_facts"),
        ("validate_case", "NEEDS_EVIDENCE"),
        ("validate_case", "HUMAN_REVIEW_REQUIRED"),
        ("validate_case", "UNSUPPORTED_DISPUTE"),
        ("extract_facts", "retrieve_guidance"),
        ("retrieve_guidance", "draft_complaint"),
        ("retrieve_guidance", "rewrite_query"),
        ("retrieve_guidance", "HUMAN_RESEARCH_REQUIRED"),
        ("rewrite_query", "retrieve_guidance"),
        ("draft_complaint", "validate_citations"),
        ("validate_citations", "draft_complaint"),
        ("validate_citations", "HUMAN_REVIEW_REQUIRED"),
        ("validate_citations", "USER_APPROVAL_REQUIRED"),
        ("NEEDS_EVIDENCE", "await_missing_evidence"),
        ("await_missing_evidence", "validate_case"),
        ("await_missing_evidence", "await_missing_evidence"),
        ("await_missing_evidence", "HUMAN_REVIEW_REQUIRED"),
        ("HUMAN_RESEARCH_REQUIRED", "__end__"),
        ("HUMAN_REVIEW_REQUIRED", "__end__"),
        ("USER_APPROVAL_REQUIRED", "await_user_approval"),
        ("await_user_approval", "prepare_complaint_package"),
        ("await_user_approval", "USER_REJECTED"),
        ("await_user_approval", "await_user_approval"),
        ("await_user_approval", "HUMAN_REVIEW_REQUIRED"),
        ("UNSUPPORTED_DISPUTE", "__end__"),
        ("prepare_complaint_package", "__end__"),
        ("USER_REJECTED", "__end__"),
    }
    node_ids = set(build_test_graph().get_graph().nodes)

    assert edges == expected
    assert all("submit" not in node.casefold() for node in node_ids)


def test_checked_in_mermaid_is_generated_from_real_graph() -> None:
    mermaid = render_workflow_mermaid(build_test_graph()).strip()
    document = Path("docs/STEP9_WORKFLOW.md").read_text(encoding="utf-8")

    assert f"```mermaid\n{mermaid}\n```" in document
