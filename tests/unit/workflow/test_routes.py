"""Truth-table tests for every pure corrective-workflow route."""

from tests.fakes.workflow import workflow_initial_state

from aduan_my.workflow.routes import (
    route_after_citation_validation,
    route_after_evidence_completeness,
    route_after_evidence_resume,
    route_after_retrieval_sufficiency,
    route_after_user_approval,
)
from aduan_my.workflow.state import DisputeWorkflowState, validate_workflow_state


def state_with(**updates: object) -> DisputeWorkflowState:
    """Build a validated state with selected routing signals."""

    return validate_workflow_state({**workflow_initial_state(), **updates})


def test_complete_evidence_routes_to_evidence_sufficient() -> None:
    assert route_after_evidence_completeness(state_with(evidence_complete=True)) == (
        "EVIDENCE_SUFFICIENT"
    )


def test_incomplete_evidence_routes_to_needs_evidence() -> None:
    assert (
        route_after_evidence_completeness(state_with(evidence_complete=False)) == "NEEDS_EVIDENCE"
    )


def test_repeated_valid_but_still_incomplete_evidence_routes_to_human_review() -> None:
    state = state_with(
        evidence_complete=False,
        evidence_resume_valid=True,
        evidence_resume_attempts=2,
    )
    assert route_after_evidence_completeness(state) == "HUMAN_REVIEW_REQUIRED"


def test_sufficient_retrieval_routes_to_drafting() -> None:
    state = state_with(retrieval_sufficient=True, retrieval_attempts=1)
    assert route_after_retrieval_sufficiency(state) == "RETRIEVAL_SUFFICIENT"


def test_first_weak_retrieval_routes_to_query_rewrite() -> None:
    state = state_with(retrieval_sufficient=False, retrieval_attempts=1)
    assert route_after_retrieval_sufficiency(state) == "REWRITE_QUERY"


def test_second_weak_retrieval_routes_to_human_research() -> None:
    state = state_with(retrieval_sufficient=False, retrieval_attempts=2)
    assert route_after_retrieval_sufficiency(state) == "HUMAN_RESEARCH_REQUIRED"


def test_valid_citations_route_to_user_approval() -> None:
    state = state_with(citations_valid=True, citation_attempts=1)
    assert route_after_citation_validation(state) == "USER_APPROVAL_REQUIRED"


def test_first_invalid_citations_route_to_regeneration() -> None:
    state = state_with(citations_valid=False, citation_attempts=1)
    assert route_after_citation_validation(state) == "REGENERATE_DRAFT"


def test_second_invalid_citations_route_to_human_review() -> None:
    state = state_with(citations_valid=False, citation_attempts=2)
    assert route_after_citation_validation(state) == "HUMAN_REVIEW_REQUIRED"


def test_valid_evidence_resume_routes_to_case_revalidation() -> None:
    assert route_after_evidence_resume(state_with(evidence_resume_valid=True)) == (
        "EVIDENCE_RECEIVED"
    )


def test_invalid_evidence_resume_routes_to_another_interrupt() -> None:
    assert route_after_evidence_resume(state_with(evidence_resume_valid=False)) == (
        "INVALID_EVIDENCE_RESUME"
    )


def test_approval_routes_to_manual_package_preparation() -> None:
    state = state_with(approval_resume_valid=True, approval_decision="approve")
    assert route_after_user_approval(state) == "PREPARE_COMPLAINT_PACKAGE"


def test_rejection_routes_to_safe_terminal() -> None:
    state = state_with(approval_resume_valid=True, approval_decision="reject")
    assert route_after_user_approval(state) == "USER_REJECTED"


def test_invalid_approval_routes_to_another_interrupt() -> None:
    state = state_with(approval_resume_valid=False, approval_decision=None)
    assert route_after_user_approval(state) == "INVALID_APPROVAL"
