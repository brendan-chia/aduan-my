"""Unit tests for framework-independent domain models."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from aduan_my.domain import (
    CaseStatus,
    Citation,
    ClaimType,
    DisputeCase,
    DisputeType,
    EvidenceItem,
    EvidenceKind,
    EvidenceStatus,
    ExtractedClaim,
    MissingEvidenceItem,
    RetrievedChunk,
    RouteRecommendation,
    RouteType,
    SourceDocument,
    TimelineEvent,
)
from aduan_my.domain.identifiers import normalize_content
from aduan_my.exceptions import InvalidStateTransitionError

NOW = datetime(2026, 7, 31, 10, 0, tzinfo=UTC)


def _evidence(original_text: str = "Order SYN-104 was not delivered") -> EvidenceItem:
    return EvidenceItem(
        kind=EvidenceKind.ORDER_DOCUMENT,
        status=EvidenceStatus.CONFIRMED,
        provenance="synthetic receipt fixture",
        original_text=original_text,
        normalized_text=normalize_content(original_text),
        page=1,
        observed_at=NOW,
    )


def _source(original_text: str = "Official synthetic guidance text") -> SourceDocument:
    return SourceDocument(
        source_url="https://example.gov.my/consumer-guide",
        document_title="Synthetic Consumer Guide",
        effective_date=None,
        acquired_at=NOW,
        source_version="2026-demo",
        corpus_version="test-v1",
        original_text=original_text,
        normalized_text=normalize_content(original_text),
    )


def _chunk(source: SourceDocument) -> RetrievedChunk:
    text = "Keep proof of the synthetic purchase."
    return RetrievedChunk(
        source_document_id=source.source_document_id,
        source_url=source.source_url,
        document_title=source.document_title,
        page=None,
        section="Evidence records",
        effective_date=source.effective_date,
        acquisition_date=NOW.date(),
        corpus_version=source.corpus_version,
        chunk_position=0,
        original_text=text,
        normalized_text=normalize_content(text),
        retrieval_score=Decimal("0.82"),
        retrieval_rank=1,
    )


def _claim(evidence: EvidenceItem) -> ExtractedClaim:
    return ExtractedClaim(
        evidence_id=evidence.evidence_id,
        claim_type=ClaimType.PURCHASE_AMOUNT,
        status=EvidenceStatus.CONFIRMED,
        original_value="MYR 99.90",
        normalized_value="myr 99.90",
        confidence=Decimal("0.95"),
        monetary_amount=Decimal("99.90"),
        currency="MYR",
    )


def test_successful_models_are_json_serializable_and_round_trip() -> None:
    evidence = _evidence()
    claim = _claim(evidence)
    event = TimelineEvent(
        occurred_at=NOW,
        description="The synthetic order was placed.",
        evidence_ids=(evidence.evidence_id,),
    )
    missing = MissingEvidenceItem(
        dispute_type=DisputeType.NON_DELIVERY,
        kind=EvidenceKind.DELIVERY_STATUS,
        description="Delivery status record",
        reason="Needed to establish non-delivery",
    )
    source = _source()
    chunk = _chunk(source)
    citation = Citation(
        claim_id=claim.claim_id,
        stable_chunk_id=chunk.stable_chunk_id,
        source_url=chunk.source_url,
        document_title=chunk.document_title,
        page=chunk.page,
        effective_date=chunk.effective_date,
    )
    route = RouteRecommendation(
        route=RouteType.OFFICIAL_COMPLAINT_INFORMATION,
        explanation="Review the cited official channel for educational information.",
        citations=(citation,),
    )
    case = DisputeCase(
        case_id="SYN-CASE-001",
        dispute_type=DisputeType.NON_DELIVERY,
        disputed_amount=Decimal("99.90"),
        currency="MYR",
        evidence_ids=(evidence.evidence_id,),
        created_at=NOW,
        updated_at=NOW,
    )

    models = (evidence, claim, event, missing, source, chunk, citation, route, case)
    for model in models:
        restored = type(model).model_validate_json(model.model_dump_json())
        assert restored == model


def test_stable_ids_use_normalized_content_and_ignore_retrieval_rank() -> None:
    first = _evidence("ORDER  ＡBC\nwas NOT delivered")  # noqa: RUF001 - tests NFKC.
    second = _evidence("order abc was not delivered")
    assert first.original_text != second.original_text
    assert first.normalized_text == second.normalized_text
    assert first.evidence_id == second.evidence_id

    source = _source()
    first_chunk = _chunk(source)
    second_chunk = first_chunk.model_copy(update={"retrieval_rank": 2})
    assert first_chunk.stable_chunk_id == second_chunk.stable_chunk_id


def test_changed_chunk_content_changes_stable_id() -> None:
    source = _source()
    original = _chunk(source)
    changed_text = "Keep the synthetic receipt and order confirmation."
    changed = RetrievedChunk.model_validate(
        {
            **original.model_dump(exclude={"stable_chunk_id"}),
            "original_text": changed_text,
            "normalized_text": normalize_content(changed_text),
        }
    )
    assert original.stable_chunk_id != changed.stable_chunk_id


@pytest.mark.parametrize("field", ["created_at", "updated_at"])
def test_case_rejects_naive_datetimes(field: str) -> None:
    values: dict[str, object] = {
        "case_id": "SYN-CASE-002",
        "dispute_type": DisputeType.REFUSED_REFUND,
        "created_at": NOW,
        "updated_at": NOW,
    }
    values[field] = datetime(2026, 7, 31, 10, 0)
    with pytest.raises(ValidationError, match="timezone"):
        DisputeCase.model_validate(values)


def test_money_rejects_float_and_incomplete_currency_pair() -> None:
    with pytest.raises(ValidationError, match="float"):
        DisputeCase(
            case_id="SYN-CASE-003",
            dispute_type=DisputeType.NON_DELIVERY,
            disputed_amount=99.9,
            currency="MYR",
            created_at=NOW,
            updated_at=NOW,
        )
    with pytest.raises(ValidationError, match="supplied together"):
        DisputeCase(
            case_id="SYN-CASE-004",
            dispute_type=DisputeType.NON_DELIVERY,
            disputed_amount=Decimal("99.90"),
            created_at=NOW,
            updated_at=NOW,
        )


def test_invalid_case_states_and_transitions_are_rejected() -> None:
    with pytest.raises(ValidationError, match="terminal cases require closed_at"):
        DisputeCase(
            case_id="SYN-CASE-005",
            dispute_type=DisputeType.REFUSED_REFUND,
            status=CaseStatus.APPROVED_FOR_MANUAL_USE,
            created_at=NOW,
            updated_at=NOW,
        )

    case = DisputeCase(
        case_id="SYN-CASE-006",
        dispute_type=DisputeType.NON_DELIVERY,
        created_at=NOW,
        updated_at=NOW,
    )
    with pytest.raises(InvalidStateTransitionError, match="cannot transition"):
        case.transition_to(CaseStatus.APPROVED_FOR_MANUAL_USE, at=NOW)


def test_allowed_terminal_transition_records_closure_without_submission() -> None:
    case = DisputeCase(
        case_id="SYN-CASE-007",
        dispute_type=DisputeType.NON_DELIVERY,
        status=CaseStatus.AWAITING_DRAFT_APPROVAL,
        created_at=NOW,
        updated_at=NOW,
    )
    approved = case.transition_to(CaseStatus.APPROVED_FOR_MANUAL_USE, at=NOW)
    assert approved.closed_at == NOW
    assert approved.status is CaseStatus.APPROVED_FOR_MANUAL_USE


def test_evidence_rejects_mismatched_normalization_and_extra_fields() -> None:
    with pytest.raises(ValidationError, match="canonical form"):
        EvidenceItem(
            kind=EvidenceKind.ORDER_DOCUMENT,
            status=EvidenceStatus.SUPPLIED,
            provenance="synthetic fixture",
            original_text="Original synthetic text",
            normalized_text="different value",
        )
    with pytest.raises(ValidationError, match="Extra inputs"):
        EvidenceItem.model_validate(
            {
                **_evidence().model_dump(exclude={"evidence_id"}),
                "vendor_payload": {"unsafe": True},
            }
        )


def test_chunk_requires_location_and_valid_metadata() -> None:
    source = _source()
    values = _chunk(source).model_dump(exclude={"stable_chunk_id"})
    values.update(page=None, section=None)
    with pytest.raises(ValidationError, match="page or section"):
        RetrievedChunk.model_validate(values)


def test_non_abstention_route_requires_citation() -> None:
    with pytest.raises(ValidationError, match="requires at least one citation"):
        RouteRecommendation(
            route=RouteType.TRIBUNAL_INFORMATION,
            explanation="Synthetic educational route description.",
        )
    abstention = RouteRecommendation(
        route=RouteType.ABSTAIN,
        explanation="No traceable official guidance was retrieved.",
    )
    assert abstention.citations == ()


def test_source_and_timeline_reject_naive_datetimes() -> None:
    source_values = _source().model_dump(exclude={"source_document_id"})
    source_values["acquired_at"] = datetime(2026, 7, 31, 10, 0)
    with pytest.raises(ValidationError, match="timezone"):
        SourceDocument.model_validate(source_values)

    with pytest.raises(ValidationError, match="timezone"):
        TimelineEvent(
            occurred_at=datetime(2026, 7, 31, 10, 0),
            description="Synthetic event",
            evidence_ids=(_evidence().evidence_id,),
        )


def test_effective_date_is_not_replaced_by_acquisition_date() -> None:
    source = _source()
    chunk = _chunk(source)
    serialized = chunk.model_dump(mode="json")
    assert serialized["effective_date"] is None
    assert serialized["acquisition_date"] == date(2026, 7, 31).isoformat()
