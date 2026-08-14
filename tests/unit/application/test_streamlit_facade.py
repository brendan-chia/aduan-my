"""Service-level tests for the Streamlit-facing application facade."""

from datetime import UTC, datetime
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from tests.fakes.workflow import StaticHybridRetriever, workflow_retrieval_result

from aduan_my.adapters.llm.fake import DeterministicFakeLanguageModel
from aduan_my.adapters.llm.prompting import LanguageModelTask
from aduan_my.application.language_model_schemas import ConfirmedFact, EvidenceText, FactName
from aduan_my.application.streamlit_facade import (
    DemoFacade,
    SessionIdentifiers,
)
from aduan_my.domain.enums import DisputeType
from aduan_my.domain.official_sources import IngestionStatus, ParsedDocument
from aduan_my.exceptions import LanguageModelProviderError
from aduan_my.workflow.graph import build_dispute_workflow


class FixedClock:
    """Deterministic facade clock."""

    def now(self) -> datetime:
        return datetime(2026, 8, 1, 9, 0, tzinfo=UTC)


class PassthroughExtractor:
    """The facade tests do not need to parse an upload."""

    def parse(self, source_path: Path) -> ParsedDocument:
        del source_path
        return ParsedDocument(status=IngestionStatus.EMPTY_DOCUMENT)


class FixedIdentifiers:
    """Deterministic IDs for a facade test session."""

    def new_case_id(self) -> str:
        return "SYNTH-FACADE-001"

    def new_thread_id(self) -> str:
        return "synthetic-facade-thread"


def make_facade(
    *,
    retriever: StaticHybridRetriever | None = None,
    language_model: DeterministicFakeLanguageModel | None = None,
) -> DemoFacade:
    workflow = build_dispute_workflow(
        retriever=retriever or StaticHybridRetriever((workflow_retrieval_result(),)),
        language_model=language_model or DeterministicFakeLanguageModel(),
        checkpointer=InMemorySaver(),
    )
    return DemoFacade(
        workflow=workflow,
        document_extractor=PassthroughExtractor(),
        max_evidence_bytes=1_000,
        clock=FixedClock(),
        identifiers=FixedIdentifiers(),
    )


def complete_case_inputs() -> tuple[tuple[EvidenceText, ...], tuple[ConfirmedFact, ...]]:
    evidence_id = "synthetic-facade-evidence"
    return (
        (EvidenceText(evidence_id=evidence_id, text="Synthetic order was not delivered."),),
        (
            ConfirmedFact(
                name=FactName.DELIVERY_STATUS,
                value="not delivered",
                evidence_ids=(evidence_id,),
            ),
        ),
    )


def test_complete_case_pauses_then_approves_idempotently_and_loads_again() -> None:
    facade = make_facade()
    evidence, facts = complete_case_inputs()
    identifiers = facade.new_session()

    paused = facade.start_case(
        identifiers=identifiers,
        dispute_type=DisputeType.NON_DELIVERY,
        question="What guidance applies to the synthetic undelivered order?",
        requested_resolution="Delivery or a refund.",
        evidence=evidence,
        confirmed_facts=facts,
    )

    assert paused.error is None
    assert paused.snapshot is not None
    assert paused.snapshot.outcome == "USER_APPROVAL_REQUIRED"
    assert paused.snapshot.interrupt_type == "final_user_approval"
    assert paused.snapshot.retrieved_citations[0].title
    assert paused.snapshot.retrieved_citations[0].official_url.startswith("https://")
    assert paused.snapshot.graph.summary.node_count > 0

    approved = facade.resume_approval(
        thread_id=identifiers.thread_id,
        decision="approve",
    )
    duplicate = facade.resume_approval(
        thread_id=identifiers.thread_id,
        decision="approve",
    )
    loaded = facade.load_session(thread_id=identifiers.thread_id)

    assert approved.error is None
    assert approved.snapshot is not None
    assert approved.snapshot.outcome == "COMPLAINT_PACKAGE_READY"
    assert approved.snapshot.package_text is not None
    assert "official URL:" in approved.snapshot.package_text
    assert duplicate.error is None
    assert duplicate.snapshot == approved.snapshot
    assert loaded.error is None
    assert loaded.snapshot == approved.snapshot


