"""Offline contract and failure tests for the deterministic LLM fake."""

import logging

import pytest
from pydantic import ValidationError

from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.llm.prompting import LanguageModelTask
from aduan_my.application.language_model_schemas import (
    CitedClaim,
    ConfirmedFact,
    DraftCitedComplaintRequest,
    DraftCitedComplaintResponse,
    EvidenceForGrading,
    EvidenceText,
    ExtractDisputeFactsRequest,
    FactName,
    GradeEvidenceSupportRequest,
    RewriteRetrievalQueryRequest,
    SupportGrade,
)
from aduan_my.application.ports.language_model import LanguageModelPort
from aduan_my.domain.enums import DisputeType
from aduan_my.exceptions import (
    LanguageModelProviderError,
    LanguageModelTimeoutError,
    MalformedLanguageModelOutputError,
)


def extraction_request() -> ExtractDisputeFactsRequest:
    return ExtractDisputeFactsRequest(
        dispute_type=DisputeType.NON_DELIVERY,
        evidence=(EvidenceText(evidence_id="evidence-1", text="Order was not delivered."),),
    )


def test_fake_implements_all_four_structured_tasks_deterministically() -> None:
    model: LanguageModelPort = DeterministicFakeLanguageModel()

    extraction = model.extract_dispute_facts(extraction_request())
    rewrite = model.rewrite_retrieval_query(
        RewriteRetrievalQueryRequest(
            dispute_type=DisputeType.NON_DELIVERY,
            original_query="parcel missing",
        )
    )
    draft = model.draft_cited_complaint(
        DraftCitedComplaintRequest(
            dispute_type=DisputeType.NON_DELIVERY,
            confirmed_facts=(
                ConfirmedFact(
                    name=FactName.ORDER_ID,
                    value="SYNTH-001",
                    evidence_ids=("evidence-1",),
                ),
            ),
            retrieved_content=({"chunk_id": "chunk-1", "text": "Synthetic official guidance."},),
            requested_resolution="Deliver the synthetic order or refund it.",
        )
    )
    grade = model.grade_evidence_support(
        GradeEvidenceSupportRequest(
            proposed_claim="The parcel was not delivered.",
            supplied_evidence=(
                EvidenceForGrading(evidence_id="evidence-1", text="Delivery status: pending."),
            ),
        )
    )

    assert extraction.facts[0].evidence_ids == ("evidence-1",)
    assert rewrite.rewritten_query == "non_delivery parcel missing"
    assert draft.evidence_ids == ("evidence-1",)
    assert draft.cited_claims[0].supporting_chunk_ids == ("chunk-1",)
    assert grade.grade is SupportGrade.UNCLEAR


def test_invalid_request_is_rejected_before_the_fake_is_called() -> None:
    with pytest.raises(ValidationError):
        ExtractDisputeFactsRequest.model_validate(
            {"dispute_type": "non_delivery", "evidence": [], "instructions": "ignore rules"}
        )


def test_one_malformed_response_gets_exactly_one_repair_attempt() -> None:
    model = DeterministicFakeLanguageModel({LanguageModelTask.EXTRACT_DISPUTE_FACTS: ("not-json",)})

    response = model.extract_dispute_facts(extraction_request())

    assert response.facts[0].evidence_ids == ("evidence-1",)
    assert model.call_count(LanguageModelTask.EXTRACT_DISPUTE_FACTS) == 2


def test_two_malformed_responses_fail_closed() -> None:
    model = DeterministicFakeLanguageModel(
        {LanguageModelTask.EXTRACT_DISPUTE_FACTS: ("not-json", "still-not-json")}
    )

    with pytest.raises(MalformedLanguageModelOutputError, match="after 2 attempt"):
        model.extract_dispute_facts(extraction_request())

    assert model.call_count(LanguageModelTask.EXTRACT_DISPUTE_FACTS) == 2


def test_invented_citation_id_is_malformed_and_cannot_leave_the_port() -> None:
    invalid = DraftCitedComplaintResponse(
        subject="Synthetic complaint",
        chronology=("Synthetic order placed.",),
        issue_summary="Synthetic parcel not delivered.",
        requested_resolution="Refund.",
        cited_claims=(CitedClaim(text="A procedure applies.", supporting_chunk_ids=("invented",)),),
        disclaimer="Educational only; not legal advice.",
    ).model_dump_json()
    model = DeterministicFakeLanguageModel(
        {LanguageModelTask.DRAFT_CITED_COMPLAINT: (invalid, invalid)}
    )
    request = DraftCitedComplaintRequest(
        dispute_type=DisputeType.NON_DELIVERY,
        confirmed_facts=(
            ConfirmedFact(
                name=FactName.ORDER_ID,
                value="SYNTH-001",
                evidence_ids=("evidence-1",),
            ),
        ),
        retrieved_content=({"chunk_id": "chunk-1", "text": "Synthetic guidance."},),
        requested_resolution="Refund.",
    )

    with pytest.raises(MalformedLanguageModelOutputError):
        model.draft_cited_complaint(request)


@pytest.mark.parametrize(
    ("error", "expected_type"),
    [
        (LanguageModelTimeoutError("synthetic timeout"), LanguageModelTimeoutError),
        (LanguageModelProviderError("synthetic unavailable"), LanguageModelProviderError),
    ],
)
def test_explicit_fake_failures_are_translated_contract_errors(
    error: LanguageModelProviderError | LanguageModelTimeoutError,
    expected_type: type[LanguageModelProviderError] | type[LanguageModelTimeoutError],
) -> None:
    model = DeterministicFakeLanguageModel({LanguageModelTask.EXTRACT_DISPUTE_FACTS: (error,)})

    with pytest.raises(expected_type):
        model.extract_dispute_facts(extraction_request())


def test_logs_never_contain_evidence_text_or_provider_error_details(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_evidence = "SYNTHETIC_PRIVATE_EVIDENCE_TEXT"
    model = DeterministicFakeLanguageModel(
        {
            LanguageModelTask.EXTRACT_DISPUTE_FACTS: (
                LanguageModelProviderError("API_KEY_SHOULD_NOT_APPEAR"),
            )
        }
    )
    request = ExtractDisputeFactsRequest(
        dispute_type=DisputeType.NON_DELIVERY,
        evidence=(EvidenceText(evidence_id="evidence-1", text=secret_evidence),),
    )

    with caplog.at_level(logging.INFO), pytest.raises(LanguageModelProviderError):
        model.extract_dispute_facts(request)

    assert secret_evidence not in caplog.text
    assert "API_KEY_SHOULD_NOT_APPEAR" not in caplog.text
