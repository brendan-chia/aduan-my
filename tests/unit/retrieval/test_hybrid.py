"""Offline tests for BM25, reciprocal-rank fusion, and evaluation regression gates."""

from __future__ import annotations

from pathlib import Path

from tests.fakes.chunks import synthetic_chunk
from tests.fakes.retrieval import DeterministicEmbeddingFake, InMemoryVectorIndexFake

from aduan_my.adapters.evaluation_files import load_evaluation_dataset
from aduan_my.adapters.retrieval.bm25_index import BM25LexicalIndex
from aduan_my.application.evaluate_retrieval import evaluate_retrieval
from aduan_my.application.hybrid_retrieval import HybridRetriever
from aduan_my.application.index_guidance import index_guidance_chunks
from aduan_my.domain.official_sources import OfficialSourceChunk
from aduan_my.domain.retrieval import (
    CitationMetadata,
    HybridRetrievalConfig,
    HybridRetrievalResult,
    RankDebug,
    RetrievalFilters,
    RetrievalMode,
)
from aduan_my.domain.retrieval_evaluation import RegressionThresholds


def _retriever() -> tuple[HybridRetriever, OfficialSourceChunk, OfficialSourceChunk]:
    delivery = synthetic_chunk(
        "Keep delivery tracking and the order record when a parcel was not delivered.",
        document_version="delivery-v1",
        ordinal=0,
        url="https://synthetic.example.gov.my/delivery",
    )
    refund = synthetic_chunk(
        "Preserve the refund request and merchant response about returning money.",
        document_version="refund-v1",
        ordinal=0,
        url="https://synthetic.example.gov.my/refund",
    )
    embedder = DeterministicEmbeddingFake()
    vector_index = InMemoryVectorIndexFake()
    chunks = (delivery, refund)
    index_guidance_chunks(chunks, embedder=embedder, index=vector_index)
    retriever = HybridRetriever(
        embedder=embedder,
        vector_index=vector_index,
        lexical_index=BM25LexicalIndex(chunks),
        config=HybridRetrievalConfig(
            dense_candidates=2,
            lexical_candidates=2,
            final_top_k=2,
            rrf_k=60,
        ),
    )
    return retriever, delivery, refund


def test_bm25_exact_terms_rank_expected_chunk_and_respect_filters() -> None:
    malaysia = synthetic_chunk(
        "Merchant refund response and requested resolution",
        document_version="my",
        ordinal=0,
    )
    elsewhere = synthetic_chunk(
        "Merchant refund refund refund response",
        document_version="sg",
        ordinal=0,
        jurisdiction="Singapore",
    )
    index = BM25LexicalIndex((elsewhere, malaysia))
    results = index.search(
        "refund response",
        top_k=5,
        filters=RetrievalFilters(jurisdiction="Malaysia"),
    )
    assert [result.chunk.chunk_id for result in results] == [malaysia.chunk_id]
    assert results[0].score > 0.0


def test_hybrid_fusion_deduplicates_and_exposes_rank_contributions() -> None:
    retriever, delivery, _refund = _retriever()
    results = retriever.retrieve("delivery tracking order", RetrievalMode.HYBRID)
    assert len({result.citation.chunk_id for result in results}) == len(results)
    assert results[0].citation.chunk_id == delivery.chunk_id
    assert results[0].debug.dense_rank == 1
    assert results[0].debug.lexical_rank == 1
    assert results[0].debug.fused_score == (
        results[0].debug.dense_rrf_contribution + results[0].debug.lexical_rrf_contribution
    )


def test_modes_are_distinct_and_final_top_k_is_enforced() -> None:
    retriever, _delivery, _refund = _retriever()
    lexical = retriever.retrieve("refund merchant", RetrievalMode.LEXICAL)
    dense = retriever.retrieve("refund merchant", RetrievalMode.DENSE)
    assert len(lexical) == 1
    assert lexical[0].debug.dense_rank is None
    assert dense[0].debug.lexical_rank is None
    assert all(result.debug.final_rank <= 2 for result in dense)


def test_regression_thresholds_fail_for_deliberately_broken_rankings() -> None:
    dataset, dataset_hash = load_evaluation_dataset(
        Path("data/evaluation/retrieval_questions.json")
    )
    irrelevant = synthetic_chunk(
        "Unrelated synthetic cooking instructions.",
        document_version="irrelevant",
        ordinal=0,
    )

    class BrokenRetriever:
        def retrieve(
            self, query: str, mode: RetrievalMode = RetrievalMode.HYBRID
        ) -> tuple[HybridRetrievalResult, ...]:
            del query, mode
            return (
                HybridRetrievalResult(
                    text=irrelevant.text,
                    citation=CitationMetadata.from_chunk(irrelevant),
                    debug=RankDebug(
                        final_rank=1,
                        dense_rank=1,
                        dense_score=0.1,
                        dense_rrf_contribution=1 / 61,
                        lexical_rrf_contribution=0.0,
                        fused_score=1 / 61,
                    ),
                ),
            )

    report = evaluate_retrieval(
        dataset,
        dataset_sha256=dataset_hash,
        retriever=BrokenRetriever(),
        config=HybridRetrievalConfig(),
        thresholds=RegressionThresholds(
            hybrid_recall_at_1=0.60,
            hybrid_recall_at_3=0.90,
            hybrid_mean_reciprocal_rank=0.70,
        ),
    )
    assert report.regression_passed is False
    assert not all(check.passed for check in report.threshold_checks)
