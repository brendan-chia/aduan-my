"""Construction of the bounded corrective AduanMY RAG workflow."""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from aduan_my.application.grounded_rag_models import GroundedRagConfig
from aduan_my.application.ports.language_model import LanguageModelPort
from aduan_my.application.ports.retrieval import HybridRetrievalPort
from aduan_my.workflow.nodes.case_validation import validate_case_node
from aduan_my.workflow.nodes.citation_validation import validate_citations_node
from aduan_my.workflow.nodes.complaint_drafting import make_draft_complaint_node
from aduan_my.workflow.nodes.fact_extraction import make_extract_facts_node
from aduan_my.workflow.nodes.guidance_retrieval import make_retrieve_guidance_node
from aduan_my.workflow.nodes.human_input import (
    await_missing_evidence_node,
    await_user_approval_node,
)
from aduan_my.workflow.nodes.outcomes import (
    human_research_required_node,
    human_review_required_node,
    needs_evidence_node,
    unsupported_dispute_node,
    user_approval_required_node,
    user_rejected_node,
)
from aduan_my.workflow.nodes.packaging import prepare_complaint_package_node
from aduan_my.workflow.nodes.query_rewriting import make_rewrite_query_node
from aduan_my.workflow.routes import (
    route_after_citation_validation,
    route_after_evidence_completeness,
    route_after_evidence_resume,
    route_after_retrieval_sufficiency,
    route_after_user_approval,
)
from aduan_my.workflow.state import DisputeWorkflowState

type DisputeWorkflowGraph = CompiledStateGraph[
    DisputeWorkflowState,
    None,
    DisputeWorkflowState,
    DisputeWorkflowState,
]

WORKFLOW_NODE_NAMES = (
    "validate_case",
    "extract_facts",
    "retrieve_guidance",
    "rewrite_query",
    "draft_complaint",
    "validate_citations",
    "NEEDS_EVIDENCE",
    "UNSUPPORTED_DISPUTE",
    "HUMAN_RESEARCH_REQUIRED",
    "HUMAN_REVIEW_REQUIRED",
    "USER_APPROVAL_REQUIRED",
    "await_missing_evidence",
    "await_user_approval",
    "prepare_complaint_package",
    "USER_REJECTED",
)


def build_dispute_workflow(
    *,
    retriever: HybridRetrievalPort,
    language_model: LanguageModelPort,
    checkpointer: BaseCheckpointSaver[str],
    rag_config: GroundedRagConfig | None = None,
) -> DisputeWorkflowGraph:
    """Bind dependencies and compile explicitly bounded correction paths."""

    config = rag_config or GroundedRagConfig()
    builder: StateGraph[
        DisputeWorkflowState,
        None,
        DisputeWorkflowState,
        DisputeWorkflowState,
    ] = StateGraph(DisputeWorkflowState)
    builder.add_node("validate_case", validate_case_node)
    builder.add_node(
        "extract_facts",
        make_extract_facts_node(language_model),
        input_schema=DisputeWorkflowState,
    )
    builder.add_node(
        "retrieve_guidance",
        make_retrieve_guidance_node(retriever, config),
        input_schema=DisputeWorkflowState,
    )
    builder.add_node(
        "rewrite_query",
        make_rewrite_query_node(language_model),
        input_schema=DisputeWorkflowState,
    )
    builder.add_node(
        "draft_complaint",
        make_draft_complaint_node(language_model),
        input_schema=DisputeWorkflowState,
    )
    builder.add_node("validate_citations", validate_citations_node)
    builder.add_node("NEEDS_EVIDENCE", needs_evidence_node)
    builder.add_node("UNSUPPORTED_DISPUTE", unsupported_dispute_node)
    builder.add_node("HUMAN_RESEARCH_REQUIRED", human_research_required_node)
    builder.add_node("HUMAN_REVIEW_REQUIRED", human_review_required_node)
    builder.add_node("USER_APPROVAL_REQUIRED", user_approval_required_node)
    builder.add_node("await_missing_evidence", await_missing_evidence_node)
    builder.add_node("await_user_approval", await_user_approval_node)
    builder.add_node("prepare_complaint_package", prepare_complaint_package_node)
    builder.add_node("USER_REJECTED", user_rejected_node)

    builder.add_edge(START, "validate_case")
    builder.add_conditional_edges(
        "validate_case",
        route_after_evidence_completeness,
        {
            "EVIDENCE_SUFFICIENT": "extract_facts",
            "NEEDS_EVIDENCE": "NEEDS_EVIDENCE",
            "HUMAN_REVIEW_REQUIRED": "HUMAN_REVIEW_REQUIRED",
            "UNSUPPORTED_DISPUTE": "UNSUPPORTED_DISPUTE",
        },
    )
    builder.add_edge("extract_facts", "retrieve_guidance")
    builder.add_conditional_edges(
        "retrieve_guidance",
        route_after_retrieval_sufficiency,
        {
            "RETRIEVAL_SUFFICIENT": "draft_complaint",
            "REWRITE_QUERY": "rewrite_query",
            "HUMAN_RESEARCH_REQUIRED": "HUMAN_RESEARCH_REQUIRED",
        },
    )
    builder.add_edge("rewrite_query", "retrieve_guidance")
    builder.add_edge("draft_complaint", "validate_citations")
    builder.add_conditional_edges(
        "validate_citations",
        route_after_citation_validation,
        {
            "REGENERATE_DRAFT": "draft_complaint",
            "HUMAN_REVIEW_REQUIRED": "HUMAN_REVIEW_REQUIRED",
            "USER_APPROVAL_REQUIRED": "USER_APPROVAL_REQUIRED",
        },
    )
    builder.add_edge("NEEDS_EVIDENCE", "await_missing_evidence")
    builder.add_conditional_edges(
        "await_missing_evidence",
        route_after_evidence_resume,
        {
            "EVIDENCE_RECEIVED": "validate_case",
            "INVALID_EVIDENCE_RESUME": "await_missing_evidence",
            "HUMAN_REVIEW_REQUIRED": "HUMAN_REVIEW_REQUIRED",
        },
    )
    builder.add_edge("HUMAN_RESEARCH_REQUIRED", END)
    builder.add_edge("HUMAN_REVIEW_REQUIRED", END)
    builder.add_edge("USER_APPROVAL_REQUIRED", "await_user_approval")
    builder.add_conditional_edges(
        "await_user_approval",
        route_after_user_approval,
        {
            "PREPARE_COMPLAINT_PACKAGE": "prepare_complaint_package",
            "USER_REJECTED": "USER_REJECTED",
            "INVALID_APPROVAL": "await_user_approval",
            "HUMAN_REVIEW_REQUIRED": "HUMAN_REVIEW_REQUIRED",
        },
    )
    builder.add_edge("UNSUPPORTED_DISPUTE", END)
    builder.add_edge("prepare_complaint_package", END)
    builder.add_edge("USER_REJECTED", END)
    return builder.compile(checkpointer=checkpointer, name="aduanmy_dispute_workflow")


def render_workflow_mermaid(graph: DisputeWorkflowGraph) -> str:
    """Generate Mermaid directly from the compiled graph definition."""

    return graph.get_graph().draw_mermaid()
