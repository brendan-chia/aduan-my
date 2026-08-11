"""Offline Qdrant Local Mode adapter contract tests without model downloads."""

from datetime import date
from pathlib import Path

import pytest
from tests.fakes.chunks import synthetic_chunk

from aduan_my.adapters.retrieval.qdrant_index import QdrantLocalVectorIndex
from aduan_my.application.index_guidance import source_identity
from aduan_my.domain.retrieval import RetrievalFilters, StoredVector
from aduan_my.exceptions import EmbeddingDimensionMismatchError


def _record(text: str, version: str, vector: tuple[float, ...]) -> StoredVector:
    chunk = synthetic_chunk(text, document_version=version, ordinal=0)
    return StoredVector(source_identity=source_identity(chunk), vector=vector, chunk=chunk)


def test_qdrant_upsert_is_idempotent_and_new_version_replaces_old(tmp_path: Path) -> None:
    index = QdrantLocalVectorIndex(storage_path=tmp_path / "qdrant", collection_name="guidance")
    old = _record("Old refund passage", "v1", (0.0, 1.0, 0.0, 0.0))
    new = _record("New refund passage", "v2", (0.0, 1.0, 0.0, 0.0))
    try:
        index.ensure_collection(4)
        first = index.replace_source(
            source_identity=old.source_identity,
            document_id=old.chunk.document_id,
            records=(old,),
        )
        repeated = index.replace_source(
            source_identity=old.source_identity,
            document_id=old.chunk.document_id,
            records=(old,),
        )
        assert first.deleted_points == 0
        assert repeated.deleted_points == 0
        assert index.point_count() == 1

        replacement = index.replace_source(
            source_identity=new.source_identity,
            document_id=new.chunk.document_id,
            records=(new,),
        )
        assert replacement.deleted_points == 1
        assert index.point_count() == 1
        result = index.search((0.0, 1.0, 0.0, 0.0), top_k=1, filters=RetrievalFilters())
        assert result[0].chunk.document_id == new.chunk.document_id
    finally:
        index.close()


def test_qdrant_metadata_filters_and_dimension_validation(tmp_path: Path) -> None:
    index = QdrantLocalVectorIndex(storage_path=tmp_path / "qdrant", collection_name="guidance")
    current = _record("Refund guidance", "v1", (0.0, 1.0, 0.0, 0.0))
    try:
        index.ensure_collection(4)
        index.replace_source(
            source_identity=current.source_identity,
            document_id=current.chunk.document_id,
            records=(current,),
        )
        matches = index.search(
            (0.0, 1.0, 0.0, 0.0),
            top_k=5,
            filters=RetrievalFilters(
                jurisdiction="Malaysia",
                document_type="educational_guidance",
                effective_date_from=date(2026, 1, 1),
                effective_date_to=date(2026, 12, 31),
            ),
        )
        excluded = index.search(
            (0.0, 1.0, 0.0, 0.0),
            top_k=5,
            filters=RetrievalFilters(jurisdiction="Singapore"),
        )
        assert matches[0].chunk.chunk_id == current.chunk.chunk_id
        assert excluded == ()
        with pytest.raises(EmbeddingDimensionMismatchError):
            index.ensure_collection(3)
    finally:
        index.close()
