"""Offline deterministic embedding and vector-index fakes."""

import math
import re
from collections.abc import Sequence

from aduan_my.domain.retrieval import (
    IndexMutation,
    RetrievalFilters,
    ScoredChunk,
    StoredVector,
)
from aduan_my.exceptions import EmbeddingDimensionMismatchError


class DeterministicEmbeddingFake:
    """Tiny bilingual concept encoder for unit tests; not a quality model."""

    model_name = "deterministic-bilingual-fake-v1"
    dimension = 4

    def embed_documents(self, texts: Sequence[str]) -> tuple[tuple[float, ...], ...]:
        return tuple(self._embed(text) for text in texts)

    def embed_query(self, text: str) -> tuple[float, ...]:
        return self._embed(text)

    @staticmethod
    def _embed(text: str) -> tuple[float, ...]:
        normalized = re.sub(r"[^a-zA-ZÀ-ž]+", " ", text.casefold())
        delivery = sum(
            term in normalized
            for term in ("delivery", "delivered", "penghantaran", "sampai", "barang")
        )
        refund = sum(term in normalized for term in ("refund", "bayaran balik", "pulangan", "wang"))
        records = sum(
            term in normalized for term in ("record", "proof", "bukti", "receipt", "resit")
        )
        raw = (float(delivery), float(refund), float(records), 0.25)
        magnitude = math.sqrt(sum(component * component for component in raw))
        return tuple(component / magnitude for component in raw)


class InMemoryVectorIndexFake:
    """Cosine-search fake with source replacement and metadata filtering."""

    def __init__(
        self,
        *,
        collection_name: str = "fake_guidance",
        existing_dimension: int | None = None,
    ) -> None:
        self._collection_name = collection_name
        self._dimension = existing_dimension
        self._records: dict[str, StoredVector] = {}

    @property
    def collection_name(self) -> str:
        return self._collection_name

    def ensure_collection(self, dimension: int) -> None:
        if self._dimension is None:
            self._dimension = dimension
        elif self._dimension != dimension:
            raise EmbeddingDimensionMismatchError(
                f"collection dimension {self._dimension} does not match {dimension}"
            )

    def replace_source(
        self,
        *,
        source_identity: str,
        document_id: str,
        records: Sequence[StoredVector],
    ) -> IndexMutation:
        current_ids = {record.chunk.chunk_id for record in records}
        stale_ids = [
            chunk_id
            for chunk_id, stored in self._records.items()
            if stored.source_identity == source_identity
            and (
                stored.chunk.document_id != document_id or stored.chunk.chunk_id not in current_ids
            )
        ]
        for chunk_id in stale_ids:
            del self._records[chunk_id]
        for record in records:
            if self._dimension is None or len(record.vector) != self._dimension:
                raise EmbeddingDimensionMismatchError("record dimension mismatch")
            self._records[record.chunk.chunk_id] = record
        return IndexMutation(upserted_points=len(records), deleted_points=len(stale_ids))

    def search(
        self,
        vector: Sequence[float],
        *,
        top_k: int,
        filters: RetrievalFilters,
    ) -> tuple[ScoredChunk, ...]:
        if self._dimension is None or len(vector) != self._dimension:
            raise EmbeddingDimensionMismatchError("query dimension mismatch")
        scored = [
            ScoredChunk(score=self._cosine(vector, record.vector), chunk=record.chunk)
            for record in self._records.values()
            if self._matches(record, filters)
        ]
        scored.sort(key=lambda result: (-result.score, result.chunk.chunk_id))
        return tuple(scored[:top_k])

    def point_count(self) -> int:
        return len(self._records)

    def close(self) -> None:
        return None

    @staticmethod
    def _matches(record: StoredVector, filters: RetrievalFilters) -> bool:
        chunk = record.chunk
        if filters.jurisdiction is not None and chunk.jurisdiction != filters.jurisdiction:
            return False
        if filters.document_type is not None and chunk.document_type != filters.document_type:
            return False
        if filters.effective_date_from is not None and (
            chunk.effective_date is None or chunk.effective_date < filters.effective_date_from
        ):
            return False
        return not (
            filters.effective_date_to is not None
            and (chunk.effective_date is None or chunk.effective_date > filters.effective_date_to)
        )

    @staticmethod
    def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
        numerator = sum(a * b for a, b in zip(left, right, strict=True))
        left_norm = math.sqrt(sum(value * value for value in left))
        right_norm = math.sqrt(sum(value * value for value in right))
        return numerator / (left_norm * right_norm)
