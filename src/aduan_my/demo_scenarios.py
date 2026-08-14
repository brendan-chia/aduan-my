"""Complete synthetic cases used by the offline demo and end-to-end tests."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, date, datetime

from aduan_my.application.language_model_schemas import ConfirmedFact, EvidenceText, FactName
from aduan_my.domain.enums import DisputeType
from aduan_my.domain.retrieval import (
    CitationMetadata,
    HybridRetrievalResult,
    RankDebug,
    RetrievalMode,
)
from aduan_my.workflow.state import DisputeWorkflowState, initial_workflow_state


@dataclass(frozen=True, slots=True)
class SyntheticScenario:
    """One fully synthetic case with an explicit expected workflow boundary."""

    scenario_id: str
    title: str
    dispute_type: DisputeType
    question: str
    requested_resolution: str
    evidence: tuple[EvidenceText, ...]
    confirmed_facts: tuple[ConfirmedFact, ...]
    expected_initial_outcome: str

    def initial_state(self) -> DisputeWorkflowState:
        """Create a fresh primitive workflow state for this scenario."""

        return initial_workflow_state(
            case_id=f"SYNTH-{self.scenario_id.upper()}-001",
            dispute_type=self.dispute_type,
            created_at=datetime(2026, 8, 1, 9, 0, tzinfo=UTC),
            question=self.question,
            requested_resolution=self.requested_resolution,
            evidence=self.evidence,
            confirmed_facts=self.confirmed_facts,
        )


def successful_refused_refund_scenario() -> SyntheticScenario:
    """A complete refused-refund case that reaches explicit approval."""

    evidence_id = "synthetic-refused-refund-evidence-001"
    evidence = EvidenceText(
        evidence_id=evidence_id,
        text=(
            "Synthetic order SYN-REFUND-001 was delivered. The synthetic refund request was "
            "made on 2026-07-10, and the merchant message says the refund was refused."
        ),
    )
    return SyntheticScenario(
        scenario_id="refused-refund-success",
        title="Successful refused-refund claim",
        dispute_type=DisputeType.REFUSED_REFUND,
        question="What educational guidance applies to this synthetic refused refund case?",
        requested_resolution="A refund for synthetic order SYN-REFUND-001.",
        evidence=(evidence,),
        confirmed_facts=(
            ConfirmedFact(
                name=FactName.REFUND_REQUEST_DATE,
                value="2026-07-10",
                evidence_ids=(evidence_id,),
            ),
            ConfirmedFact(
                name=FactName.MERCHANT_RESPONSE,
                value="refund refused",
                evidence_ids=(evidence_id,),
            ),
        ),
        expected_initial_outcome="USER_APPROVAL_REQUIRED",
    )


def incomplete_non_delivery_scenario() -> SyntheticScenario:
    """A non-delivery case that pauses until delivery-status evidence is supplied."""

    evidence_id = "synthetic-non-delivery-order-001"
    return SyntheticScenario(
        scenario_id="non-delivery-resume",
        title="Incomplete non-delivery claim requiring evidence and resume",
        dispute_type=DisputeType.NON_DELIVERY,
        question="What educational guidance applies to this synthetic non-delivery order?",
        requested_resolution="Delivery or a refund for synthetic order SYN-NONDELIVERY-001.",
        evidence=(
            EvidenceText(
                evidence_id=evidence_id,
                text=(
                    "Synthetic order SYN-NONDELIVERY-001 was placed on 2026-07-01. "
                    "The order record does not contain a delivery-status confirmation."
                ),
            ),
        ),
        confirmed_facts=(),
        expected_initial_outcome="NEEDS_EVIDENCE",
    )


def contradictory_refused_refund_scenario() -> SyntheticScenario:
    """A complete but contradictory claim that must stop for human review."""

    request_id = "synthetic-contradictory-request-001"
    approved_id = "synthetic-contradictory-message-approved-001"
    refused_id = "synthetic-contradictory-message-refused-001"
    return SyntheticScenario(
        scenario_id="contradictory-refund-review",
        title="Contradictory refused-refund claim requiring human review",
        dispute_type=DisputeType.REFUSED_REFUND,
        question="What educational guidance applies to this contradictory synthetic refund case?",
        requested_resolution="A refund for synthetic order SYN-CONFLICT-001.",
        evidence=(
            EvidenceText(
                evidence_id=request_id,
                text="Synthetic refund request recorded on 2026-07-11.",
            ),
            EvidenceText(
                evidence_id=approved_id,
                text="Synthetic merchant message A: refund approved.",
            ),
            EvidenceText(
                evidence_id=refused_id,
                text="Synthetic merchant message B: refund refused.",
            ),
        ),
        confirmed_facts=(
            ConfirmedFact(
                name=FactName.REFUND_REQUEST_DATE,
                value="2026-07-11",
                evidence_ids=(request_id,),
            ),
            ConfirmedFact(
                name=FactName.MERCHANT_RESPONSE,
                value="refund approved",
                evidence_ids=(approved_id,),
            ),
            ConfirmedFact(
                name=FactName.MERCHANT_RESPONSE,
                value="refund refused",
                evidence_ids=(refused_id,),
            ),
        ),
        expected_initial_outcome="HUMAN_REVIEW_REQUIRED",
    )


def all_synthetic_scenarios() -> tuple[SyntheticScenario, ...]:
    """Return scenarios in stable demo order."""

    return (
        successful_refused_refund_scenario(),
        incomplete_non_delivery_scenario(),
        contradictory_refused_refund_scenario(),
    )


def synthetic_guidance_result() -> HybridRetrievalResult:
    """Return one stable official-guidance-shaped result for fake-only runs."""

    text = (
        "Synthetic educational guidance for non-delivery and refused-refund disputes: keep the "
        "order record, delivery status, refund request date, merchant response, and requested "
        "resolution together for manual review."
    )
    document_version = "aduanmy-synthetic-demo-guidance-v1"
    document_hash = hashlib.sha256(document_version.encode("utf-8")).hexdigest()
    chunk_hash = hashlib.sha256(f"{document_version}:0:{text}".encode()).hexdigest()
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    chunk_id = f"chunk_v1_{chunk_hash}"
    citation = CitationMetadata(
        chunk_id=chunk_id,
        document_id=f"document_v1_{document_hash}",
        source_title="Synthetic AduanMY Demonstration Guidance",
        official_url="https://synthetic.example.gov.my/guidance/demo",
        jurisdiction="Malaysia",
        document_type="educational_guidance",
        effective_date=date(2026, 1, 15),
        retrieval_date=date(2026, 7, 31),
        page_number=None,
        section_heading="Synthetic demonstration guidance",
        content_sha256=content_hash,
    )
    return HybridRetrievalResult(
        text=text,
        citation=citation,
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


class SyntheticScenarioRetriever:
    """Deterministic retrieval fake used by the clean-start demo."""

    def __init__(self, result: HybridRetrievalResult | None = None) -> None:
        self._result = result or synthetic_guidance_result()
        self.calls: list[tuple[str, RetrievalMode]] = []

    def retrieve(
        self, query: str, mode: RetrievalMode = RetrievalMode.HYBRID
    ) -> tuple[HybridRetrievalResult, ...]:
        self.calls.append((query, mode))
        return (self._result,)
