"""Typed fake retrieval records and initial state for workflow tests."""

from datetime import UTC, datetime

from aduan_my.application.language_model_schemas import (
    ConfirmedFact,
    EvidenceText,
    FactName,
)
from aduan_my.domain.enums import DisputeType
from aduan_my.domain.retrieval import (
    CitationMetadata,
    HybridRetrievalResult,
    RankDebug,
    RetrievalMode,
)
from aduan_my.workflow.state import DisputeWorkflowState, initial_workflow_state
from tests.fakes.chunks import synthetic_chunk


class StaticHybridRetriever:
    """Return a fixed inspectable retrieval sequence without network access."""

    def __init__(self, results: tuple[HybridRetrievalResult, ...]) -> None:
        self.results = results
        self.calls: list[tuple[str, RetrievalMode]] = []

    def retrieve(
        self, query: str, mode: RetrievalMode = RetrievalMode.HYBRID
    ) -> tuple[HybridRetrievalResult, ...]:
        self.calls.append((query, mode))
        return self.results


class SequencedHybridRetriever:
    """Return one complete result set per bounded retrieval attempt."""

    def __init__(self, results_by_attempt: tuple[tuple[HybridRetrievalResult, ...], ...]) -> None:
        self.results_by_attempt = results_by_attempt
        self.calls: list[tuple[str, RetrievalMode]] = []

    def retrieve(
        self, query: str, mode: RetrievalMode = RetrievalMode.HYBRID
    ) -> tuple[HybridRetrievalResult, ...]:
        self.calls.append((query, mode))
        index = min(len(self.calls) - 1, len(self.results_by_attempt) - 1)
        return self.results_by_attempt[index]


def workflow_retrieval_result() -> HybridRetrievalResult:
    """Build one relevant synthetic official-source result."""

    chunk = synthetic_chunk(
        "Keep the order record and delivery status for an undelivered order.",
        document_version="workflow-v1",
        ordinal=0,
    )
    return HybridRetrievalResult(
        text=chunk.text,
        citation=CitationMetadata.from_chunk(chunk),
        debug=RankDebug(
            final_rank=1,
            dense_rank=1,
            lexical_rank=1,
            dense_score=0.8,
            lexical_score=2.0,
            dense_rrf_contribution=0.015,
            lexical_rrf_contribution=0.015,
            fused_score=0.03,
        ),
    )


def workflow_initial_state() -> DisputeWorkflowState:
    """Create deterministic synthetic state shared by node and graph tests."""

    return initial_workflow_state(
        case_id="SYNTH-WORKFLOW-001",
        dispute_type=DisputeType.NON_DELIVERY,
        created_at=datetime(2026, 8, 1, 9, 0, tzinfo=UTC),
        question="What guidance applies to my undelivered synthetic order?",
        requested_resolution="Delivery or a refund.",
        evidence=(
            EvidenceText(
                evidence_id="synthetic-evidence-1",
                text="Synthetic order remains undelivered.",
            ),
        ),
        confirmed_facts=(
            ConfirmedFact(
                name=FactName.DELIVERY_STATUS,
                value="Synthetic order remains undelivered.",
                evidence_ids=("synthetic-evidence-1",),
            ),
        ),
    )
