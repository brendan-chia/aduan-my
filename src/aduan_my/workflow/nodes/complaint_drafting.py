"""Workflow node for structured cited complaint drafting."""

from aduan_my.application.grounded_rag import build_grounded_draft_request
from aduan_my.application.grounded_rag_models import ContextChunk, GroundedRagRequest
from aduan_my.application.language_model_schemas import ConfirmedFact
from aduan_my.application.ports.language_model import LanguageModelPort
from aduan_my.domain.enums import DisputeType
from aduan_my.exceptions import LanguageModelError
from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import (
    DisputeWorkflowState,
    WorkflowNode,
    WorkflowStateUpdate,
    model_to_json_object,
)


def make_draft_complaint_node(language_model: LanguageModelPort) -> WorkflowNode:
    """Bind generation outside state for initial drafting and one regeneration."""

    def draft_complaint_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
        request = GroundedRagRequest(
            question=state["question"],
            dispute_type=DisputeType(state["dispute_type"]),
            confirmed_facts=tuple(
                ConfirmedFact.model_validate(item) for item in state["confirmed_facts"]
            ),
            requested_resolution=state["requested_resolution"],
        )
        context = tuple(ContextChunk.model_validate(item) for item in state["context_chunks"])
        try:
            draft = language_model.draft_cited_complaint(
                build_grounded_draft_request(request, context)
            )
        except LanguageModelError:
            return {
                "draft": None,
                "verified_answer": None,
                "rendered_text": None,
                "abstention_reason": "generation_failure",
                "events": [workflow_event("draft_complaint", "abstained")],
            }
        return {
            "draft": model_to_json_object(draft),
            "citations_valid": None,
            "citation_failure_reason": None,
            "verified_answer": None,
            "rendered_text": None,
            "events": [workflow_event("draft_complaint", "completed")],
        }

    return draft_complaint_node
