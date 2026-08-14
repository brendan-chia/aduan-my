"""Vendor-neutral dense retrieval records and validation rules."""

from __future__ import annotations

import math
from datetime import date
from enum import StrEnum

from pydantic import Field, HttpUrl, field_validator, model_validator

from aduan_my.domain.model import DomainModel
from aduan_my.domain.official_sources import OfficialSourceChunk


class RetrievalFilters(DomainModel):
    """Optional exact/range filters applied before vector ranking."""

    jurisdiction: str | None = Field(default=None, min_length=1)
    document_type: str | None = Field(
        default=None,
        min_length=1,
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
    )
    effective_date_from: date | None = None
    effective_date_to: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> RetrievalFilters:
        if (
            self.effective_date_from is not None
            and self.effective_date_to is not None
            and self.effective_date_from > self.effective_date_to
        ):
            raise ValueError("effective_date_from must not follow effective_date_to")
        return self


class StoredVector(DomainModel):
    """One application-owned vector record ready for an index adapter."""

    source_identity: str = Field(pattern=r"^source_identity_v1_[0-9a-f]{64}$")
    vector: tuple[float, ...] = Field(min_length=1)
    chunk: OfficialSourceChunk

    @field_validator("vector")
    @classmethod
    def vector_must_be_finite(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        if not all(math.isfinite(component) for component in value):
            raise ValueError("embedding vectors must contain only finite values")
        return value


class ScoredChunk(DomainModel):
    """Internal vector-index result without vendor response objects."""

    score: float = Field(ge=-1.0, le=1.0)
    chunk: OfficialSourceChunk


class RankedChunk(DomainModel):
    """Vendor-neutral ranked candidate whose score may use any finite scale."""

    score: float
    chunk: OfficialSourceChunk

    @field_validator("score")
    @classmethod
    def score_must_be_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("candidate score must be finite")
        return value


class RetrievalMode(StrEnum):
    DENSE = "dense"
    LEXICAL = "lexical"
    HYBRID = "hybrid"


class HybridRetrievalConfig(DomainModel):
    """Explicit candidate pools and fusion policy."""

    dense_candidates: int = Field(default=20, ge=1, le=100)
    lexical_candidates: int = Field(default=20, ge=1, le=100)
    final_top_k: int = Field(default=5, ge=1, le=50)
    rrf_k: int = Field(default=60, ge=1, le=1000)


class RankDebug(DomainModel):
    """Auditable contribution of each retriever to one final result."""

    final_rank: int = Field(ge=1)
    dense_rank: int | None = Field(default=None, ge=1)
    lexical_rank: int | None = Field(default=None, ge=1)
    dense_score: float | None = None
    lexical_score: float | None = Field(default=None, ge=0.0)
    dense_rrf_contribution: float = Field(ge=0.0)
    lexical_rrf_contribution: float = Field(ge=0.0)
    fused_score: float = Field(ge=0.0)


class HybridRetrievalResult(DomainModel):
    """Cited retrieval result with reproducible ranking diagnostics."""

    text: str = Field(min_length=1)
    citation: CitationMetadata
    debug: RankDebug


class CitationMetadata(DomainModel):
    """Complete citation metadata resolved from indexed payload, never generated."""

    chunk_id: str = Field(pattern=r"^chunk_v1_[0-9a-f]{64}$")
    document_id: str = Field(pattern=r"^document_v1_[0-9a-f]{64}$")
    source_title: str = Field(min_length=1)
    official_url: HttpUrl
    jurisdiction: str = Field(min_length=1)
    document_type: str = Field(
        min_length=1,
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
    )
    effective_date: date | None
    retrieval_date: date
    page_number: int | None
    section_heading: str | None
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def from_chunk(cls, chunk: OfficialSourceChunk) -> CitationMetadata:
        return cls(
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            source_title=chunk.source_title,
            official_url=chunk.official_url,
            jurisdiction=chunk.jurisdiction,
            document_type=chunk.document_type,
            effective_date=chunk.effective_date,
            retrieval_date=chunk.retrieval_date,
            page_number=chunk.page_number,
            section_heading=chunk.section_heading,
            content_sha256=chunk.content_sha256,
        )


class RetrievalResult(DomainModel):
    """Retrieved text that cannot exist without its score and citation metadata."""

    score: float = Field(ge=-1.0, le=1.0)
    text: str = Field(min_length=1)
    citation: CitationMetadata


class IndexMutation(DomainModel):
    """Point changes made by one source replacement operation."""

    upserted_points: int = Field(ge=0)
    deleted_points: int = Field(ge=0)


class IndexingReport(DomainModel):
    """Aggregate result of indexing one deterministic JSONL chunk set."""

    collection_name: str
    model_name: str
    embedding_dimension: int = Field(gt=0)
    input_chunks: int = Field(ge=0)
    indexed_points: int = Field(ge=0)
    deleted_points: int = Field(ge=0)
    point_count: int = Field(ge=0)
