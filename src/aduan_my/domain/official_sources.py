"""Domain records for deterministic official-source ingestion."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from pathlib import PurePath

from pydantic import Field, HttpUrl, field_validator, model_validator

from aduan_my.domain.model import DomainModel

SUPPORTED_SOURCE_SUFFIXES = frozenset({".txt", ".md", ".markdown", ".pdf"})


class IngestionStatus(StrEnum):
    SUCCESS = "SUCCESS"
    PARTIAL_TEXT = "PARTIAL_TEXT"
    EMPTY_DOCUMENT = "EMPTY_DOCUMENT"
    UNSUPPORTED_SCANNED_PDF = "UNSUPPORTED_SCANNED_PDF"
    PAGE_EXTRACTION_FAILED = "PAGE_EXTRACTION_FAILED"
    PARSE_FAILED = "PARSE_FAILED"
    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"


class SourceManifestEntry(DomainModel):
    """Reviewed metadata for one local source snapshot."""

    source_key: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    relative_path: str = Field(min_length=1)
    source_title: str = Field(min_length=1)
    official_url: HttpUrl
    jurisdiction: str = Field(min_length=1)
    document_type: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    effective_date: date | None
    retrieval_date: date
    source_version: str = Field(min_length=1)

    @field_validator("relative_path")
    @classmethod
    def validate_relative_path(cls, value: str) -> str:
        path = PurePath(value)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("relative_path must remain inside the manifest directory")
        if path.suffix.casefold() not in SUPPORTED_SOURCE_SUFFIXES:
            raise ValueError("relative_path has an unsupported file type")
        return value


class SourceManifest(DomainModel):
    """Versioned allowlist of reviewed official-source snapshots."""

    schema_version: int = Field(ge=1)
    corpus_version: str = Field(min_length=1)
    sources: tuple[SourceManifestEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def reject_duplicate_sources(self) -> SourceManifest:
        keys = [source.source_key for source in self.sources]
        paths = [source.relative_path.casefold() for source in self.sources]
        urls = [str(source.official_url) for source in self.sources]
        if len(keys) != len(set(keys)):
            raise ValueError("manifest contains a duplicate source_key")
        if len(paths) != len(set(paths)):
            raise ValueError("manifest contains a duplicate relative_path")
        if len(urls) != len(set(urls)):
            raise ValueError("manifest contains a duplicate official_url")
        return self


class ParsedPage(DomainModel):
    """Page-aware extracted text; non-PDF documents use page_number=None."""

    page_number: int | None = Field(ge=1)
    text: str
    warning: str | None = None


class ParsedDocument(DomainModel):
    """Parser output with explicit empty/scanned/failure reporting."""

    status: IngestionStatus
    pages: tuple[ParsedPage, ...] = ()
    messages: tuple[str, ...] = ()


class ChunkDraft(DomainModel):
    """A deterministic chunk before source identity is attached."""

    ordinal: int = Field(ge=0)
    page_number: int | None = Field(ge=1)
    section_heading: str | None = None
    text: str = Field(min_length=1)


class OfficialSourceChunk(DomainModel):
    """Index-ready text and provenance, independent of any vector database."""

    chunk_id: str = Field(pattern=r"^chunk_v1_[0-9a-f]{64}$")
    document_id: str = Field(pattern=r"^document_v1_[0-9a-f]{64}$")
    source_title: str = Field(min_length=1)
    official_url: HttpUrl
    jurisdiction: str = Field(min_length=1)
    document_type: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    effective_date: date | None
    retrieval_date: date
    page_number: int | None = Field(ge=1)
    section_heading: str | None
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    document_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    ordinal: int = Field(ge=0)
    text: str = Field(min_length=1)


class DocumentIngestionResult(DomainModel):
    """Visible outcome for one manifest source."""

    source_key: str
    relative_path: str
    status: IngestionStatus
    document_id: str | None = None
    document_content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    chunk_count: int = Field(ge=0)
    messages: tuple[str, ...] = ()


class IngestionResult(DomainModel):
    """Deterministically ordered report and chunks for a complete manifest run."""

    corpus_version: str
    documents: tuple[DocumentIngestionResult, ...]
    chunks: tuple[OfficialSourceChunk, ...]

    @property
    def successful_document_count(self) -> int:
        return sum(
            result.status in {IngestionStatus.SUCCESS, IngestionStatus.PARTIAL_TEXT}
            for result in self.documents
        )
