"""Dynamic human interrupts with validated, content-safe prompts."""

from langgraph.types import interrupt
from pydantic import ValidationError

from aduan_my.workflow.events import workflow_event
from aduan_my.workflow.resume import (
    ApprovalResumePayload,
    EvidenceResumePayload,
    merge_evidence_resume,
    resume_payload_fingerprint,
)
from aduan_my.workflow.state import DisputeWorkflowState, WorkflowStateUpdate


def await_missing_evidence_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Pause for synthetic evidence and merge a validated resume idempotently."""

    resumed_value = interrupt(
        {
            "interrupt_type": "missing_evidence",
            "schema_version": 1,
            "missing_fields": state["missing_evidence_fields"],
            "message": state["resume_error"] or "Provide the missing synthetic evidence.",
        }
    )
    fingerprint = resume_payload_fingerprint(resumed_value)
    attempt_number = state["evidence_resume_attempts"] + 1
    try:
        payload = EvidenceResumePayload.model_validate(resumed_value)
    except ValidationError:
        return {
            "evidence_resume_valid": False,
            "evidence_resume_attempts": attempt_number,
            "last_resume_fingerprint": fingerprint,
            "processed_resume_fingerprints": [
                *state["processed_resume_fingerprints"],
                fingerprint,
            ],
            "resume_error": "invalid_evidence_resume_payload",
            "events": [workflow_event("await_missing_evidence", "abstained")],
        }
    merged = merge_evidence_resume(state, payload)
    if merged is None:
        return {
            "evidence_resume_valid": False,
            "evidence_resume_attempts": attempt_number,
            "last_resume_fingerprint": fingerprint,
            "processed_resume_fingerprints": [
                *state["processed_resume_fingerprints"],
                fingerprint,
            ],
            "resume_error": "conflicting_or_unresolved_evidence_resume",
            "events": [workflow_event("await_missing_evidence", "abstained")],
        }
    evidence, confirmed_facts = merged
    return {
        "evidence": evidence,
        "confirmed_facts": confirmed_facts,
        "evidence_resume_valid": True,
        "evidence_resume_attempts": attempt_number,
        "last_resume_fingerprint": fingerprint,
        "processed_resume_fingerprints": [
            *state["processed_resume_fingerprints"],
            fingerprint,
        ],
        "resume_error": None,
        "outcome": "IN_PROGRESS",
        "events": [workflow_event("await_missing_evidence", "completed")],
    }


def await_user_approval_node(state: DisputeWorkflowState) -> WorkflowStateUpdate:
    """Pause after verified drafting and accept only approve or reject."""

    resumed_value = interrupt(
        {
            "interrupt_type": "final_user_approval",
            "schema_version": 1,
            "case_id": state["case_id"],
            "message": state["resume_error"] or "Approve the manual-use complaint package?",
            "submission_authorized": False,
        }
    )
    fingerprint = resume_payload_fingerprint(resumed_value)
    attempt_number = state["approval_resume_attempts"] + 1
    try:
        payload = ApprovalResumePayload.model_validate(resumed_value)
    except ValidationError:
        return {
            "approval_resume_valid": False,
            "approval_resume_attempts": attempt_number,
            "last_resume_fingerprint": fingerprint,
            "processed_resume_fingerprints": [
                *state["processed_resume_fingerprints"],
                fingerprint,
            ],
            "resume_error": "invalid_approval_resume_payload",
            "events": [workflow_event("await_user_approval", "abstained")],
        }
    return {
        "approval_resume_valid": True,
        "approval_resume_attempts": attempt_number,
        "last_resume_fingerprint": fingerprint,
        "processed_resume_fingerprints": [
            *state["processed_resume_fingerprints"],
            fingerprint,
        ],
        "approval_decision": payload.decision.value,
        "resume_error": None,
        "events": [workflow_event("await_user_approval", "completed")],
    }
