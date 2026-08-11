"""Official-source, retrieval, citation, and route records."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import AwareDatetime, Field, HttpUrl, field_validator, model_validator

from aduan_my.domain.enums import RouteType
from aduan_my.domain.identifiers import normalize_content, stable_id
from aduan_my.domain.model import DomainModel


class SourceDocument(DomainModel):
    """A versioned snapshot of a reviewed official source."""

    source_document_id: str = ""
    source_url: HttpUrl
    document_title: str = Field(min_length=1)
    effective_date: date | None
    acquired_at: AwareDatetime
    source_version: str = Field(min_length=1)
    corpus_version: str = Field(min_length=1)
    original_text: str = Field(min_length=1)
    normalized_text: str = Field(min_length=1)

    @model_validator(mode="after")
    def normalized_text_matches_original(self) -> SourceDocument:
        if self.normalized_text != normalize_content(self.original_text):
            raise ValueError("normalized_text must be the canonical form of original_text")
        expected_id = stable_id(
            "source",
            str(self.source_url),
            self.source_version,
            self.effective_date,
            self.original_text,
        )
        if self.source_document_id and self.source_document_id != expected_id:
            raise ValueError("source_document_id does not match the source content")
        object.__setattr__(self, "source_document_id", expected_id)
        return self


class RetrievedChunk(DomainModel):
    """A ranked official-source passage with complete traceability metadata."""

    stable_chunk_id: str = ""
    source_document_id: str = Field(pattern=r"^source_v1_[0-9a-f]{64}$")
    source_url: HttpUrl
    document_title: str = Field(min_length=1)
    page: int | None = Field(ge=1)
    section: str | None = Field(default=None, max_length=200)
    effective_date: date | None
    acquisition_date: date
    corpus_version: str = Field(min_length=1)
    chunk_position: int = Field(ge=0)
    original_text: str = Field(min_length=1)
    normalized_text: str = Field(min_length=1)
    retrieval_score: Decimal = Field(ge=Decimal("-1"), le=Decimal("1"))
    retrieval_rank: int = Field(ge=1)

    @field_validator("retrieval_score", mode="before")
    @classmethod
    def score_must_not_be_float(cls, value: object) -> object:
        if isinstance(value, float):
            raise ValueError("retrieval_score must not be supplied as float")
        return value

    @model_validator(mode="after")
    def normalized_text_matches_original(self) -> RetrievedChunk:
        if self.normalized_text != normalize_content(self.original_text):
            raise ValueError("normalized_text must be the canonical form of original_text")
        if self.page is None and self.section is None:
            raise ValueError("a chunk requires either a page or section identity")
        expected_id = stable_id(
            "chunk",
            self.source_document_id,
            self.effective_date,
            self.page,
            self.section,
            self.chunk_position,
            self.original_text,
        )
        if self.stable_chunk_id and self.stable_chunk_id != expected_id:
            raise ValueError("stable_chunk_id does not match the chunk content")
        object.__setattr__(self, "stable_chunk_id", expected_id)
        return self


class Citation(DomainModel):
    """Display metadata resolved from a retrieved chunk, never model-invented."""

    citation_id: str = ""
    claim_id: str = Field(pattern=r"^claim_v1_[0-9a-f]{64}$")
    stable_chunk_id: str = Field(pattern=r"^chunk_v1_[0-9a-f]{64}$")
    source_url: HttpUrl
    document_title: str = Field(min_length=1)
    page: int | None = Field(ge=1)
    effective_date: date | None

    @model_validator(mode="after")
    def assign_citation_id(self) -> Citation:
        expected_id = stable_id("citation", self.claim_id, self.stable_chunk_id)
        if self.citation_id and self.citation_id != expected_id:
            raise ValueError("citation_id does not match the citation content")
        object.__setattr__(self, "citation_id", expected_id)
        return self


class RouteRecommendation(DomainModel):
    """A cited educational option, not an automated legal conclusion."""

    recommendation_id: str = ""
    route: RouteType
    explanation: str = Field(min_length=1)
    citations: tuple[Citation, ...] = ()

    @model_validator(mode="after")
    def supported_routes_require_citations(self) -> RouteRecommendation:
        if self.route is not RouteType.ABSTAIN and not self.citations:
            raise ValueError("a non-abstention route requires at least one citation")
        chunk_ids = [citation.stable_chunk_id for citation in self.citations]
        if len(chunk_ids) != len(set(chunk_ids)):
            raise ValueError("route citations must reference unique chunks")
        expected_id = stable_id(
            "route",
            self.route,
            self.explanation,
            *(citation.stable_chunk_id for citation in self.citations),
        )
        if self.recommendation_id and self.recommendation_id != expected_id:
            raise ValueError("recommendation_id does not match the route content")
        object.__setattr__(self, "recommendation_id", expected_id)
        return self
