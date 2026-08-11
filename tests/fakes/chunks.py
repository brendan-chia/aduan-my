"""Synthetic official-source chunk factory shared by retrieval tests."""

import hashlib
from datetime import date

from aduan_my.domain.official_sources import OfficialSourceChunk


def synthetic_chunk(
    text: str,
    *,
    document_version: str,
    ordinal: int,
    url: str = "https://synthetic.example.gov.my/guidance",
    jurisdiction: str = "Malaysia",
    document_type: str = "educational_guidance",
    effective_date: date | None = date(2026, 1, 15),
) -> OfficialSourceChunk:
    document_hash = hashlib.sha256(document_version.encode()).hexdigest()
    chunk_hash = hashlib.sha256(f"{document_version}:{ordinal}:{text}".encode()).hexdigest()
    content_hash = hashlib.sha256(text.encode()).hexdigest()
    return OfficialSourceChunk(
        chunk_id=f"chunk_v1_{chunk_hash}",
        document_id=f"document_v1_{document_hash}",
        source_title=f"Synthetic {document_version} guidance",
        official_url=url,
        jurisdiction=jurisdiction,
        document_type=document_type,
        effective_date=effective_date,
        retrieval_date=date(2026, 7, 31),
        page_number=None,
        section_heading="Synthetic section",
        content_sha256=content_hash,
        document_content_sha256=document_hash,
        ordinal=ordinal,
        text=text,
    )
