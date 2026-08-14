"""Workflow-facing facade for the thin Streamlit demonstration."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from pydantic import ValidationError

from aduan_my.application.evidence_graph import (
    EvidenceGraphExport,
    export_workflow_evidence,
)
from aduan_my.application.evidence_intake import (
    EvidenceInspection,
    UploadedEvidence,
    inspect_evidence_uploads,
)
from aduan_my.application.grounded_rag_models import ContextChunk
from aduan_my.application.language_model_schemas import (
    ConfirmedFact,
    DraftCitedComplaintResponse,
    EvidenceText,
    ExtractedFact,
)
from aduan_my.application.ports.source_loading import DocumentTextExtractor
from aduan_my.application.prepare_complaint_package import ComplaintPackage
from aduan_my.domain.enums import DisputeType
from aduan_my.domain.retrieval import CitationMetadata, HybridRetrievalResult, RankDebug
from aduan_my.exceptions import (
    AduanMYError,
    LanguageModelError,
    RetrievalError,
    WorkflowResumeError,
)
from aduan_my.workflow.graph import DisputeWorkflowGraph
from aduan_my.workflow.resume import (
    ApprovalResumePayload,
    EvidenceResumePayload,
)
from aduan_my.workflow.runtime import (
    WorkflowRunResult,
    inspect_workflow,
    resume_workflow,
    start_workflow,
)
from aduan_my.workflow.state import DisputeWorkflowState, JsonObject, initial_workflow_state


class Clock(Protocol):
    """Application-owned clock seam for deterministic facade tests."""

    def now(self) -> datetime:
        """Return the current timezone-aware time."""


class IdentifierFactory(Protocol):
    """Application-owned ID seam for deterministic session tests."""

    def new_case_id(self) -> str:
        """Return a new domain case identifier."""

    def new_thread_id(self) -> str:
        """Return a new LangGraph thread identifier."""


class UtcClock:
    """Default wall clock used only at the composition boundary."""

    def now(self) -> datetime:
        """Return the current UTC timestamp."""

        return datetime.now(UTC)


class UuidIdentifierFactory:
    """Generate opaque local identifiers without putting an ID client in state."""

    def new_case_id(self) -> str:
        """Return a visibly synthetic case ID."""

        return f"SYNTH-{uuid.uuid4().hex[:12].upper()}"

    def new_thread_id(self) -> str:
        """Return a local persistence cursor."""

        return f"synthetic-thread-{uuid.uuid4().hex}"


@dataclass(frozen=True, slots=True)
class SessionIdentifiers:
    """The domain case ID and durable workflow thread ID shown to the user."""

    case_id: str
    thread_id: str


@dataclass(frozen=True, slots=True)
class ConfirmedFactInput:
    """A user-confirmed fact collected by the delivery adapter."""

    name: str
    value: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EvidenceView:
    """Evidence text and its visible workflow status."""

    evidence_id: str
    text: str
    status: str


@dataclass(frozen=True, slots=True)
class FactView:
    """A proposed or confirmed structured fact."""

    name: str
    value: str
    status: str | None
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TimelineView:
    """One strictly parseable timeline event."""

    event_id: str
    occurred_at: str
    description: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CitationView:
    """Resolved source metadata for a retrieved or cited passage."""

    token: str | None
    chunk_id: str
    title: str
    official_url: str
    page_number: int | None
    effective_date: str | None
    section_heading: str | None
    excerpt: str
    fused_score: float
    dense_rank: int | None
    lexical_rank: int | None


@dataclass(frozen=True, slots=True)
class RetrievalAttemptView:
    """Safe retrieval diagnostics without prompts or provider payloads."""

    attempt: int
    query: str
    source_available: bool
    score_threshold_met: bool
    query_coverage: float
    sufficient: bool
    failure_reason: str | None
    results: tuple[CitationView, ...]


@dataclass(frozen=True, slots=True)
class GraphNodeView:
    """A primitive graph node suitable for a read-only UI."""

    node_id: str
    node_type: str
    attributes: dict[str, str | int | float | bool | tuple[str, ...] | None]


@dataclass(frozen=True, slots=True)
class GraphEdgeView:
    """A primitive graph edge with provenance for explanation."""

    edge_id: str
    source_node_id: str
    target_node_id: str
    edge_type: str
    origin: str
    rationale: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GraphSummaryView:
    """Counts and conflict projections from the evidence graph."""

    node_count: int
    edge_count: int
    node_counts: dict[str, int]
    edge_counts: dict[str, int]
    timeline_event_ids: tuple[str, ...]
    unsupported_claim_ids: tuple[str, ...]
    conflicting_claim_ids: tuple[str, ...]
    conflicting_merchant_statement_ids: tuple[str, ...]
    missing_rule_requirements: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GraphView:
    """Complete JSON-safe graph projection for a read-only contradiction view."""

    nodes: tuple[GraphNodeView, ...]
    edges: tuple[GraphEdgeView, ...]
    summary: GraphSummaryView


@dataclass(frozen=True, slots=True)
class DraftClaimView:
    """One structured claim in the user-editable draft."""

    text: str
    supporting_chunk_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DraftView:
    """The validated structured complaint draft, excluding hidden prompts."""

    subject: str
    chronology: tuple[str, ...]
    issue_summary: str
    requested_resolution: str
    cited_claims: tuple[DraftClaimView, ...]
    evidence_ids: tuple[str, ...]
    placeholders: tuple[str, ...]
    disclaimer: str


@dataclass(frozen=True, slots=True)
class CaseSnapshot:
    """All user-visible state needed to render one workflow session."""

    identifiers: SessionIdentifiers
    dispute_type: str
    outcome: str
    status_label: str
    why_stopped: str
    input_needed: tuple[str, ...]
    interrupt_type: str | None
    system_notice: str | None
    evidence: tuple[EvidenceView, ...]
    extracted_facts: tuple[FactView, ...]
    confirmed_facts: tuple[FactView, ...]
    timeline: tuple[TimelineView, ...]
    graph: GraphView
    retrieved_citations: tuple[CitationView, ...]
    retrieval_attempts: tuple[RetrievalAttemptView, ...]
    draft: DraftView | None
    grounded_text: str | None
    package_id: str | None
    package_text: str | None
    submission_status: str


@dataclass(frozen=True, slots=True)
class FacadeError:
    """Safe error category and message intended for the UI."""

    code: str
    message: str


@dataclass(frozen=True, slots=True)
class FacadeResponse:
    """A facade operation result with no vendor or framework objects."""

    identifiers: SessionIdentifiers | None
    snapshot: CaseSnapshot | None
    error: FacadeError | None


class DemoFacade:
    """Coordinate user-facing workflow operations behind one application seam."""

    def __init__(
        self,
        *,
        workflow: DisputeWorkflowGraph,
        document_extractor: DocumentTextExtractor,
        max_evidence_bytes: int,
        clock: Clock | None = None,
        identifiers: IdentifierFactory | None = None,
        retrieval_setup_message: str | None = None,
    ) -> None:
        self._workflow = workflow
        self._document_extractor = document_extractor
        self._max_evidence_bytes = max_evidence_bytes
        self._clock = clock or UtcClock()
        self._identifiers = identifiers or UuidIdentifierFactory()
        self._retrieval_setup_message = retrieval_setup_message

    @property
    def retrieval_setup_message(self) -> str | None:
        """Return a safe maintainer-facing local-index notice, if any."""

        return self._retrieval_setup_message

    def new_session(self) -> SessionIdentifiers:
        """Create IDs for a new synthetic case without starting the workflow."""

        return SessionIdentifiers(
            case_id=self._identifiers.new_case_id(),
            thread_id=self._identifiers.new_thread_id(),
        )

    def inspect_uploads(
        self,
        uploads: tuple[UploadedEvidence, ...],
    ) -> EvidenceInspection:
        """Validate and extract uploads through the application intake service."""

        return inspect_evidence_uploads(
            uploads,
            extractor=self._document_extractor,
            max_bytes=self._max_evidence_bytes,
        )

    def start_case(
        self,
        *,
        identifiers: SessionIdentifiers,
        dispute_type: DisputeType,
        question: str,
        requested_resolution: str,
        evidence: tuple[EvidenceText, ...],
        confirmed_facts: tuple[ConfirmedFact, ...],
    ) -> FacadeResponse:
        """Start or safely re-open one durable synthetic workflow thread."""

        try:
            if not question.strip():
                raise ValueError("the synthetic question must not be blank")
            if not requested_resolution.strip():
                raise ValueError("the requested resolution must not be blank")
            state = initial_workflow_state(
                case_id=identifiers.case_id,
                dispute_type=dispute_type,
                created_at=self._clock.now(),
                question=question,
                requested_resolution=requested_resolution,
                evidence=evidence,
                confirmed_facts=confirmed_facts,
            )
            result = start_workflow(
                self._workflow,
                state,
                thread_id=identifiers.thread_id,
            )
        except Exception as exc:
            return self._failure_response(identifiers, exc)
        return self._success_response(identifiers, result)

    def load_session(self, *, thread_id: str) -> FacadeResponse:
        """Load a checkpointed session after a Streamlit rerun or restart."""

        try:
            result = inspect_workflow(self._workflow, thread_id=thread_id)
        except Exception as exc:
            return self._failure_response(
                SessionIdentifiers(case_id="", thread_id=thread_id),
                exc,
            )
        identifiers = SessionIdentifiers(case_id=result.state["case_id"], thread_id=thread_id)
        return self._success_response(identifiers, result)

    def resume_missing_evidence(
        self,
        *,
        thread_id: str,
        evidence: tuple[EvidenceText, ...],
        confirmed_facts: tuple[ConfirmedFact, ...],
    ) -> FacadeResponse:
        """Validate additions and resume the explicit missing-evidence interrupt."""

        identifiers = SessionIdentifiers(case_id="", thread_id=thread_id)
        try:
            payload = EvidenceResumePayload(
                evidence=evidence,
                confirmed_facts=confirmed_facts,
            )
            return self._resume(
                identifiers,
                payload.model_dump(mode="json"),
            )
        except Exception as exc:
            return self._failure_response(identifiers, exc)

    def resume_approval(self, *, thread_id: str, decision: str) -> FacadeResponse:
        """Resume only with an explicit approve/reject decision."""

        identifiers = SessionIdentifiers(case_id="", thread_id=thread_id)
        try:
            payload = ApprovalResumePayload(decision=decision)
            return self._resume(
                identifiers,
                payload.model_dump(mode="json"),
            )
        except Exception as exc:
            return self._failure_response(identifiers, exc)

    def _resume(
        self,
        identifiers: SessionIdentifiers,
        payload: JsonObject,
    ) -> FacadeResponse:
        result = resume_workflow(
            self._workflow,
            thread_id=identifiers.thread_id,
            resume_payload=payload,
        )
        resolved_identifiers = SessionIdentifiers(
            case_id=result.state["case_id"],
            thread_id=identifiers.thread_id,
        )
        return self._success_response(resolved_identifiers, result)

    def _success_response(
        self,
        identifiers: SessionIdentifiers,
        result: WorkflowRunResult,
    ) -> FacadeResponse:
        return FacadeResponse(
            identifiers=SessionIdentifiers(
                case_id=result.state["case_id"],
                thread_id=identifiers.thread_id,
            ),
            snapshot=self._snapshot(
                SessionIdentifiers(
                    case_id=result.state["case_id"],
                    thread_id=identifiers.thread_id,
                ),
                result,
            ),
            error=None,
        )

    def _failure_response(
        self,
        identifiers: SessionIdentifiers,
        error: Exception,
    ) -> FacadeResponse:
        facade_error = _facade_error(error)
        partial: FacadeResponse | None = None
        if identifiers.thread_id:
            try:
                result = inspect_workflow(self._workflow, thread_id=identifiers.thread_id)
            except Exception:
                result = None
            if result is not None:
                resolved = SessionIdentifiers(
                    case_id=result.state["case_id"],
                    thread_id=identifiers.thread_id,
                )
                partial = FacadeResponse(
                    identifiers=resolved,
                    snapshot=self._snapshot(resolved, result),
                    error=facade_error,
                )
        if partial is not None:
            return partial
        return FacadeResponse(
            identifiers=identifiers if identifiers.case_id else None,
            snapshot=None,
            error=facade_error,
        )

    def _snapshot(
        self,
        identifiers: SessionIdentifiers,
        result: WorkflowRunResult,
    ) -> CaseSnapshot:
        state = result.state
        graph_export = _graph_export(state)
        evidence = tuple(
            EvidenceView(
                evidence_id=item["evidence_id"],
                text=item["text"],
                status="supplied",
            )
            for item in state["evidence"]
        )
        confirmed = tuple(
            FactView(
                name=item["name"],
                value=item["value"],
                status="confirmed",
                evidence_ids=tuple(item["evidence_ids"]),
            )
            for item in state["confirmed_facts"]
        )
        extracted = tuple(_extracted_fact_view(item) for item in state["extracted_facts"])
        citations = _retrieved_citation_views(state["retrieved_chunks"])
        retrieval_attempts = _retrieval_attempt_views(state)
        draft = _draft_view(state["draft"]) if state["citations_valid"] is True else None
        package = (
            ComplaintPackage.model_validate(state["complaint_package"])
            if state["complaint_package"] is not None
            else None
        )
        timeline = tuple(
            TimelineView(
                event_id=event.event_id,
                occurred_at=event.occurred_at.isoformat(),
                description=event.description,
                evidence_ids=tuple(event.evidence_ids),
            )
            for event in graph_export.timeline_events
        )
        grounded_text = state["rendered_text"] if state["citations_valid"] is True else None
        package_text = (
            _build_download_text(
                state=state,
                evidence=evidence,
                confirmed_facts=confirmed,
                timeline=timeline,
                citations=_context_citation_views(state["context_chunks"]),
                draft=draft,
                grounded_text=grounded_text,
                package=package,
            )
            if package is not None
            else None
        )
        why_stopped, input_needed = _stop_explanation(state)
        interrupt_type = _interrupt_type(result)
        return CaseSnapshot(
            identifiers=identifiers,
            dispute_type=state["dispute_type"],
            outcome=state["outcome"],
            status_label=_status_label(state),
            why_stopped=why_stopped,
            input_needed=input_needed,
            interrupt_type=interrupt_type,
            system_notice=self._retrieval_setup_message,
            evidence=evidence,
            extracted_facts=extracted,
            confirmed_facts=confirmed,
            timeline=timeline,
            graph=_graph_view(graph_export),
            retrieved_citations=citations,
            retrieval_attempts=retrieval_attempts,
            draft=draft,
            grounded_text=grounded_text,
            package_id=package.package_id if package is not None else None,
            package_text=package_text,
            submission_status=(package.submission_status if package is not None else "not_created"),
        )


def _facade_error(error: Exception) -> FacadeError:
    if isinstance(error, LanguageModelError):
        return FacadeError(
            code="provider_unavailable",
            message=(
                "The configured structured language-model provider is unavailable or returned "
                "invalid structured data. No draft was created. Check the local provider and "
                "retry; provider details and prompts are intentionally hidden."
            ),
        )
    if isinstance(error, RetrievalError):
        return FacadeError(
            code="retrieval_unavailable",
            message=(
                "Official-guidance retrieval is unavailable. The case did not receive a grounded "
                "answer; check the local index/model setup and retry."
            ),
        )
    if isinstance(error, WorkflowResumeError):
        return FacadeError(
            code="session_unavailable",
            message=(
                "This saved session could not accept that action safely. Re-open the exact thread "
                "ID or start a new synthetic case."
            ),
        )
    if isinstance(error, (ValidationError, ValueError)):
        return FacadeError(code="invalid_input", message=str(error))
    if isinstance(error, AduanMYError):
        return FacadeError(
            code="workflow_error",
            message=(
                "The workflow stopped safely because a configured application component failed."
            ),
        )
    return FacadeError(
        code="workflow_error",
        message="The workflow stopped safely because the demonstration could not continue.",
    )


def _status_label(state: DisputeWorkflowState) -> str:
    if state["resume_error"] is not None:
        return "Paused — correction needed"
    labels = {
        "IN_PROGRESS": "Running",
        "NEEDS_EVIDENCE": "Paused — evidence needed",
        "UNSUPPORTED_DISPUTE": "Stopped — unsupported dispute type",
        "HUMAN_RESEARCH_REQUIRED": "Stopped — human research needed",
        "HUMAN_REVIEW_REQUIRED": "Stopped — human review needed",
        "USER_APPROVAL_REQUIRED": "Paused — approval required",
        "USER_REJECTED": "Finished — draft rejected",
        "COMPLAINT_PACKAGE_READY": "Finished — manual package ready",
    }
    return labels.get(state["outcome"], "Workflow status unavailable")


def _stop_explanation(state: DisputeWorkflowState) -> tuple[str, tuple[str, ...]]:
    if state["resume_error"] is not None:
        return (
            "The previous resume input was rejected by the workflow validation boundary. "
            "Correct the synthetic values and try again.",
            ("Provide a valid bounded resume payload.",),
        )
    outcome = state["outcome"]
    if outcome == "NEEDS_EVIDENCE":
        return (
            "The workflow stopped before retrieval because required evidence is missing or not "
            "confirmed.",
            tuple(state["missing_evidence_fields"]),
        )
    if outcome == "UNSUPPORTED_DISPUTE":
        return (
            "This dispute is outside AduanMY's two supported synthetic e-commerce categories.",
            (),
        )
    if outcome == "HUMAN_RESEARCH_REQUIRED":
        reason = state["retrieval_failure_reason"] or "retrieval was not sufficient"
        return (
            f"The workflow stopped after its bounded retrieval attempts: {reason}.",
            ("Review the official-source corpus or research the missing guidance manually.",),
        )
    if outcome == "HUMAN_REVIEW_REQUIRED":
        reason = (
            state["citation_failure_reason"]
            or state["abstention_reason"]
            or "citation validation did not succeed"
        )
        return (
            f"The workflow stopped because it could not produce a citation-safe draft: {reason}.",
            ("Review the evidence and retrieved official passages manually.",),
        )
    if outcome == "USER_APPROVAL_REQUIRED":
        return (
            "The verified draft is paused for explicit user approval. Approval authorizes only a "
            "local manual-use package; it never authorizes submission.",
            ("Approve, reject, or leave the draft paused for later review.",),
        )
    if outcome == "USER_REJECTED":
        return (
            "The draft was rejected by the user. No manual-use package was prepared.",
            (),
        )
    if outcome == "COMPLAINT_PACKAGE_READY":
        return (
            "The approved package is ready for manual use. AduanMY has not submitted or sent it.",
            (),
        )
    return ("The workflow is processing the synthetic case.", ())


def _interrupt_type(result: WorkflowRunResult) -> str | None:
    for value in result.interrupts:
        if isinstance(value, dict):
            interrupt_type = value.get("interrupt_type")
            if isinstance(interrupt_type, str):
                return interrupt_type
    return None


def _extracted_fact_view(value: JsonObject) -> FactView:
    fact = ExtractedFact.model_validate(value)
    return FactView(
        name=fact.name.value,
        value=fact.original_value,
        status=fact.status.value,
        evidence_ids=tuple(fact.evidence_ids),
    )


def _citation_view(
    *,
    citation: CitationMetadata,
    excerpt: str,
    token: str | None,
    debug: RankDebug,
) -> CitationView:
    return CitationView(
        token=token,
        chunk_id=citation.chunk_id,
        title=citation.source_title,
        official_url=str(citation.official_url),
        page_number=citation.page_number,
        effective_date=(
            citation.effective_date.isoformat() if citation.effective_date is not None else None
        ),
        section_heading=citation.section_heading,
        excerpt=excerpt,
        fused_score=debug.fused_score,
        dense_rank=debug.dense_rank,
        lexical_rank=debug.lexical_rank,
    )


def _retrieved_citation_views(values: Sequence[JsonObject]) -> tuple[CitationView, ...]:
    result: list[CitationView] = []
    for value in values:
        retrieved = HybridRetrievalResult.model_validate(value)
        result.append(
            _citation_view(
                citation=retrieved.citation,
                excerpt=retrieved.text,
                token=None,
                debug=retrieved.debug,
            )
        )
    return tuple(result)


def _context_citation_views(values: Sequence[JsonObject]) -> tuple[CitationView, ...]:
    result: list[CitationView] = []
    for value in values:
        context = ContextChunk.model_validate(value)
        result.append(
            _citation_view(
                citation=context.citation,
                excerpt=context.text,
                token=context.citation_token,
                debug=context.retrieval,
            )
        )
    return tuple(result)


def _retrieval_attempt_views(state: DisputeWorkflowState) -> tuple[RetrievalAttemptView, ...]:
    attempts: list[RetrievalAttemptView] = []
    for value in state["retrieval_history"]:
        attempts.append(
            RetrievalAttemptView(
                attempt=value["attempt"],
                query=value["query"],
                source_available=value["source_available"],
                score_threshold_met=value["score_threshold_met"],
                query_coverage=value["query_coverage"],
                sufficient=value["sufficient"],
                failure_reason=value["failure_reason"],
                results=_retrieved_citation_views(value["retrieved_chunks"]),
            )
        )
    return tuple(attempts)


def _draft_view(value: JsonObject | None) -> DraftView | None:
    if value is None:
        return None
    draft = DraftCitedComplaintResponse.model_validate(value)
    return DraftView(
        subject=draft.subject,
        chronology=tuple(draft.chronology),
        issue_summary=draft.issue_summary,
        requested_resolution=draft.requested_resolution,
        cited_claims=tuple(
            DraftClaimView(
                text=claim.text,
                supporting_chunk_ids=tuple(claim.supporting_chunk_ids),
            )
            for claim in draft.cited_claims
        ),
        evidence_ids=tuple(draft.evidence_ids),
        placeholders=tuple(draft.placeholders),
        disclaimer=draft.disclaimer,
    )


def _graph_export(state: DisputeWorkflowState) -> EvidenceGraphExport:
    evidence = tuple(EvidenceText.model_validate(item) for item in state["evidence"])
    facts = tuple(ConfirmedFact.model_validate(item) for item in state["confirmed_facts"])
    return export_workflow_evidence(evidence=evidence, confirmed_facts=facts)


def _graph_view(export: EvidenceGraphExport) -> GraphView:
    return GraphView(
        nodes=tuple(
            GraphNodeView(
                node_id=node.node_id,
                node_type=node.node_type.value,
                attributes=dict(node.attributes),
            )
            for node in export.nodes
        ),
        edges=tuple(
            GraphEdgeView(
                edge_id=edge.edge_id,
                source_node_id=edge.source_node_id,
                target_node_id=edge.target_node_id,
                edge_type=edge.edge_type.value,
                origin=edge.provenance.origin,
                rationale=edge.provenance.rationale,
                evidence_ids=tuple(edge.provenance.evidence_ids),
            )
            for edge in export.edges
        ),
        summary=GraphSummaryView(
            node_count=export.summary.node_count,
            edge_count=export.summary.edge_count,
            node_counts=dict(export.summary.node_counts),
            edge_counts=dict(export.summary.edge_counts),
            timeline_event_ids=tuple(export.summary.timeline_event_ids),
            unsupported_claim_ids=tuple(export.summary.unsupported_claim_ids),
            conflicting_claim_ids=tuple(export.summary.conflicting_claim_ids),
            conflicting_merchant_statement_ids=tuple(
                export.summary.conflicting_merchant_statement_ids
            ),
            missing_rule_requirements=tuple(export.summary.missing_rule_requirements),
        ),
    )


def _build_download_text(
    *,
    state: DisputeWorkflowState,
    evidence: tuple[EvidenceView, ...],
    confirmed_facts: tuple[FactView, ...],
    timeline: tuple[TimelineView, ...],
    citations: tuple[CitationView, ...],
    draft: DraftView | None,
    grounded_text: str | None,
    package: ComplaintPackage,
) -> str:
    """Build a readable manual-use artifact from already-validated state."""

    lines = [
        "ADUANMY SYNTHETIC CASE PACKAGE",
        (
            "Educational demonstration only. This package is for manual use and has not been "
            "submitted."
        ),
        "",
        f"Case ID: {state['case_id']}",
        f"Dispute type: {state['dispute_type']}",
        f"Package ID: {package.package_id}",
        f"Submission status: {package.submission_status}",
        "",
        "EVIDENCE",
    ]
    lines.extend(f"- {item.evidence_id}: {item.text}" for item in evidence)
    lines.append("")
    lines.append("CONFIRMED FACTS")
    lines.extend(
        f"- {fact.name}: {fact.value} [evidence: {', '.join(fact.evidence_ids)}]"
        for fact in confirmed_facts
    )
    lines.append("")
    lines.append("TIMELINE")
    if timeline:
        lines.extend(f"- {event.occurred_at}: {event.description}" for event in timeline)
    else:
        lines.append("- No strictly parseable date claims were confirmed.")
    lines.append("")
    lines.append("DRAFT")
    if draft is None:
        lines.append("- No complaint draft was stored.")
    else:
        lines.extend(
            (
                f"Subject: {draft.subject}",
                "Chronology:",
                *(f"- {item}" for item in draft.chronology),
                f"Issue: {draft.issue_summary}",
                f"Requested resolution: {draft.requested_resolution}",
                f"Disclaimer: {draft.disclaimer}",
            )
        )
        if draft.placeholders:
            lines.append(f"Placeholders: {', '.join(draft.placeholders)}")
    lines.append("")
    lines.append("GROUNDED INFORMATION")
    lines.append(grounded_text or package.rendered_text)
    lines.append("")
    lines.append("CITATIONS")
    if citations:
        for citation in citations:
            page = str(citation.page_number) if citation.page_number is not None else "unknown"
            effective = citation.effective_date or "unknown"
            token = f"{citation.token} " if citation.token else ""
            lines.append(
                f"- {token}{citation.title}; official URL: {citation.official_url}; "
                f"page: {page}; effective date: {effective}; chunk: {citation.chunk_id}"
            )
    else:
        lines.append("- No resolved citations.")
    return "\n".join(lines) + "\n"
