"""Deterministic retrieval-sufficiency signals for corrective RAG routing."""

from __future__ import annotations

import re
from dataclasses import dataclass

from aduan_my.application.grounded_rag_models import GroundedRagConfig, GroundingContextResult

_QUERY_TERM = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class RetrievalSufficiencyAssessment:
    """Explain the independent signals used to accept or correct retrieval."""

    sufficient: bool
    source_available: bool
    score_threshold_met: bool
    query_coverage: float
    failure_reason: str | None


def _terms(text: str) -> frozenset[str]:
    return frozenset(term for term in _QUERY_TERM.findall(text.casefold()) if len(term) >= 3)


def assess_retrieval_sufficiency(
    query: str,
    grounding: GroundingContextResult,
    config: GroundedRagConfig,
) -> RetrievalSufficiencyAssessment:
    """Combine source presence, score threshold, context validity, and lexical coverage."""

    source_available = bool(grounding.retrieved_chunks)
    score_threshold_met = any(
        chunk.debug.fused_score >= config.minimum_fused_score
        for chunk in grounding.retrieved_chunks
    )
    query_terms = _terms(query)
    retrieved_terms = _terms(" ".join(chunk.text for chunk in grounding.context_chunks))
    query_coverage = len(query_terms & retrieved_terms) / len(query_terms) if query_terms else 0.0

    if not source_available:
        failure_reason = "no_official_source_results"
    elif not score_threshold_met:
        failure_reason = "score_below_threshold"
    elif grounding.abstention_reason is not None:
        failure_reason = grounding.abstention_reason.value
    elif query_coverage < config.minimum_query_coverage:
        failure_reason = "insufficient_query_coverage"
    else:
        failure_reason = None
    return RetrievalSufficiencyAssessment(
        sufficient=failure_reason is None,
        source_available=source_available,
        score_threshold_met=score_threshold_met,
        query_coverage=query_coverage,
        failure_reason=failure_reason,
    )
