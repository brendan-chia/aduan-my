"""Validated, vendor-neutral schemas for reproducible retrieval evaluation."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, model_validator

from aduan_my.domain.model import DomainModel
from aduan_my.domain.retrieval import HybridRetrievalConfig, RetrievalMode


class LanguageCategory(StrEnum):
    ENGLISH = "english"
    BAHASA_MELAYU = "bahasa_melayu"
    MIXED = "mixed_bm_english"


class QuestionStyle(StrEnum):
    DIRECT = "direct"
    PARAPHRASED = "paraphrased"
    MERCHANT_VOCABULARY = "merchant_vocabulary"
    UNANSWERABLE = "unanswerable"


class RetrievalEvaluationItem(DomainModel):
    item_id: str = Field(pattern=r"^eval_[a-z0-9_]+$")
    question: str = Field(min_length=1)
    language: LanguageCategory
    styles: tuple[QuestionStyle, ...] = Field(min_length=1)
    expected_document_ids: tuple[str, ...] = ()
    expected_chunk_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_relevance_judgment(self) -> RetrievalEvaluationItem:
        is_unanswerable = QuestionStyle.UNANSWERABLE in self.styles
        has_relevant = bool(self.expected_document_ids or self.expected_chunk_ids)
        if is_unanswerable == has_relevant:
            raise ValueError(
                "unanswerable items need no relevance IDs; answerable items need at least one"
            )
        if len(self.styles) != len(set(self.styles)):
            raise ValueError("styles must not contain duplicates")
        return self


class RetrievalEvaluationDataset(DomainModel):
    schema_version: int = Field(ge=1)
    dataset_version: str = Field(min_length=1)
    corpus_version: str = Field(min_length=1)
    items: tuple[RetrievalEvaluationItem, ...] = Field(min_length=24)

    @model_validator(mode="after")
    def validate_dataset_coverage(self) -> RetrievalEvaluationDataset:
        identifiers = [item.item_id for item in self.items]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("evaluation item IDs must be unique")
        represented_languages = {item.language for item in self.items}
        if represented_languages != set(LanguageCategory):
            raise ValueError("dataset must cover English, Bahasa Melayu, and mixed queries")
        represented_styles = {style for item in self.items for style in item.styles}
        if represented_styles != set(QuestionStyle):
            raise ValueError("dataset must cover every required question style")
        return self


class RetrievalMetrics(DomainModel):
    total_questions: int = Field(ge=0)
    answerable_questions: int = Field(ge=0)
    recall_at_1: float = Field(ge=0.0, le=1.0)
    recall_at_3: float = Field(ge=0.0, le=1.0)
    recall_at_5: float = Field(ge=0.0, le=1.0)
    mean_reciprocal_rank: float = Field(ge=0.0, le=1.0)
    zero_result_rate: float = Field(ge=0.0, le=1.0)


class QueryEvaluation(DomainModel):
    item_id: str
    language: LanguageCategory
    is_answerable: bool
    first_relevant_rank: int | None = Field(default=None, ge=1)
    result_chunk_ids: tuple[str, ...]
    result_document_ids: tuple[str, ...]


class LanguageMetrics(DomainModel):
    language: LanguageCategory
    metrics: RetrievalMetrics


class ModeEvaluation(DomainModel):
    mode: RetrievalMode
    overall: RetrievalMetrics
    by_language: tuple[LanguageMetrics, ...]
    queries: tuple[QueryEvaluation, ...]


class RegressionThresholds(DomainModel):
    hybrid_recall_at_1: float = Field(ge=0.0, le=1.0)
    hybrid_recall_at_3: float = Field(ge=0.0, le=1.0)
    hybrid_mean_reciprocal_rank: float = Field(ge=0.0, le=1.0)


class ThresholdCheck(DomainModel):
    name: str
    actual: float
    minimum: float
    passed: bool


class RetrievalEvaluationReport(DomainModel):
    schema_version: int = 1
    dataset_version: str
    dataset_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    corpus_version: str
    config: HybridRetrievalConfig
    modes: tuple[ModeEvaluation, ...]
    threshold_checks: tuple[ThresholdCheck, ...]
    regression_passed: bool