def test_missing_evidence_resume_reaches_final_approval_boundary() -> None:
    facade = make_facade()
    evidence_id = "synthetic-missing-evidence"
    identifiers = SessionIdentifiers("SYNTH-MISSING-001", "synthetic-missing-thread")
    paused = facade.start_case(
        identifiers=identifiers,
        dispute_type=DisputeType.NON_DELIVERY,
        question="What guidance applies to this synthetic order?",
        requested_resolution="Delivery or a refund.",
        evidence=(EvidenceText(evidence_id=evidence_id, text="Synthetic order record."),),
        confirmed_facts=(),
    )

    assert paused.error is None
    assert paused.snapshot is not None
    assert paused.snapshot.outcome == "NEEDS_EVIDENCE"
    assert "delivery_status" in paused.snapshot.input_needed

    resumed = facade.resume_missing_evidence(
        thread_id=identifiers.thread_id,
        evidence=(),
        confirmed_facts=(
            ConfirmedFact(
                name=FactName.DELIVERY_STATUS,
                value="not delivered",
                evidence_ids=(evidence_id,),
            ),
        ),
    )

    assert resumed.error is None
    assert resumed.snapshot is not None
    assert resumed.snapshot.outcome == "USER_APPROVAL_REQUIRED"


def test_no_retrieval_results_are_explained_after_bounded_attempts() -> None:
    facade = make_facade(retriever=StaticHybridRetriever(()))
    evidence, facts = complete_case_inputs()

    response = facade.start_case(
        identifiers=SessionIdentifiers("SYNTH-NO-RESULTS", "synthetic-no-results"),
        dispute_type=DisputeType.NON_DELIVERY,
        question="A synthetic question with no matching source.",
        requested_resolution="A synthetic refund.",
        evidence=evidence,
        confirmed_facts=facts,
    )

    assert response.error is None
    assert response.snapshot is not None
    assert response.snapshot.outcome == "HUMAN_RESEARCH_REQUIRED"
    assert "no_official_source_results" in response.snapshot.why_stopped
    assert len(response.snapshot.retrieval_attempts) == 2
    assert response.snapshot.retrieved_citations == ()


def test_provider_failure_is_safe_and_does_not_expose_provider_payload() -> None:
    model = DeterministicFakeLanguageModel(
        {LanguageModelTask.EXTRACT_DISPUTE_FACTS: (LanguageModelProviderError("offline"),)}
    )
    facade = make_facade(language_model=model)
    evidence, facts = complete_case_inputs()

    response = facade.start_case(
        identifiers=SessionIdentifiers("SYNTH-PROVIDER", "synthetic-provider"),
        dispute_type=DisputeType.NON_DELIVERY,
        question="What applies to this synthetic order?",
        requested_resolution="A refund.",
        evidence=evidence,
        confirmed_facts=facts,
    )

    assert response.snapshot is not None
    assert response.error is not None
    assert response.error.code == "provider_unavailable"
    assert "offline" not in response.error.message
    assert "prompt" in response.error.message


def test_contradictory_confirmed_facts_remain_visible_in_graph_projection() -> None:
    facade = make_facade()
    evidence = (
        EvidenceText(evidence_id="synthetic-refund-a", text="Synthetic refund message A."),
        EvidenceText(evidence_id="synthetic-refund-b", text="Synthetic refund message B."),
    )
    facts = (
        ConfirmedFact(
            name=FactName.REFUND_REQUEST_DATE,
            value="2026-07-10",
            evidence_ids=("synthetic-refund-a",),
        ),
        ConfirmedFact(
            name=FactName.MERCHANT_RESPONSE,
            value="refund refused",
            evidence_ids=("synthetic-refund-a",),
        ),
        ConfirmedFact(
            name=FactName.MERCHANT_RESPONSE,
            value="refund approved",
            evidence_ids=("synthetic-refund-b",),
        ),
    )

    response = facade.start_case(
        identifiers=SessionIdentifiers("SYNTH-CONFLICT", "synthetic-conflict"),
        dispute_type=DisputeType.REFUSED_REFUND,
        question="Synthetic refund guidance.",
        requested_resolution="A synthetic refund.",
        evidence=evidence,
        confirmed_facts=facts,
    )

    assert response.snapshot is not None
    assert response.snapshot.graph.summary.conflicting_claim_ids
    assert any(edge.edge_type == "CONTRADICTS" for edge in response.snapshot.graph.edges)
