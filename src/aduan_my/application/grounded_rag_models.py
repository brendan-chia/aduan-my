"""JSON-safe application records for inspectable grounded RAG results."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import Field, model_validator

from aduan_my.application.language_model_schemas import ConfirmedFact, LanguageModelSchema
from aduan_my.domain.enums import DisputeType
from aduan_my.domain.retrieval import CitationMetadata, HybridRetrievalResult, RankDebug


class RagOutcome(StrEnum):
    GROUNDED_ANSWER = "grounded_answer"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class AbstentionReason(StrEnum):
    NO_RESULTS = "no_results"
    IRRELEVANT_RETRIEVAL = "irrelevant_retrieval"
    CONFLICTING_SOURCES = "conflicting_sources"
    STALE_SOURCE_METADATA = "stale_source_metadata"
    CONTEXT_LIMIT = "context_limit"
    MISSING_CITATION = "missing_citation"
    INVENTED_CITATION = "invented_citation"
    UNSUPPLIED_CITATION = "unsupplied_citation"
    GENERATION_FAILURE = "generation_failure"
    UNSAFE_GENERATED_LABEL = "unsafe_generated_label"


class AnswerConfidence(StrEnum):
    NOT_ESTIMATED = "not_estimated"


class GroundedRagConfig(LanguageModelSchema):
    """Deterministic relevance and context-budget policy."""

    max_context_chunks: int = Field(default=5, ge=1, le=20)
    max_context_chars: int = Field(default=12_000, ge=1, le=200_000)
    minimum_fused_score: float = Field(default=0.02, ge=0.0)
    minimum_query_coverage: float = Field(default=0.25, ge=0.0, le=1.0)
    minimum_effective_date: date | None = None


class GroundedRagRequest(LanguageModelSchema):
    """A synthetic dispute question plus facts needed for complaint drafting."""

    question: str = Field(min_length=1, max_length=2_000)
    dispute_type: DisputeType
    confirmed_facts: tuple[ConfirmedFact, ...] = Field(min_length=1, max_length=50)
    requested_resolution: str = Field(min_length=1, max_length=2_000)


class ContextChunk(LanguageModelSchema):
    """Exact retrieved text supplied to generation and its authoritative token mapping."""

    citation_token: str = Field(pattern=r"^\[SRC-[0-9]{3}\]$")
    text: str = Field(min_length=1)
    citation: CitationMetadata
    retrieval: RankDebug


class GroundedClaim(LanguageModelSchema):
    """A verified generated claim referencing only supplied context tokens."""

    text: str = Field(min_length=1, max_length=4_000)
    citation_tokens: tuple[str, ...] = Field(min_length=1, max_length=20)


class GroundedAnswer(LanguageModelSchema):
    """Structured claims produced before user-facing rendering."""

    claims: tuple[GroundedClaim, ...] = Field(min_length=1, max_length=50)
    answer_confidence: AnswerConfidence = AnswerConfidence.NOT_ESTIMATED


class GroundingContextResult(LanguageModelSchema):
    """Result of retrieval and deterministic context construction before generation."""

    retrieved_chunks: tuple[HybridRetrievalResult, ...]
    context_chunks: tuple[ContextChunk, ...]
    context_truncated: bool
    abstention_reason: AbstentionReason | None


class DraftValidationResult(LanguageModelSchema):
    """Deterministic citation-validation result before workflow state adaptation."""

    answer: GroundedAnswer | None
    rendered_text: str | None
    abstention_reason: AbstentionReason | None

    @model_validator(mode="after")
    def answer_or_abstention_is_present(self) -> DraftValidationResult:
        if self.abstention_reason is None:
            if self.answer is None or self.rendered_text is None:
                raise ValueError("successful validation requires answer and rendered text")
        elif self.answer is not None or self.rendered_text is not None:
            raise ValueError("abstention cannot include an answer or rendered text")
        return self


class GroundedRagResult(LanguageModelSchema):
    """Inspectable RAG result retaining retrieval, exact context, and verified answer."""

    outcome: RagOutcome
    question: str
    retrieved_chunks: tuple[HybridRetrievalResult, ...]
    context_chunks: tuple[ContextChunk, ...]
    context_truncated: bool
    answer: GroundedAnswer | None
    abstention_reason: AbstentionReason | None
    rendered_text: str = Field(min_length=1)

    @model_validator(mode="after")
    def outcome_fields_are_consistent(self) -> GroundedRagResult:
        if self.outcome is RagOutcome.GROUNDED_ANSWER:
            if self.answer is None or self.abstention_reason is not None:
                raise ValueError("grounded answer requires answer and no abstention reason")
        elif self.answer is not None or self.abstention_reason is None:
            raise ValueError("insufficient evidence requires a reason and no answer")
        return self
