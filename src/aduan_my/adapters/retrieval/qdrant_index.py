"""Qdrant Client Local Mode implementation of the vector index port."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any

from qdrant_client import QdrantClient, models

from aduan_my.domain.official_sources import OfficialSourceChunk
from aduan_my.domain.retrieval import (
    IndexMutation,
    RetrievalFilters,
    ScoredChunk,
    StoredVector,
)
from aduan_my.exceptions import EmbeddingDimensionMismatchError, VectorIndexError


class QdrantLocalVectorIndex:
    """Persistent in-process Qdrant collection with complete payload validation."""

    def __init__(self, *, storage_path: Path, collection_name: str) -> None:
        if not collection_name.strip():
            raise ValueError("collection_name must not be blank")
        storage_path.mkdir(parents=True, exist_ok=True)
        self._collection_name = collection_name
        self._client = QdrantClient(path=str(storage_path))
        self._dimension: int | None = None

    @property
    def collection_name(self) -> str:
        return self._collection_name

    def ensure_collection(self, dimension: int) -> None:
        if dimension <= 0:
            raise ValueError("embedding dimension must be greater than zero")
        try:
            if not self._client.collection_exists(self._collection_name):
                self._client.create_collection(
                    collection_name=self._collection_name,
                    vectors_config=models.VectorParams(
                        size=dimension,
                        distance=models.Distance.COSINE,
                    ),
                )
            vectors = self._client.get_collection(self._collection_name).config.params.vectors
        except Exception as exc:
            raise VectorIndexError(
                "could not create or inspect the local Qdrant collection"
            ) from exc
        if not isinstance(vectors, models.VectorParams):
            raise VectorIndexError(
                "named or sparse vectors are not supported by this dense baseline"
            )
        if vectors.size != dimension:
            raise EmbeddingDimensionMismatchError(
                f"collection dimension {vectors.size} does not match "
                f"embedding dimension {dimension}"
            )
        self._dimension = dimension

    def replace_source(
        self,
        *,
        source_identity: str,
        document_id: str,
        records: Sequence[StoredVector],
    ) -> IndexMutation:
        self._require_dimension()
        if any(record.source_identity != source_identity for record in records):
            raise VectorIndexError("record source identity does not match replacement scope")
        if any(record.chunk.document_id != document_id for record in records):
            raise VectorIndexError("record document ID does not match replacement scope")
        if any(len(record.vector) != self._dimension for record in records):
            raise EmbeddingDimensionMismatchError(
                "record vector dimension does not match collection"
            )

        existing = self._source_records(source_identity)
        current_chunk_ids = {record.chunk.chunk_id for record in records}
        stale_point_ids = [
            record.id
            for record in existing
            if record.payload is None
            or record.payload.get("document_id") != document_id
            or record.payload.get("chunk_id") not in current_chunk_ids
        ]
        try:
            if stale_point_ids:
                self._client.delete(
                    collection_name=self._collection_name,
                    points_selector=models.PointIdsList(points=stale_point_ids),
                    wait=True,
                )
            if records:
                self._client.upsert(
                    collection_name=self._collection_name,
                    wait=True,
                    points=[self._point(record) for record in records],
                )
        except Exception as exc:
            raise VectorIndexError("could not replace source points in local Qdrant") from exc
        return IndexMutation(upserted_points=len(records), deleted_points=len(stale_point_ids))

    def search(
        self,
        vector: Sequence[float],
        *,
        top_k: int,
        filters: RetrievalFilters,
    ) -> tuple[ScoredChunk, ...]:
        self._require_dimension()
        if len(vector) != self._dimension:
            raise EmbeddingDimensionMismatchError(
                "query vector dimension does not match collection"
            )
        try:
            points = self._client.query_points(
                collection_name=self._collection_name,
                query=list(vector),
                query_filter=self._qdrant_filter(filters),
                with_payload=True,
                with_vectors=False,
                limit=top_k,
            ).points
            return tuple(
                ScoredChunk(score=float(point.score), chunk=self._chunk_from_payload(point.payload))
                for point in points
            )
        except VectorIndexError:
            raise
        except Exception as exc:
            raise VectorIndexError("local Qdrant query failed") from exc

    def point_count(self) -> int:
        try:
            if not self._client.collection_exists(self._collection_name):
                return 0
            return self._client.count(collection_name=self._collection_name, exact=True).count
        except Exception as exc:
            raise VectorIndexError("could not count local Qdrant points") from exc

    def close(self) -> None:
        self._client.close()

    def _require_dimension(self) -> int:
        if self._dimension is None:
            raise VectorIndexError("ensure_collection must be called before index operations")
        return self._dimension

    def _source_records(self, source_identity: str) -> list[models.Record]:
        records: list[models.Record] = []
        offset: models.ExtendedPointId | None = None
        source_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="source_identity",
                    match=models.MatchValue(value=source_identity),
                )
            ]
        )
        try:
            while True:
                page, offset = self._client.scroll(
                    collection_name=self._collection_name,
                    scroll_filter=source_filter,
                    limit=256,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                )
                records.extend(page)
                if offset is None:
                    return records
        except Exception as exc:
            raise VectorIndexError("could not inspect existing source points") from exc

    def _point(self, record: StoredVector) -> models.PointStruct:
        payload = record.chunk.model_dump(mode="json")
        payload["source_identity"] = record.source_identity
        payload["effective_at"] = (
            datetime.combine(record.chunk.effective_date, time.min, tzinfo=UTC).isoformat()
            if record.chunk.effective_date is not None
            else None
        )
        return models.PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, record.chunk.chunk_id)),
            vector=list(record.vector),
            payload=payload,
        )

    @staticmethod
    def _chunk_from_payload(payload: Mapping[str, Any] | None) -> OfficialSourceChunk:
        if payload is None:
            raise VectorIndexError("retrieved point is missing citation payload")
        required_fields = OfficialSourceChunk.model_fields
        missing = set(required_fields) - set(payload)
        if missing:
            raise VectorIndexError(
                f"retrieved point is missing citation metadata: {', '.join(sorted(missing))}"
            )
        values = {name: payload[name] for name in required_fields}
        try:
            return OfficialSourceChunk.model_validate(values)
        except Exception as exc:
            raise VectorIndexError("retrieved point contains invalid citation metadata") from exc

    @staticmethod
    def _qdrant_filter(filters: RetrievalFilters) -> models.Filter | None:
        conditions: list[models.Condition] = []
        if filters.jurisdiction is not None:
            conditions.append(
                models.FieldCondition(
                    key="jurisdiction",
                    match=models.MatchValue(value=filters.jurisdiction),
                )
            )
        if filters.document_type is not None:
            conditions.append(
                models.FieldCondition(
                    key="document_type",
                    match=models.MatchValue(value=filters.document_type),
                )
            )
        if filters.effective_date_from is not None or filters.effective_date_to is not None:
            conditions.append(
                models.FieldCondition(
                    key="effective_at",
                    range=models.DatetimeRange(
                        gte=(
                            datetime.combine(
                                filters.effective_date_from,
                                time.min,
                                tzinfo=UTC,
                            )
                            if filters.effective_date_from is not None
                            else None
                        ),
                        lte=(
                            datetime.combine(
                                filters.effective_date_to,
                                time.max,
                                tzinfo=UTC,
                            )
                            if filters.effective_date_to is not None
                            else None
                        ),
                    ),
                )
            )
        return models.Filter(must=conditions) if conditions else None
