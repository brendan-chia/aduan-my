"""Workflow node adapting primitive case state to domain validation."""

from datetime import datetime

from aduan_my.application.evidence_completeness import assess_evidence_completeness
from aduan_my.application.evidence_graph import summarize_workflow_evidence
from aduan_my.application.language_model_schemas import ConfirmedFact, EvidenceText
from aduan_my.application.validate_case import validate_case_for_workflow
from aduan_my.domain.enums import DisputeType
from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import DisputeWorkflowState, WorkflowStateUpdate, model_to_json_object


def validate_case_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Validate one case and return only validation/event state updates."""

    try:
        dispute_type = DisputeType(state["dispute_type"])
    except ValueError:
        return {
            "validated": False,
            "outcome": "UNSUPPORTED_DISPUTE",
            "abstention_reason": "unsupported_dispute_type",
            "events": [workflow_event("validate_case", "abstained")],
        }
    evidence = tuple(EvidenceText.model_validate(item) for item in state["evidence"])
    evidence_ids = tuple(item.evidence_id for item in evidence)
    confirmed_facts = tuple(ConfirmedFact.model_validate(item) for item in state["confirmed_facts"])
    validate_case_for_workflow(
        case_id=state["case_id"],
        dispute_type=dispute_type,
        evidence_ids=evidence_ids,
        confirmed_facts=confirmed_facts,
        created_at=datetime.fromisoformat(state["created_at"]),
        updated_at=datetime.fromisoformat(state["updated_at"]),
    )
    completeness = assess_evidence_completeness(dispute_type, evidence_ids, confirmed_facts)
    graph_summary = summarize_workflow_evidence(
        evidence=evidence,
        confirmed_facts=confirmed_facts,
    )
    has_conflict = bool(
        graph_summary.conflicting_claim_ids or graph_summary.conflicting_merchant_statement_ids
    )
    update: WorkflowStateUpdate = {
        "validated": True,
        "evidence_complete": completeness.complete,
        "evidence_graph_summary": model_to_json_object(graph_summary),
        "missing_evidence_fields": list(completeness.missing_fact_names),
        "events": [workflow_event("validate_case", "completed")],
    }
    if has_conflict and completeness.complete:
        update["outcome"] = "HUMAN_REVIEW_REQUIRED"
        update["abstention_reason"] = "contradictory_confirmed_evidence"
        update["events"] = [workflow_event("validate_case", "abstained")]
    return update
