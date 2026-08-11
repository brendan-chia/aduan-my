"""Direct tests for deterministic corrective-retrieval signals."""

from tests.fakes.workflow import StaticHybridRetriever, workflow_retrieval_result

from aduan_my.application.grounded_rag import retrieve_grounding_context
from aduan_my.application.grounded_rag_models import GroundedRagConfig
from aduan_my.application.retrieval_sufficiency import (
    RetrievalSufficiencyAssessment,
    assess_retrieval_sufficiency,
)


def assess(
    query: str,
    retriever: StaticHybridRetriever,
    config: GroundedRagConfig | None = None,
) -> RetrievalSufficiencyAssessment:
    """Retrieve once and expose the deterministic sufficiency assessment."""

    policy = config or GroundedRagConfig()
    grounding = retrieve_grounding_context(query, retriever=retriever, config=policy)
    return assess_retrieval_sufficiency(query, grounding, policy)


def test_no_source_results_are_insufficient() -> None:
    result = assess("undelivered order", StaticHybridRetriever(()))

    assert result.sufficient is False
    assert result.source_available is False
    assert result.failure_reason == "no_official_source_results"


def test_score_below_threshold_is_insufficient() -> None:
    retrieved = workflow_retrieval_result()
    weak_debug = retrieved.debug.model_copy(update={"fused_score": 0.01})
    weak_result = retrieved.model_copy(update={"debug": weak_debug})

    result = assess(
        "undelivered order",
        StaticHybridRetriever((weak_result,)),
        GroundedRagConfig(minimum_fused_score=0.02),
    )

    assert result.source_available is True
    assert result.score_threshold_met is False
    assert result.failure_reason == "score_below_threshold"


def test_low_query_coverage_is_insufficient_despite_source_and_score() -> None:
    result = assess(
        "warranty replacement procedure",
        StaticHybridRetriever((workflow_retrieval_result(),)),
        GroundedRagConfig(minimum_query_coverage=0.5),
    )

    assert result.source_available is True
    assert result.score_threshold_met is True
    assert result.query_coverage == 0.0
    assert result.failure_reason == "insufficient_query_coverage"


def test_source_score_context_and_query_coverage_together_are_sufficient() -> None:
    result = assess(
        "order delivery status",
        StaticHybridRetriever((workflow_retrieval_result(),)),
        GroundedRagConfig(minimum_query_coverage=1.0),
    )

    assert result.source_available is True
    assert result.score_threshold_met is True
    assert result.query_coverage == 1.0
    assert result.sufficient is True
    assert result.failure_reason is None
