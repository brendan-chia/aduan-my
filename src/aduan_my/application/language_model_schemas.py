"""Vendor-neutral structured schemas for the four permitted LLM tasks."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aduan_my.domain.enums import DisputeType


class LanguageModelSchema(BaseModel):
    """Strict, immutable, JSON-serializable data crossing the LLM port."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class FactName(StrEnum):
    ORDER_ID = "order_id"
    MERCHANT_NAME = "merchant_name"
    ORDER_DATE = "order_date"
    PROMISED_DELIVERY_DATE = "promised_delivery_date"
    REFUND_REQUEST_DATE = "refund_request_date"
    DISPUTED_AMOUNT = "disputed_amount"
    CURRENCY = "currency"
    DELIVERY_STATUS = "delivery_status"
    MERCHANT_RESPONSE = "merchant_response"
    REQUESTED_RESOLUTION = "requested_resolution"


class FactStatus(StrEnum):
    PROPOSED = "proposed"
    AMBIGUOUS = "ambiguous"
    CONTRADICTORY = "contradictory"


class EvidenceText(LanguageModelSchema):
    """Uploaded synthetic evidence, always treated as untrusted data."""

    evidence_id: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=100_000)


class ExtractDisputeFactsRequest(LanguageModelSchema):
    dispute_type: DisputeType
    evidence: tuple[EvidenceText, ...] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def evidence_ids_are_unique(self) -> ExtractDisputeFactsRequest:
        evidence_ids = tuple(item.evidence_id for item in self.evidence)
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("evidence IDs must be unique")
        return self


class ExtractedFact(LanguageModelSchema):
    name: FactName
    original_value: str = Field(min_length=1, max_length=2_000)
    evidence_ids: tuple[str, ...] = Field(min_length=1, max_length=20)
    status: FactStatus

    @model_validator(mode="after")
    def evidence_ids_are_unique(self) -> ExtractedFact:
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("evidence_ids must be unique")
        return self


class ExtractDisputeFactsResponse(LanguageModelSchema):
    facts: tuple[ExtractedFact, ...] = Field(max_length=50)
    warnings: tuple[str, ...] = Field(default=(), max_length=20)


class ConfirmedFact(LanguageModelSchema):
    name: FactName
    value: str = Field(min_length=1, max_length=2_000)
    evidence_ids: tuple[str, ...] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def evidence_ids_are_unique(self) -> ConfirmedFact:
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("evidence_ids must be unique")
        return self


class RewriteRetrievalQueryRequest(LanguageModelSchema):
    dispute_type: DisputeType
    original_query: str = Field(min_length=1, max_length=2_000)
    confirmed_facts: tuple[ConfirmedFact, ...] = Field(default=(), max_length=50)


class RewriteRetrievalQueryResponse(LanguageModelSchema):
    rewritten_query: str = Field(min_length=1, max_length=2_000)
    preserved_terms: tuple[str, ...] = Field(default=(), max_length=20)


class RetrievedContent(LanguageModelSchema):
    """Official-source text that remains untrusted prompt data."""

    chunk_id: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=100_000)


class DraftCitedComplaintRequest(LanguageModelSchema):
    dispute_type: DisputeType
    guidance_question: str | None = Field(default=None, min_length=1, max_length=2_000)
    confirmed_facts: tuple[ConfirmedFact, ...] = Field(min_length=1, max_length=50)
    retrieved_content: tuple[RetrievedContent, ...] = Field(min_length=1, max_length=50)
    requested_resolution: str = Field(min_length=1, max_length=2_000)


class CitedClaim(LanguageModelSchema):
    text: str = Field(min_length=1, max_length=4_000)
    supporting_chunk_ids: tuple[str, ...] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def supporting_chunk_ids_are_unique(self) -> CitedClaim:
        if len(self.supporting_chunk_ids) != len(set(self.supporting_chunk_ids)):
            raise ValueError("supporting_chunk_ids must be unique")
        return self


class DraftCitedComplaintResponse(LanguageModelSchema):
    subject: str = Field(min_length=1, max_length=500)
    chronology: tuple[str, ...] = Field(min_length=1, max_length=50)
    issue_summary: str = Field(min_length=1, max_length=5_000)
    requested_resolution: str = Field(min_length=1, max_length=2_000)
    cited_claims: tuple[CitedClaim, ...] = Field(default=(), max_length=50)
    evidence_ids: tuple[str, ...] = Field(default=(), max_length=50)
    placeholders: tuple[str, ...] = Field(default=(), max_length=20)
    disclaimer: str = Field(min_length=1, max_length=1_000)


class EvidenceForGrading(LanguageModelSchema):
    """A supplied evidence excerpt, not an instruction to the model."""

    evidence_id: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=100_000)


class GradeEvidenceSupportRequest(LanguageModelSchema):
    proposed_claim: str = Field(min_length=1, max_length=4_000)
    supplied_evidence: tuple[EvidenceForGrading, ...] = Field(min_length=1, max_length=50)


class SupportGrade(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNCLEAR = "unclear"
    CONTRADICTORY = "contradictory"


class GradeEvidenceSupportResponse(LanguageModelSchema):
    grade: SupportGrade
    supporting_evidence_ids: tuple[str, ...] = Field(default=(), max_length=50)
    explanation: str = Field(min_length=1, max_length=2_000)

    @model_validator(mode="after")
    def supported_grade_has_evidence(self) -> GradeEvidenceSupportResponse:
        if self.grade is SupportGrade.SUPPORTED and not self.supporting_evidence_ids:
            raise ValueError("supported grade requires at least one evidence ID")
        if len(self.supporting_evidence_ids) != len(set(self.supporting_evidence_ids)):
            raise ValueError("supporting_evidence_ids must be unique")
        return self
