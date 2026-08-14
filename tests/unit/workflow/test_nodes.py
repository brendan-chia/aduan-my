"""Focused tests for each workflow node in isolation."""

import logging

import pytest
from tests.fakes.workflow import (
    StaticHybridRetriever,
    workflow_initial_state,
    workflow_retrieval_result,
)

from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.application.grounded_rag_models import ContextChunk, GroundedRagConfig
from aduan_my.application.language_model_schemas import DraftCitedComplaintResponse
from aduan_my.domain.retrieval import HybridRetrievalResult
from aduan_my.workflow.nodes.case_validation import validate_case_node
from aduan_my.workflow.nodes.citation_validation import validate_citations_node
from aduan_my.workflow.nodes.complaint_drafting import make_draft_complaint_node
from aduan_my.workflow.nodes.fact_extraction import make_extract_facts_node
from aduan_my.workflow.nodes.guidance_retrieval import make_retrieve_guidance_node
from aduan_my.workflow.state import (
    DisputeWorkflowState,
    WorkflowStateUpdate,
    validate_workflow_state,
)


def apply_update(state: DisputeWorkflowState, update: WorkflowStateUpdate) -> DisputeWorkflowState:
    """Apply one node update for isolated-node tests, including the event reducer."""

    return validate_workflow_state(
        {
            **state,
            **update,
            "events": [*state["events"], *update.get("events", [])],
        }
    )


def test_validate_case_node_returns_focused_update() -> None:
    update = validate_case_node(workflow_initial_state())

    assert update["validated"] is True
    assert update["evidence_complete"] is True
    assert update["missing_evidence_fields"] == []
    assert update["evidence_graph_summary"]["node_count"] == 2
    assert update["evidence_graph_summary"]["edge_count"] == 2
    assert update["events"] == [{"node": "validate_case", "status": "completed"}]


def test_extract_facts_node_uses_fake_llm_and_returns_primitives() -> None:
    node = make_extract_facts_node(DeterministicFakeLanguageModel())

    update = node(workflow_initial_state())

    assert update["extracted_facts"][0]["evidence_ids"] == ["synthetic-evidence-1"]
    assert update["events"] == [{"node": "extract_facts", "status": "completed"}]


def test_retrieve_guidance_node_returns_exact_context_and_diagnostics() -> None:
    retrieved = workflow_retrieval_result()
    node = make_retrieve_guidance_node(StaticHybridRetriever((retrieved,)), GroundedRagConfig())

    update = node(workflow_initial_state())

    context = ContextChunk.model_validate(update["context_chunks"][0])
    assert context.text == retrieved.text
    assert context.citation_token == "[SRC-001]"
    retrieval = HybridRetrievalResult.model_validate(update["retrieved_chunks"][0])
    assert retrieval.debug.fused_score == 0.03
    assert update["retrieval_attempts"] == 1
    assert update["attempted_queries"] == [workflow_initial_state()["question"]]
    assert update["retrieval_history"][0]["sufficient"] is True


def test_draft_complaint_node_uses_only_confirmed_facts_and_context() -> None:
    state = workflow_initial_state()
    retrieval_update = make_retrieve_guidance_node(
        StaticHybridRetriever((workflow_retrieval_result(),)), GroundedRagConfig()
    )(state)
    state = apply_update(state, retrieval_update)
    node = make_draft_complaint_node(DeterministicFakeLanguageModel())

    update = node(state)

    assert update["draft"] is not None
    draft = DraftCitedComplaintResponse.model_validate(update["draft"])
    assert draft.cited_claims[0].supporting_chunk_ids == ("[SRC-001]",)


def test_validate_citations_node_renders_only_after_verification() -> None:
    state = workflow_initial_state()
    state = apply_update(
        state,
        make_retrieve_guidance_node(
            StaticHybridRetriever((workflow_retrieval_result(),)), GroundedRagConfig()
        )(state),
    )
    state = apply_update(
        state,
        make_draft_complaint_node(DeterministicFakeLanguageModel())(state),
    )

    update = validate_citations_node(state)

    assert update["citations_valid"] is True
    assert update["citation_attempts"] == 1
    assert update["verified_answer"] is not None
    assert update["rendered_text"] is not None
    assert "[SRC-001]" in update["rendered_text"]


def test_workflow_events_never_log_evidence_contents(
    caplog: pytest.LogCaptureFixture,
) -> None:
    state = workflow_initial_state()
    secret_text = state["evidence"][0]["text"]

    with caplog.at_level(logging.INFO):
        validate_case_node(state)
        make_extract_facts_node(DeterministicFakeLanguageModel())(state)

    assert secret_text not in caplog.text
    assert "workflow_event node=validate_case status=completed" in caplog.text
