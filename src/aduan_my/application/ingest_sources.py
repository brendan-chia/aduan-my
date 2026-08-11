"""Application service coordinating deterministic official-source ingestion."""

from pathlib import Path

from aduan_my.application.ports.source_loading import DocumentTextExtractor, OfficialSourceLoader
from aduan_my.domain.official_sources import (
    DocumentIngestionResult,
    IngestionResult,
    IngestionStatus,
    OfficialSourceChunk,
)
from aduan_my.domain.source_chunking import ChunkingConfig, chunk_pages
from aduan_my.domain.source_identifiers import (
    document_content_text,
    make_chunk_id,
    make_document_id,
    sha256_text,
)
from aduan_my.exceptions import SourcePathError

_CHUNKABLE_STATUSES = frozenset({IngestionStatus.SUCCESS, IngestionStatus.PARTIAL_TEXT})


def ingest_official_sources(
    manifest_path: Path,
    *,
    loader: OfficialSourceLoader,
    parser: DocumentTextExtractor,
    chunking: ChunkingConfig,
) -> IngestionResult:
    """Load, parse, chunk, and identify each source in manifest order."""

    manifest = loader.load(manifest_path)
    document_results: list[DocumentIngestionResult] = []
    all_chunks: list[OfficialSourceChunk] = []

    for entry in manifest.sources:
        try:
            source_path = loader.resolve_source(manifest_path, entry)
        except SourcePathError as exc:
            document_results.append(
                DocumentIngestionResult(
                    source_key=entry.source_key,
                    relative_path=entry.relative_path,
                    status=IngestionStatus.PARSE_FAILED,
                    chunk_count=0,
                    messages=(str(exc),),
                )
            )
            continue

        parsed = parser.parse(source_path)
        if parsed.status not in _CHUNKABLE_STATUSES:
            document_results.append(
                DocumentIngestionResult(
                    source_key=entry.source_key,
                    relative_path=entry.relative_path,
                    status=parsed.status,
                    chunk_count=0,
                    messages=parsed.messages,
                )
            )
            continue

        document_hash = sha256_text(document_content_text(parsed.pages))
        document_id = make_document_id(entry, document_hash)
        chunk_drafts = chunk_pages(parsed.pages, chunking)
        chunks = tuple(
            OfficialSourceChunk(
                chunk_id=make_chunk_id(
                    document_id,
                    draft,
                    policy_version=chunking.policy_version,
                ),
                document_id=document_id,
                source_title=entry.source_title,
                official_url=entry.official_url,
                jurisdiction=entry.jurisdiction,
                document_type=entry.document_type,
                effective_date=entry.effective_date,
                retrieval_date=entry.retrieval_date,
                page_number=draft.page_number,
                section_heading=draft.section_heading,
                content_sha256=sha256_text(draft.text),
                document_content_sha256=document_hash,
                ordinal=draft.ordinal,
                text=draft.text,
            )
            for draft in chunk_drafts
        )
        all_chunks.extend(chunks)
        document_results.append(
            DocumentIngestionResult(
                source_key=entry.source_key,
                relative_path=entry.relative_path,
                status=parsed.status,
                document_id=document_id,
                document_content_sha256=document_hash,
                chunk_count=len(chunks),
                messages=parsed.messages,
            )
        )

    return IngestionResult(
        corpus_version=manifest.corpus_version,
        documents=tuple(document_results),
        chunks=tuple(all_chunks),
    )
