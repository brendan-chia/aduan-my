"""Dispute case aggregate and explicit lifecycle rules."""

from __future__ import annotations

from decimal import Decimal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from aduan_my.domain.enums import CaseStatus, DisputeType
from aduan_my.domain.model import DomainModel
from aduan_my.exceptions import InvalidStateTransitionError

_TERMINAL_STATUSES = frozenset(
    {
        CaseStatus.APPROVED_FOR_MANUAL_USE,
        CaseStatus.REJECTED,
        CaseStatus.ABSTAINED,
        CaseStatus.FAILED,
    }
)

_ALLOWED_TRANSITIONS: dict[CaseStatus, frozenset[CaseStatus]] = {
    CaseStatus.INTAKE: frozenset({CaseStatus.AWAITING_EVIDENCE_CONFIRMATION, CaseStatus.FAILED}),
    CaseStatus.AWAITING_EVIDENCE_CONFIRMATION: frozenset(
        {CaseStatus.EVIDENCE_CONFIRMED, CaseStatus.MISSING_EVIDENCE, CaseStatus.REJECTED}
    ),
    CaseStatus.MISSING_EVIDENCE: frozenset(
        {CaseStatus.AWAITING_EVIDENCE_CONFIRMATION, CaseStatus.ABSTAINED}
    ),
    CaseStatus.EVIDENCE_CONFIRMED: frozenset(
        {CaseStatus.RETRIEVING_GUIDANCE, CaseStatus.ABSTAINED}
    ),
    CaseStatus.RETRIEVING_GUIDANCE: frozenset({CaseStatus.DRAFTING, CaseStatus.ABSTAINED}),
    CaseStatus.DRAFTING: frozenset({CaseStatus.AWAITING_DRAFT_APPROVAL, CaseStatus.ABSTAINED}),
    CaseStatus.AWAITING_DRAFT_APPROVAL: frozenset(
        {CaseStatus.DRAFTING, CaseStatus.APPROVED_FOR_MANUAL_USE, CaseStatus.REJECTED}
    ),
    CaseStatus.APPROVED_FOR_MANUAL_USE: frozenset(),
    CaseStatus.REJECTED: frozenset(),
    CaseStatus.ABSTAINED: frozenset(),
    CaseStatus.FAILED: frozenset(),
}


class DisputeCase(DomainModel):
    """Synthetic dispute metadata with a controlled, submission-free lifecycle."""

    case_id: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    dispute_type: DisputeType
    status: CaseStatus = CaseStatus.INTAKE
    disputed_amount: Decimal | None = Field(default=None, gt=Decimal("0"), decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    evidence_ids: tuple[str, ...] = ()
    created_at: AwareDatetime
    updated_at: AwareDatetime
    closed_at: AwareDatetime | None = None

    @field_validator("disputed_amount", mode="before")
    @classmethod
    def amount_must_not_be_float(cls, value: object) -> object:
        if isinstance(value, float):
            raise ValueError("money must not be supplied as float")
        return value

    @model_validator(mode="after")
    def validate_case_state(self) -> DisputeCase:
        if (self.disputed_amount is None) != (self.currency is None):
            raise ValueError("disputed_amount and currency must be supplied together")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at must not precede created_at")
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("evidence_ids must be unique")
        if self.status in _TERMINAL_STATUSES and self.closed_at is None:
            raise ValueError("terminal cases require closed_at")
        if self.status not in _TERMINAL_STATUSES and self.closed_at is not None:
            raise ValueError("active cases must not have closed_at")
        if self.closed_at is not None and self.closed_at < self.created_at:
            raise ValueError("closed_at must not precede created_at")
        return self

    def transition_to(self, status: CaseStatus, *, at: AwareDatetime) -> DisputeCase:
        """Return a validated case at the next allowed lifecycle state."""

        if status not in _ALLOWED_TRANSITIONS[self.status]:
            raise InvalidStateTransitionError(
                f"case cannot transition from {self.status.value} to {status.value}"
            )
        data = self.model_dump(exclude={"closed_at"})
        data.update(
            status=status,
            updated_at=at,
            closed_at=at if status in _TERMINAL_STATUSES else None,
        )
        return DisputeCase.model_validate(data)
