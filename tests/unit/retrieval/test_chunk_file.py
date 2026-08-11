"""Strict Step 2 JSONL loading tests."""

from pathlib import Path

import pytest
from tests.fakes.chunks import synthetic_chunk

from aduan_my.adapters.ingestion.chunk_file import load_chunks_jsonl
from aduan_my.exceptions import ChunkFileError


def test_identical_duplicate_jsonl_record_is_deduplicated(tmp_path: Path) -> None:
    chunk = synthetic_chunk("Synthetic delivery", document_version="v1", ordinal=0)
    path = tmp_path / "chunks.jsonl"
    line = chunk.model_dump_json()
    path.write_text(f"{line}\n{line}\n", encoding="utf-8")
    assert load_chunks_jsonl(path) == (chunk,)


def test_malformed_or_empty_jsonl_is_rejected(tmp_path: Path) -> None:
    malformed = tmp_path / "malformed.jsonl"
    malformed.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ChunkFileError, match="line 1"):
        load_chunks_jsonl(malformed)

    empty = tmp_path / "empty.jsonl"
    empty.write_text("\n", encoding="utf-8")
    with pytest.raises(ChunkFileError, match="no records"):
        load_chunks_jsonl(empty)
