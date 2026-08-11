"""Deterministic retrieval evaluation with explicit relevance judgments."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from aduan_my.domain.retrieval import HybridRetrievalConfig, HybridRetrievalResult, RetrievalMode
from aduan_my.domain.retrieval_evaluation import (
    LanguageCategory,
    LanguageMetrics,
    ModeEvaluation,
    QueryEvaluation,
    RegressionThresholds,
    RetrievalEvaluationDataset,
    RetrievalEvaluationItem,
    RetrievalEvaluationReport,
    RetrievalMetrics,
    ThresholdCheck,
)


class RetrievalRunner(Protocol):
    def retrieve(
        self, query: str, mode: RetrievalMode = RetrievalMode.HYBRID
    ) -> tuple[HybridRetrievalResult, ...]:
        """Retrieve cited results in deterministic rank order."""


def evaluate_retrieval(
    dataset: RetrievalEvaluationDataset,
    *,
    dataset_sha256: str,
    retriever: RetrievalRunner,
    config: HybridRetrievalConfig,
    thresholds: RegressionThresholds,
) -> RetrievalEvaluationReport:
    """Evaluate all three modes against fixed document/chunk judgments."""

    modes = tuple(
        _evaluate_mode(dataset.items, retriever=retriever, mode=mode) for mode in RetrievalMode
    )
    hybrid = next(result for result in modes if result.mode is RetrievalMode.HYBRID)
    checks = (
        _check("hybrid_recall_at_1", hybrid.overall.recall_at_1, thresholds.hybrid_recall_at_1),
        _check("hybrid_recall_at_3", hybrid.overall.recall_at_3, thresholds.hybrid_recall_at_3),
        _check(
            "hybrid_mean_reciprocal_rank",
            hybrid.overall.mean_reciprocal_rank,
            thresholds.hybrid_mean_reciprocal_rank,
        ),
    )
    return RetrievalEvaluationReport(
        dataset_version=dataset.dataset_version,
        dataset_sha256=dataset_sha256,
        corpus_version=dataset.corpus_version,
        config=config,
        modes=modes,
        threshold_checks=checks,
        regression_passed=all(check.passed for check in checks),
    )


def _evaluate_mode(
    items: Sequence[RetrievalEvaluationItem],
    *,
    retriever: RetrievalRunner,
    mode: RetrievalMode,
) -> ModeEvaluation:
    outcomes = tuple(
        _evaluate_item(item, retriever.retrieve(item.question, mode)) for item in items
    )
    by_language = tuple(
        LanguageMetrics(
            language=language,
            metrics=_metrics(
                tuple(outcome for outcome in outcomes if outcome.language is language)
            ),
        )
        for language in LanguageCategory
    )
    return ModeEvaluation(
        mode=mode,
        overall=_metrics(outcomes),
        by_language=by_language,
        queries=outcomes,
    )


def _evaluate_item(
    item: RetrievalEvaluationItem,
    results: Sequence[HybridRetrievalResult],
) -> QueryEvaluation:
    expected_chunks = set(item.expected_chunk_ids)
    expected_documents = set(item.expected_document_ids)
    first_rank = next(
        (
            rank
            for rank, result in enumerate(results, start=1)
            if result.citation.chunk_id in expected_chunks
            or result.citation.document_id in expected_documents
        ),
        None,
    )
    return QueryEvaluation(
        item_id=item.item_id,
        language=item.language,
        is_answerable=bool(expected_chunks or expected_documents),
        first_relevant_rank=first_rank,
        result_chunk_ids=tuple(result.citation.chunk_id for result in results),
        result_document_ids=tuple(result.citation.document_id for result in results),
    )


def _metrics(outcomes: Sequence[QueryEvaluation]) -> RetrievalMetrics:
    answerable = tuple(outcome for outcome in outcomes if outcome.is_answerable)
    answerable_count = len(answerable)

    def recall_at(k: int) -> float:
        if not answerable:
            return 0.0
        hits = sum(
            outcome.first_relevant_rank is not None and outcome.first_relevant_rank <= k
            for outcome in answerable
        )
        return hits / answerable_count

    mean_reciprocal_rank = (
        sum(
            0.0 if outcome.first_relevant_rank is None else 1.0 / outcome.first_relevant_rank
            for outcome in answerable
        )
        / answerable_count
        if answerable
        else 0.0
    )
    zero_result_rate = (
        sum(not outcome.result_chunk_ids for outcome in outcomes) / len(outcomes)
        if outcomes
        else 0.0
    )
    return RetrievalMetrics(
        total_questions=len(outcomes),
        answerable_questions=answerable_count,
        recall_at_1=recall_at(1),
        recall_at_3=recall_at(3),
        recall_at_5=recall_at(5),
        mean_reciprocal_rank=mean_reciprocal_rank,
        zero_result_rate=zero_result_rate,
    )


def _check(name: str, actual: float, minimum: float) -> ThresholdCheck:
    return ThresholdCheck(name=name, actual=actual, minimum=minimum, passed=actual >= minimum)
