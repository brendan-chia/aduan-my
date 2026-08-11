"""Stable identity and content-hash policy for official source ingestion."""

import hashlib

from aduan_my.domain.identifiers import stable_id
from aduan_my.domain.official_sources import ChunkDraft, ParsedPage, SourceManifestEntry


def sha256_text(text: str) -> str:
    """Hash normalized UTF-8 text without platform-dependent encoding behavior."""

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def document_content_text(pages: tuple[ParsedPage, ...]) -> str:
    """Create an unambiguous page-aware representation for document hashing."""

    return "\n".join(f"[page:{page.page_number or 'none'}]\n{page.text}" for page in pages)


def make_document_id(entry: SourceManifestEntry, content_sha256: str) -> str:
    return stable_id(
        "document",
        str(entry.official_url),
        entry.jurisdiction,
        entry.document_type,
        entry.source_version,
        entry.effective_date,
        content_sha256,
    )


def make_chunk_id(document_id: str, chunk: ChunkDraft, *, policy_version: str) -> str:
    return stable_id(
        "chunk",
        document_id,
        policy_version,
        chunk.page_number,
        chunk.section_heading,
        chunk.ordinal,
        chunk.text,
    )
