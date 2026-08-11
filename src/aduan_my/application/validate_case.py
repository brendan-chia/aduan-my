"""Application validation for a case entering the workflow."""

from datetime import datetime

from aduan_my.application.language_model_schemas import ConfirmedFact
from aduan_my.domain.disputes import DisputeCase
from aduan_my.domain.enums import CaseStatus, DisputeType


def validate_case_for_workflow(
    *,
    case_id: str,
    dispute_type: DisputeType,
    evidence_ids: tuple[str, ...],
    confirmed_facts: tuple[ConfirmedFact, ...],
    created_at: datetime,
    updated_at: datetime,
) -> None:
    """Apply domain invariants and ensure confirmed facts cite supplied evidence."""

    DisputeCase(
        case_id=case_id,
        dispute_type=dispute_type,
        status=CaseStatus.INTAKE,
        evidence_ids=evidence_ids,
        created_at=created_at,
        updated_at=updated_at,
    )
    supplied_ids = set(evidence_ids)
    referenced_ids = {evidence_id for fact in confirmed_facts for evidence_id in fact.evidence_ids}
    if not referenced_ids <= supplied_ids:
        raise ValueError("confirmed facts must reference supplied evidence IDs")
