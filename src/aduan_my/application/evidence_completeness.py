"""Deterministic minimum-evidence policy for the two supported disputes."""

from __future__ import annotations

from dataclasses import dataclass

from aduan_my.application.language_model_schemas import ConfirmedFact, FactName
from aduan_my.domain.enums import DisputeType

_REQUIRED_FACTS: dict[DisputeType, frozenset[FactName]] = {
    DisputeType.NON_DELIVERY: frozenset({FactName.DELIVERY_STATUS}),
    DisputeType.REFUSED_REFUND: frozenset(
        {FactName.REFUND_REQUEST_DATE, FactName.MERCHANT_RESPONSE}
    ),
}


@dataclass(frozen=True)
class EvidenceCompletenessAssessment:
    """Primitive-friendly result explaining whether drafting prerequisites exist."""

    complete: bool
    missing_fact_names: tuple[str, ...]


def assess_evidence_completeness(
    dispute_type: DisputeType,
    evidence_ids: tuple[str, ...],
    confirmed_facts: tuple[ConfirmedFact, ...],
) -> EvidenceCompletenessAssessment:
    """Require supplied evidence plus dispute-specific confirmed facts."""

    confirmed_names = {fact.name for fact in confirmed_facts}
    missing = tuple(sorted(name.value for name in _REQUIRED_FACTS[dispute_type] - confirmed_names))
    if not evidence_ids:
        missing = ("supplied_evidence", *missing)
    return EvidenceCompletenessAssessment(complete=not missing, missing_fact_names=missing)
