"""Deterministic in-memory BM25 index for the reviewed local corpus."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence

from aduan_my.domain.official_sources import OfficialSourceChunk
from aduan_my.domain.retrieval import RankedChunk, RetrievalFilters

_TOKEN_PATTERN = re.compile(r"[^\W_]+", flags=re.UNICODE)


def tokenize(text: str) -> tuple[str, ...]:
    """Apply the fixed lexical policy: NFKC, case-folding, then Unicode words."""

    normalized = unicodedata.normalize("NFKC", text).casefold()
    return tuple(_TOKEN_PATTERN.findall(normalized))


class BM25LexicalIndex:
    """Small-corpus Okapi BM25 implementation with deterministic tie-breaking."""

    def __init__(
        self,
        chunks: Sequence[OfficialSourceChunk],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        if not chunks:
            raise ValueError("BM25 requires at least one chunk")
        if k1 <= 0.0 or not 0.0 <= b <= 1.0:
            raise ValueError("BM25 requires k1 > 0 and 0 <= b <= 1")
        unique = {chunk.chunk_id: chunk for chunk in chunks}
        if len(unique) != len(chunks):
            raise ValueError("BM25 input contains duplicate chunk IDs")
        self._chunks = tuple(sorted(chunks, key=lambda chunk: chunk.chunk_id))
        self._k1 = k1
        self._b = b
        self._tokens = tuple(
            tokenize(f"{chunk.section_heading or ''} {chunk.text}") for chunk in self._chunks
        )
        self._frequencies = tuple(Counter(tokens) for tokens in self._tokens)
        self._average_length = sum(map(len, self._tokens)) / len(self._tokens)
        self._document_frequency = Counter(
            token for tokens in self._tokens for token in set(tokens)
        )

    def search(
        self,
        query: str,
        *,
        top_k: int,
        filters: RetrievalFilters,
    ) -> tuple[RankedChunk, ...]:
        if top_k < 1:
            raise ValueError("top_k must be positive")
        query_terms = Counter(tokenize(query))
        scored: list[RankedChunk] = []
        for chunk, frequencies, tokens in zip(
            self._chunks, self._frequencies, self._tokens, strict=True
        ):
            if not _matches_filters(chunk, filters):
                continue
            score = sum(
                query_frequency * self._term_score(term, frequencies, len(tokens))
                for term, query_frequency in query_terms.items()
            )
            if score > 0.0:
                scored.append(RankedChunk(score=score, chunk=chunk))
        scored.sort(key=lambda result: (-result.score, result.chunk.chunk_id))
        return tuple(scored[:top_k])

    def _term_score(self, term: str, frequencies: Counter[str], length: int) -> float:
        frequency = frequencies[term]
        if frequency == 0:
            return 0.0
        document_count = len(self._chunks)
        document_frequency = self._document_frequency[term]
        inverse_frequency = math.log(
            1.0 + (document_count - document_frequency + 0.5) / (document_frequency + 0.5)
        )
        length_ratio = length / self._average_length
        denominator = frequency + self._k1 * (1.0 - self._b + self._b * length_ratio)
        return inverse_frequency * frequency * (self._k1 + 1.0) / denominator


def _matches_filters(chunk: OfficialSourceChunk, filters: RetrievalFilters) -> bool:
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
