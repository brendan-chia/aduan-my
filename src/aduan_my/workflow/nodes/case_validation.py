"""Workflow node adapting primitive case state to domain validation."""

from datetime import datetime

from aduan_my.application.evidence_completeness import assess_evidence_completeness
from aduan_my.application.language_model_schemas import ConfirmedFact
from aduan_my.application.validate_case import validate_case_for_workflow
from aduan_my.domain.enums import DisputeType
from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import DisputeWorkflowState, WorkflowStateUpdate


def validate_case_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Validate one case and return only validation/event state updates."""

    evidence_ids = tuple(item["evidence_id"] for item in state["evidence"])
    confirmed_facts = tuple(ConfirmedFact.model_validate(item) for item in state["confirmed_facts"])
    dispute_type = DisputeType(state["dispute_type"])
    validate_case_for_workflow(
        case_id=state["case_id"],
        dispute_type=dispute_type,
        evidence_ids=evidence_ids,
        confirmed_facts=confirmed_facts,
        created_at=datetime.fromisoformat(state["created_at"]),
        updated_at=datetime.fromisoformat(state["updated_at"]),
    )
    completeness = assess_evidence_completeness(dispute_type, evidence_ids, confirmed_facts)
    return {
        "validated": True,
        "evidence_complete": completeness.complete,
        "missing_evidence_fields": list(completeness.missing_fact_names),
        "events": [workflow_event("validate_case", "completed")],
    }
