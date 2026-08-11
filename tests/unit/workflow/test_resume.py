"""Validated human resume contracts and idempotent state merges."""

import pytest
from pydantic import ValidationError
from tests.fakes.workflow import workflow_initial_state

from aduan_my.workflow.resume import (
    ApprovalResumePayload,
    EvidenceResumePayload,
    merge_evidence_resume,
)
from aduan_my.workflow.state import validate_workflow_state


def evidence_payload() -> EvidenceResumePayload:
    """Build one valid synthetic evidence correction."""

    return EvidenceResumePayload.model_validate(
        {
            "evidence": [
                {
                    "evidence_id": "synthetic-evidence-2",
                    "text": "Synthetic delivery status remains undelivered.",
                }
            ],
            "confirmed_facts": [
                {
                    "name": "delivery_status",
                    "value": "Synthetic delivery status remains undelivered.",
                    "evidence_ids": ["synthetic-evidence-2"],
                }
            ],
        }
    )


def test_reapplying_same_evidence_resume_produces_same_state() -> None:
    initial = workflow_initial_state()
    first = merge_evidence_resume(initial, evidence_payload())
    assert first is not None
    evidence, facts = first
    resumed = validate_workflow_state({**initial, "evidence": evidence, "confirmed_facts": facts})

    second = merge_evidence_resume(resumed, evidence_payload())

    assert second == first


def test_conflicting_text_for_existing_evidence_id_is_rejected() -> None:
    payload = EvidenceResumePayload.model_validate(
        {
            "evidence": [
                {
                    "evidence_id": "synthetic-evidence-1",
                    "text": "Contradictory replacement text must not overwrite the original.",
                }
            ]
        }
    )

    assert merge_evidence_resume(workflow_initial_state(), payload) is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"decision": "maybe"},
        {"decision": "approve", "unexpected": True},
    ],
)
def test_invalid_approval_resume_payload_is_rejected(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ApprovalResumePayload.model_validate(payload)
