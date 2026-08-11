"""Pure, deterministic route functions for the bounded corrective workflow."""

from typing import Literal

from aduan_my.workflow.state import DisputeWorkflowState

MAX_RETRIEVAL_ATTEMPTS = 2
MAX_CITATION_ATTEMPTS = 2

type EvidenceRoute = Literal["EVIDENCE_SUFFICIENT", "NEEDS_EVIDENCE"]
type RetrievalRoute = Literal["RETRIEVAL_SUFFICIENT", "REWRITE_QUERY", "HUMAN_RESEARCH_REQUIRED"]
type CitationRoute = Literal["REGENERATE_DRAFT", "HUMAN_REVIEW_REQUIRED", "USER_APPROVAL_REQUIRED"]
type EvidenceResumeRoute = Literal["EVIDENCE_RECEIVED", "INVALID_EVIDENCE_RESUME"]
type ApprovalRoute = Literal["PREPARE_COMPLAINT_PACKAGE", "USER_REJECTED", "INVALID_APPROVAL"]


def route_after_evidence_completeness(state: DisputeWorkflowState) -> EvidenceRoute:
    """Continue only when deterministic evidence requirements are complete."""

    return "EVIDENCE_SUFFICIENT" if state["evidence_complete"] else "NEEDS_EVIDENCE"


def route_after_retrieval_sufficiency(state: DisputeWorkflowState) -> RetrievalRoute:
    """Accept retrieval, correct once, or stop for human research."""

    if state["retrieval_sufficient"]:
        return "RETRIEVAL_SUFFICIENT"
    if state["retrieval_attempts"] < MAX_RETRIEVAL_ATTEMPTS:
        return "REWRITE_QUERY"
    return "HUMAN_RESEARCH_REQUIRED"


def route_after_citation_validation(state: DisputeWorkflowState) -> CitationRoute:
    """Approve valid citations, regenerate once, or require human review."""

    if state["citations_valid"]:
        return "USER_APPROVAL_REQUIRED"
    if state["citation_attempts"] < MAX_CITATION_ATTEMPTS:
        return "REGENERATE_DRAFT"
    return "HUMAN_REVIEW_REQUIRED"


def route_after_evidence_resume(state: DisputeWorkflowState) -> EvidenceResumeRoute:
    """Revalidate a case after valid evidence or re-prompt after invalid input."""

    return "EVIDENCE_RECEIVED" if state["evidence_resume_valid"] else "INVALID_EVIDENCE_RESUME"


def route_after_user_approval(state: DisputeWorkflowState) -> ApprovalRoute:
    """Package only explicit approval; rejection and invalid input remain safe."""

    if not state["approval_resume_valid"]:
        return "INVALID_APPROVAL"
    if state["approval_decision"] == "approve":
        return "PREPARE_COMPLAINT_PACKAGE"
    return "USER_REJECTED"
