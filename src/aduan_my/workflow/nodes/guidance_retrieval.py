"""Workflow node for hybrid retrieval and bounded context construction."""

from aduan_my.application.grounded_rag import retrieve_grounding_context
from aduan_my.application.grounded_rag_models import GroundedRagConfig
from aduan_my.application.ports.retrieval import HybridRetrievalPort
from aduan_my.application.retrieval_sufficiency import assess_retrieval_sufficiency
from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import (
    DisputeWorkflowState,
    RetrievalAttemptState,
    WorkflowNode,
    WorkflowStateUpdate,
    model_to_json_object,
)


def make_retrieve_guidance_node(
    retriever: HybridRetrievalPort,
    config: GroundedRagConfig,
) -> WorkflowNode:
    """Bind retrieval dependencies and preserve only primitive results in state."""

    def retrieve_guidance_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
        query = state["current_query"]
        result = retrieve_grounding_context(
            query,
            retriever=retriever,
            config=config,
        )
        assessment = assess_retrieval_sufficiency(query, result, config)
        attempt_number = state["retrieval_attempts"] + 1
        retrieved_chunks = [model_to_json_object(chunk) for chunk in result.retrieved_chunks]
        context_chunks = [model_to_json_object(chunk) for chunk in result.context_chunks]
        attempt = RetrievalAttemptState(
            attempt=attempt_number,
            query=query,
            retrieved_chunks=retrieved_chunks,
            context_chunks=context_chunks,
            context_truncated=result.context_truncated,
            source_available=assessment.source_available,
            score_threshold_met=assessment.score_threshold_met,
            query_coverage=assessment.query_coverage,
            sufficient=assessment.sufficient,
            failure_reason=assessment.failure_reason,
        )
        update: WorkflowStateUpdate = {
            "attempted_queries": [*state["attempted_queries"], query],
            "retrieval_attempts": attempt_number,
            "retrieval_history": [*state["retrieval_history"], attempt],
            "retrieved_chunks": retrieved_chunks,
            "context_chunks": context_chunks,
            "context_truncated": result.context_truncated,
            "retrieval_sufficient": assessment.sufficient,
            "retrieval_failure_reason": assessment.failure_reason,
            "events": [
                workflow_event(
                    "retrieve_guidance", "completed" if assessment.sufficient else "abstained"
                )
            ],
        }
        return update

    return retrieve_guidance_node
