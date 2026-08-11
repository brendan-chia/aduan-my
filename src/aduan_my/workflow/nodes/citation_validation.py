"""Workflow node for deterministic citation verification and rendering."""

from aduan_my.application.grounded_rag import validate_and_render_grounded_draft
from aduan_my.application.grounded_rag_models import ContextChunk
from aduan_my.application.language_model_schemas import DraftCitedComplaintResponse
from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import (
    DisputeWorkflowState,
    WorkflowStateUpdate,
    model_to_json_object,
)


def validate_citations_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Validate supplied-token citations and adapt the result to primitive state."""

    attempt_number = state["citation_attempts"] + 1
    if state["draft"] is None:
        return {
            "citation_attempts": attempt_number,
            "citations_valid": False,
            "citation_failure_reason": "generation_failure",
            "events": [workflow_event("validate_citations", "abstained")],
        }
    draft = DraftCitedComplaintResponse.model_validate(state["draft"])
    context = tuple(ContextChunk.model_validate(item) for item in state["context_chunks"])
    validation = validate_and_render_grounded_draft(draft, context)
    if validation.abstention_reason is not None:
        return {
            "citation_attempts": attempt_number,
            "citations_valid": False,
            "citation_failure_reason": validation.abstention_reason.value,
            "events": [workflow_event("validate_citations", "abstained")],
        }
    if validation.answer is None or validation.rendered_text is None:
        raise RuntimeError("citation validation result is internally inconsistent")
    return {
        "citation_attempts": attempt_number,
        "citations_valid": True,
        "citation_failure_reason": None,
        "verified_answer": model_to_json_object(validation.answer),
        "rendered_text": validation.rendered_text,
        "events": [workflow_event("validate_citations", "completed")],
    }
