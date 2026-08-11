"""Application service for dense, lexical, and reciprocal-rank-fused retrieval."""

from __future__ import annotations

from dataclasses import dataclass

from aduan_my.application.ports.retrieval import EmbeddingPort, LexicalIndexPort, VectorIndexPort
from aduan_my.domain.official_sources import OfficialSourceChunk
from aduan_my.domain.retrieval import (
    CitationMetadata,
    HybridRetrievalConfig,
    HybridRetrievalResult,
    RankDebug,
    RankedChunk,
    RetrievalFilters,
    RetrievalMode,
)
from aduan_my.exceptions import EmbeddingDimensionMismatchError


@dataclass
class _AccumulatedRank:
    chunk: OfficialSourceChunk
    dense_rank: int | None = None
    lexical_rank: int | None = None
    dense_score: float | None = None
    lexical_score: float | None = None
    dense_contribution: float = 0.0
    lexical_contribution: float = 0.0

    @property
    def fused_score(self) -> float:
        return self.dense_contribution + self.lexical_contribution


class HybridRetriever:
    """Coordinates application-owned retrieval ports without vendor coupling."""

    def __init__(
        self,
        *,
        embedder: EmbeddingPort,
        vector_index: VectorIndexPort,
        lexical_index: LexicalIndexPort,
        config: HybridRetrievalConfig,
        filters: RetrievalFilters | None = None,
    ) -> None:
        self._embedder = embedder
        self._vector_index = vector_index
        self._lexical_index = lexical_index
        self._config = config
        self._filters = filters or RetrievalFilters()

    def retrieve(
        self, query: str, mode: RetrievalMode = RetrievalMode.HYBRID
    ) -> tuple[HybridRetrievalResult, ...]:
        normalized_query = query.strip()
        if not normalized_query:
            raise ValueError("query must not be blank")
        dense: tuple[RankedChunk, ...] = ()
        lexical: tuple[RankedChunk, ...] = ()
        if mode in {RetrievalMode.DENSE, RetrievalMode.HYBRID}:
            self._vector_index.ensure_collection(self._embedder.dimension)
            vector = self._embedder.embed_query(normalized_query)
            if len(vector) != self._embedder.dimension:
                raise EmbeddingDimensionMismatchError("query embedding dimension mismatch")
            dense = tuple(
                RankedChunk(score=result.score, chunk=result.chunk)
                for result in self._vector_index.search(
                    vector,
                    top_k=self._config.dense_candidates,
                    filters=self._filters,
                )
            )
        if mode in {RetrievalMode.LEXICAL, RetrievalMode.HYBRID}:
            lexical = self._lexical_index.search(
                normalized_query,
                top_k=self._config.lexical_candidates,
                filters=self._filters,
            )
        return self._fuse(dense, lexical)

    def _fuse(
        self,
        dense: tuple[RankedChunk, ...],
        lexical: tuple[RankedChunk, ...],
    ) -> tuple[HybridRetrievalResult, ...]:
        accumulated: dict[str, _AccumulatedRank] = {}
        for rank, candidate in enumerate(dense, start=1):
            item = accumulated.setdefault(
                candidate.chunk.chunk_id, _AccumulatedRank(chunk=candidate.chunk)
            )
            item.dense_rank = rank
            item.dense_score = candidate.score
            item.dense_contribution = 1.0 / (self._config.rrf_k + rank)
        for rank, candidate in enumerate(lexical, start=1):
            item = accumulated.setdefault(
                candidate.chunk.chunk_id, _AccumulatedRank(chunk=candidate.chunk)
            )
            if item.chunk != candidate.chunk:
                raise ValueError("retrievers returned conflicting records for one chunk ID")
            item.lexical_rank = rank
            item.lexical_score = candidate.score
            item.lexical_contribution = 1.0 / (self._config.rrf_k + rank)
        ordered = sorted(
            accumulated.values(),
            key=lambda item: (-item.fused_score, item.chunk.chunk_id),
        )[: self._config.final_top_k]
        return tuple(
            HybridRetrievalResult(
                text=item.chunk.text,
                citation=CitationMetadata.from_chunk(item.chunk),
                debug=RankDebug(
                    final_rank=rank,
                    dense_rank=item.dense_rank,
                    lexical_rank=item.lexical_rank,
                    dense_score=item.dense_score,
                    lexical_score=item.lexical_score,
                    dense_rrf_contribution=item.dense_contribution,
                    lexical_rrf_contribution=item.lexical_contribution,
                    fused_score=item.fused_score,
                ),
            )
            for rank, item in enumerate(ordered, start=1)
        )
