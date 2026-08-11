"""Workflow node for structured dispute-fact extraction."""

from aduan_my.application.language_model_schemas import (
    EvidenceText,
    ExtractDisputeFactsRequest,
)
from aduan_my.application.ports.language_model import LanguageModelPort
from aduan_my.domain.enums import DisputeType
from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import (
    DisputeWorkflowState,
    WorkflowNode,
    WorkflowStateUpdate,
    model_to_json_object,
)


def make_extract_facts_node(language_model: LanguageModelPort) -> WorkflowNode:
    """Bind the LLM dependency outside graph state."""

    def extract_facts_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
        request = ExtractDisputeFactsRequest(
            dispute_type=DisputeType(state["dispute_type"]),
            evidence=tuple(EvidenceText.model_validate(item) for item in state["evidence"]),
        )
        response = language_model.extract_dispute_facts(request)
        return {
            "extracted_facts": [model_to_json_object(fact) for fact in response.facts],
            "events": [workflow_event("extract_facts", "completed")],
        }

    return extract_facts_node
