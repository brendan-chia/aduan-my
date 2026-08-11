"""Application-owned contracts for dense, lexical, and hybrid retrieval."""

from collections.abc import Sequence
from typing import Protocol

from aduan_my.domain.retrieval import (
    HybridRetrievalResult,
    IndexMutation,
    RankedChunk,
    RetrievalFilters,
    RetrievalMode,
    ScoredChunk,
    StoredVector,
)


class EmbeddingPort(Protocol):
    @property
    def model_name(self) -> str:
        """Stable model identifier used for collection compatibility."""

    @property
    def dimension(self) -> int:
        """Number of scalar values produced for every embedding."""

    def embed_documents(self, texts: Sequence[str]) -> tuple[tuple[float, ...], ...]:
        """Embed passages in input order."""

    def embed_query(self, text: str) -> tuple[float, ...]:
        """Embed one retrieval query."""


class VectorIndexPort(Protocol):
    @property
    def collection_name(self) -> str:
        """Application-visible collection name."""

    def ensure_collection(self, dimension: int) -> None:
        """Create the collection or validate its existing vector dimension."""

    def replace_source(
        self,
        *,
        source_identity: str,
        document_id: str,
        records: Sequence[StoredVector],
    ) -> IndexMutation:
        """Delete older source versions and idempotently upsert current points."""

    def search(
        self,
        vector: Sequence[float],
        *,
        top_k: int,
        filters: RetrievalFilters,
    ) -> tuple[ScoredChunk, ...]:
        """Return scored chunks including complete payload metadata."""

    def point_count(self) -> int:
        """Return the exact number of stored points."""

    def close(self) -> None:
        """Release local storage resources."""


class LexicalIndexPort(Protocol):
    def search(
        self,
        query: str,
        *,
        top_k: int,
        filters: RetrievalFilters,
    ) -> tuple[RankedChunk, ...]:
        """Return deterministic lexical candidates with complete chunk metadata."""


class HybridRetrievalPort(Protocol):
    """Application-facing contract for inspectable hybrid retrieval results."""

    def retrieve(
        self, query: str, mode: RetrievalMode = RetrievalMode.HYBRID
    ) -> tuple[HybridRetrievalResult, ...]:
        """Return ranked chunks with fused-score diagnostics and citation metadata."""
