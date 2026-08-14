"""Evidence, extracted-claim, and chronology records."""

from __future__ import annotations

from decimal import Decimal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from aduan_my.domain.enums import ClaimType, EvidenceKind, EvidenceStatus
from aduan_my.domain.identifiers import normalize_content, stable_id
from aduan_my.domain.model import DomainModel


class EvidenceItem(DomainModel):
    """One immutable synthetic evidence item with retained source wording."""

    evidence_id: str = ""
    kind: EvidenceKind
    status: EvidenceStatus
    provenance: str = Field(min_length=1, max_length=500)
    original_text: str = Field(min_length=1)
    normalized_text: str = Field(min_length=1)
    page: int | None = Field(default=None, ge=1)
    location: str | None = Field(default=None, max_length=200)
    observed_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def normalized_text_matches_original(self) -> EvidenceItem:
        if self.normalized_text != normalize_content(self.original_text):
            raise ValueError("normalized_text must be the canonical form of original_text")
        expected_id = stable_id(
            "evidence",
            self.kind,
            self.provenance,
            self.page,
            self.location,
            self.original_text,
        )
        if self.evidence_id and self.evidence_id != expected_id:
            raise ValueError("evidence_id does not match the evidence content")
        object.__setattr__(self, "evidence_id", expected_id)
        return self


class ExtractedClaim(DomainModel):
    """A proposed fact extracted from evidence, never automatically trusted."""

    claim_id: str = ""
    evidence_id: str = Field(pattern=r"^evidence_v1_[0-9a-f]{64}$")
    claim_type: ClaimType
    status: EvidenceStatus
    original_value: str = Field(min_length=1)
    normalized_value: str = Field(min_length=1)
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    monetary_amount: Decimal | None = Field(default=None, gt=Decimal("0"), decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")

    @field_validator("confidence", "monetary_amount", mode="before")
    @classmethod
    def money_and_confidence_must_not_be_float(cls, value: object) -> object:
        if isinstance(value, float):
            raise ValueError("decimal values must not be supplied as float")
        return value

    @model_validator(mode="after")
    def validate_claim_values(self) -> ExtractedClaim:
        if self.normalized_value != normalize_content(self.original_value):
            raise ValueError("normalized_value must be the canonical form of original_value")
        if (self.monetary_amount is None) != (self.currency is None):
            raise ValueError("monetary_amount and currency must be supplied together")
        expected_id = stable_id(
            "claim",
            self.evidence_id,
            self.claim_type,
            self.original_value,
            self.monetary_amount,
            self.currency,
        )
        if self.claim_id and self.claim_id != expected_id:
            raise ValueError("claim_id does not match the claim content")
        object.__setattr__(self, "claim_id", expected_id)
        return self


class TimelineEvent(DomainModel):
    """A dated event supported by one or more evidence items."""

    event_id: str = ""
    occurred_at: AwareDatetime
    description: str = Field(min_length=1)
    evidence_ids: tuple[str, ...] = Field(min_length=1)

    @field_validator("evidence_ids")
    @classmethod
    def validate_evidence_ids(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("evidence_ids must be unique")
        if any(not value.startswith("evidence_v1_") for value in values):
            raise ValueError("timeline evidence IDs must be stable evidence IDs")
        return values

    @model_validator(mode="after")
    def assign_event_id(self) -> TimelineEvent:
        expected_id = stable_id(
            "event",
            self.occurred_at,
            self.description,
            *sorted(self.evidence_ids),
        )
        if self.event_id and self.event_id != expected_id:
            raise ValueError("event_id does not match the event content")
        object.__setattr__(self, "event_id", expected_id)
        return self


class MerchantStatement(DomainModel):
    """A merchant-authored statement derived from one evidence item."""

    statement_id: str = ""
    evidence_id: str = Field(pattern=r"^evidence_v1_[0-9a-f]{64}$")
    status: EvidenceStatus
    statement: str = Field(min_length=1, max_length=100_000)
    normalized_statement: str = Field(min_length=1, max_length=100_000)
    observed_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_statement_identity(self) -> MerchantStatement:
        if self.normalized_statement != normalize_content(self.statement):
            raise ValueError("normalized_statement must be the canonical form of statement")
        expected_id = stable_id("merchant_statement", self.evidence_id, self.statement)
        if self.statement_id and self.statement_id != expected_id:
            raise ValueError("statement_id does not match the statement content")
        object.__setattr__(self, "statement_id", expected_id)
        return self


class SourceRule(DomainModel):
    """A validated rule describing evidence or claims required by a source."""

    rule_id: str = ""
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(min_length=1, max_length=2_000)
    required_claim_types: tuple[ClaimType, ...] = Field(default=(), max_length=20)
    required_evidence_kinds: tuple[EvidenceKind, ...] = Field(default=(), max_length=20)
    source_chunk_ids: tuple[str, ...] = Field(default=(), max_length=20)

    @model_validator(mode="after")
    def validate_rule_identity(self) -> SourceRule:
        if len(self.required_claim_types) != len(set(self.required_claim_types)):
            raise ValueError("required_claim_types must be unique")
        if len(self.required_evidence_kinds) != len(set(self.required_evidence_kinds)):
            raise ValueError("required_evidence_kinds must be unique")
        if len(self.source_chunk_ids) != len(set(self.source_chunk_ids)):
            raise ValueError("source_chunk_ids must be unique")
        expected_id = stable_id(
            "source_rule",
            self.title,
            self.description,
            *sorted(self.required_claim_types, key=lambda value: value.value),
            *sorted(self.required_evidence_kinds, key=lambda value: value.value),
            *sorted(self.source_chunk_ids),
        )
        if self.rule_id and self.rule_id != expected_id:
            raise ValueError("rule_id does not match the rule content")
        object.__setattr__(self, "rule_id", expected_id)
        return self
