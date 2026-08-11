"""Idempotent workflow node for manual complaint-package preparation."""

from aduan_my.application.grounded_rag_models import GroundedAnswer
from aduan_my.application.prepare_complaint_package import prepare_complaint_package
from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import (
    DisputeWorkflowState,
    WorkflowStateUpdate,
    model_to_json_object,
)


def prepare_complaint_package_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Prepare one deterministic package and never submit it."""

    if state["complaint_package"] is not None:
        return {
            "outcome": "COMPLAINT_PACKAGE_READY",
            "events": [workflow_event("prepare_complaint_package", "skipped")],
        }
    if state["rendered_text"] is None or state["verified_answer"] is None:
        raise RuntimeError("verified output is required before packaging")
    package = prepare_complaint_package(
        case_id=state["case_id"],
        rendered_text=state["rendered_text"],
        verified_answer=GroundedAnswer.model_validate(state["verified_answer"]),
    )
    return {
        "complaint_package": model_to_json_object(package),
        "outcome": "COMPLAINT_PACKAGE_READY",
        "events": [workflow_event("prepare_complaint_package", "completed")],
    }
