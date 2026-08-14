"""Terminal business-outcome nodes with no external side effects."""

from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.state import DisputeWorkflowState, WorkflowOutcome, WorkflowStateUpdate


def _outcome_update(outcome: WorkflowOutcome) -> WorkflowStateUpdate:
    return {
        "outcome": outcome,
        "events": [workflow_event(outcome, "completed")],
    }


def needs_evidence_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Stop until the user supplies the explicitly missing evidence."""

    del state
    return _outcome_update("NEEDS_EVIDENCE")


def unsupported_dispute_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Stop outside the closed MVP dispute taxonomy without stretching the claim."""

    del state
    return _outcome_update("UNSUPPORTED_DISPUTE")


def human_research_required_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Stop after bounded retrieval cannot establish sufficient guidance."""

    del state
    return _outcome_update("HUMAN_RESEARCH_REQUIRED")


def human_review_required_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Stop after bounded citation correction fails."""

    del state
    return _outcome_update("HUMAN_REVIEW_REQUIRED")


def user_approval_required_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Expose the verified draft for approval without submitting it anywhere."""

    del state
    return _outcome_update("USER_APPROVAL_REQUIRED")


def user_rejected_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Record rejection as a safe terminal state without packaging or submission."""

    del state
    return _outcome_update("USER_REJECTED")
