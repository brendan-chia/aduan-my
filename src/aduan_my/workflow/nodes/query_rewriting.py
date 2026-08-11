"""Bounded structured query-rewrite node."""

from aduan_my.application.language_model_schemas import (
    ConfirmedFact,
    RewriteRetrievalQueryRequest,
)
from aduan_my.application.ports.language_model import LanguageModelPort
from aduan_my.domain.enums import DisputeType
from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import DisputeWorkflowState, WorkflowNode, WorkflowStateUpdate


def make_rewrite_query_node(language_model: LanguageModelPort) -> WorkflowNode:
    """Bind the structured rewriter while leaving retry authority in pure routing."""

    def rewrite_query_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
        request = RewriteRetrievalQueryRequest(
            dispute_type=DisputeType(state["dispute_type"]),
            original_query=state["current_query"],
            confirmed_facts=tuple(
                ConfirmedFact.model_validate(item) for item in state["confirmed_facts"]
            ),
        )
        rewritten = language_model.rewrite_retrieval_query(request)
        return {
            "current_query": rewritten.rewritten_query,
            "events": [workflow_event("rewrite_query", "completed")],
        }

    return rewrite_query_node
