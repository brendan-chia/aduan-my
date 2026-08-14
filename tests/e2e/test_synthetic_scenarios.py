"""Fake-only end-to-end coverage for the three final synthetic scenarios."""

from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver

from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.llm.prompting import LanguageModelTask
from aduan_my.demo_scenarios import (
    SyntheticScenarioRetriever,
    contradictory_refused_refund_scenario,
    incomplete_non_delivery_scenario,
    successful_refused_refund_scenario,
)
from aduan_my.workflow.graph import DisputeWorkflowGraph, build_dispute_workflow
from aduan_my.workflow.runtime import resume_workflow, start_workflow
from aduan_my.workflow.state import JsonValue, validate_workflow_state


def _graph(model: DeterministicFakeLanguageModel | None = None) -> DisputeWorkflowGraph:
    return build_dispute_workflow(
        retriever=SyntheticScenarioRetriever(),
        language_model=model or DeterministicFakeLanguageModel(),
        checkpointer=InMemorySaver(),
    )


def test_successful_refused_refund_claim_reaches_manual_package() -> None:
    scenario = successful_refused_refund_scenario()
    graph = _graph()

    approval = start_workflow(graph, scenario.initial_state(), thread_id="e2e-refused-refund")

    assert approval.state["outcome"] == "USER_APPROVAL_REQUIRED"
    assert approval.state["citations_valid"] is True
    assert approval.state["rendered_text"] is not None
    assert approval.interrupted is True

    packaged = resume_workflow(
        graph,
        thread_id="e2e-refused-refund",
        resume_payload={"decision": "approve"},
    )

    assert packaged.completed is True
    assert packaged.state["outcome"] == "COMPLAINT_PACKAGE_READY"
    assert packaged.state["complaint_package"] is not None
    assert packaged.state["complaint_package"]["submission_status"] == "not_submitted"


def test_incomplete_non_delivery_claim_resumes_idempotently() -> None:
    scenario = incomplete_non_delivery_scenario()
    graph = _graph()
    thread_id = "e2e-non-delivery-resume"
    missing = start_workflow(graph, scenario.initial_state(), thread_id=thread_id)

    assert missing.state["outcome"] == "NEEDS_EVIDENCE"
    assert missing.interrupted is True
    resume_payload: JsonValue = {
        "evidence": [
            {
                "evidence_id": "synthetic-non-delivery-status-001",
                "text": "Synthetic carrier status: not delivered.",
            }
        ],
        "confirmed_facts": [
            {
                "name": "delivery_status",
                "value": "not delivered",
                "evidence_ids": ["synthetic-non-delivery-status-001"],
            }
        ],
    }

    approval = resume_workflow(graph, thread_id=thread_id, resume_payload=resume_payload)
    duplicate = resume_workflow(graph, thread_id=thread_id, resume_payload=resume_payload)

    assert approval.state["outcome"] == "USER_APPROVAL_REQUIRED"
    assert duplicate.state == approval.state
    assert duplicate.next_nodes == approval.next_nodes
    assert approval.state["evidence_resume_attempts"] == 1

    packaged = resume_workflow(
        graph,
        thread_id=thread_id,
        resume_payload={"decision": "approve"},
    )
    duplicate_package = resume_workflow(
        graph,
        thread_id=thread_id,
        resume_payload={"decision": "approve"},
    )

    assert packaged.state["outcome"] == "COMPLAINT_PACKAGE_READY"
    assert duplicate_package.state == packaged.state


def test_stale_resume_replay_is_ignored_after_a_different_resume() -> None:
    scenario = incomplete_non_delivery_scenario()
    graph = _graph()
    thread_id = "e2e-stale-resume"
    start_workflow(graph, scenario.initial_state(), thread_id=thread_id)
    first_payload: JsonValue = {
        "evidence": [
            {
                "evidence_id": "synthetic-non-delivery-extra-001",
                "text": "Synthetic carrier scan: shipment entered transit.",
            }
        ]
    }
    second_payload: JsonValue = {
        "evidence": [
            {
                "evidence_id": "synthetic-non-delivery-status-002",
                "text": "Synthetic carrier status: not delivered.",
            }
        ],
        "confirmed_facts": [
            {
                "name": "delivery_status",
                "value": "not delivered",
                "evidence_ids": ["synthetic-non-delivery-status-002"],
            }
        ],
    }

    still_missing = resume_workflow(
        graph,
        thread_id=thread_id,
        resume_payload=first_payload,
    )
    approval = resume_workflow(graph, thread_id=thread_id, resume_payload=second_payload)
    stale_duplicate = resume_workflow(
        graph,
        thread_id=thread_id,
        resume_payload=first_payload,
    )

    assert still_missing.state["outcome"] == "NEEDS_EVIDENCE"
    assert still_missing.state["evidence_resume_attempts"] == 1
    assert approval.state["outcome"] == "USER_APPROVAL_REQUIRED"
    assert stale_duplicate.state == approval.state
    assert stale_duplicate.state["approval_resume_attempts"] == 0


def test_contradictory_refused_refund_claim_stops_before_generation() -> None:
    scenario = contradictory_refused_refund_scenario()
    model = DeterministicFakeLanguageModel()
    result = start_workflow(
        _graph(model),
        scenario.initial_state(),
        thread_id="e2e-contradictory-refund",
    )

    assert result.state["outcome"] == "HUMAN_REVIEW_REQUIRED"
    assert result.completed is True
    assert result.state["abstention_reason"] == "contradictory_confirmed_evidence"
    assert result.state["evidence_graph_summary"]["conflicting_claim_ids"]
    assert model.call_count(LanguageModelTask.EXTRACT_DISPUTE_FACTS) == 0
    assert model.call_count(LanguageModelTask.DRAFT_CITED_COMPLAINT) == 0


def test_unsupported_dispute_type_is_a_safe_terminal_boundary() -> None:
    scenario = successful_refused_refund_scenario()
    invalid = validate_workflow_state({**scenario.initial_state(), "dispute_type": "chargeback"})
    model = DeterministicFakeLanguageModel()

    result = start_workflow(
        _graph(model),
        invalid,
        thread_id="e2e-unsupported-dispute",
    )

    assert result.state["outcome"] == "UNSUPPORTED_DISPUTE"
    assert result.completed is True
    assert result.state["abstention_reason"] == "unsupported_dispute_type"
    assert model.call_count(LanguageModelTask.EXTRACT_DISPUTE_FACTS) == 0
