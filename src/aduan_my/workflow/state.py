"""Typed JSON-only state and serialization helpers for the dispute workflow."""

from __future__ import annotations

import json
import operator
from datetime import datetime
from typing import Annotated, Literal, Protocol, TypedDict

from pydantic import BaseModel, TypeAdapter

from aduan_my.application.evidence_graph import EvidenceGraphSummary
from aduan_my.application.language_model_schemas import ConfirmedFact, EvidenceText
from aduan_my.domain.enums import DisputeType

type JsonValue = str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None
type JsonObject = dict[str, JsonValue]
type WorkflowOutcome = Literal[
    "IN_PROGRESS",
    "NEEDS_EVIDENCE",
    "UNSUPPORTED_DISPUTE",
    "HUMAN_RESEARCH_REQUIRED",
    "HUMAN_REVIEW_REQUIRED",
    "USER_APPROVAL_REQUIRED",
    "USER_REJECTED",
    "COMPLAINT_PACKAGE_READY",
]
type EventStatus = Literal["completed", "skipped", "abstained"]


class WorkflowEvent(TypedDict):
    """Content-free event safe for logs and future checkpoints."""

    node: str
    status: EventStatus


class EvidenceState(TypedDict):
    evidence_id: str
    text: str


class ConfirmedFactState(TypedDict):
    name: str
    value: str
    evidence_ids: list[str]


class RetrievalAttemptState(TypedDict):
    """One complete, immutable-in-practice retrieval diagnostic snapshot."""

    attempt: int
    query: str
    retrieved_chunks: list[JsonObject]
    context_chunks: list[JsonObject]
    context_truncated: bool
    source_available: bool
    score_threshold_met: bool
    query_coverage: float
    sufficient: bool
    failure_reason: str | None


class DisputeWorkflowState(TypedDict):
    """Complete graph state restricted to workflow data and JSON primitives."""

    schema_version: int
    case_id: str
    dispute_type: str
    created_at: str
    updated_at: str
    question: str
    requested_resolution: str
    evidence: list[EvidenceState]
    confirmed_facts: list[ConfirmedFactState]
    validated: bool
    evidence_complete: bool
    evidence_graph_summary: JsonObject
    missing_evidence_fields: list[str]
    extracted_facts: list[JsonObject]
    current_query: str
    attempted_queries: list[str]
    retrieval_attempts: int
    retrieval_history: list[RetrievalAttemptState]
    retrieved_chunks: list[JsonObject]
    context_chunks: list[JsonObject]
    context_truncated: bool
    retrieval_sufficient: bool
    retrieval_failure_reason: str | None
    draft: JsonObject | None
    citation_attempts: int
    citations_valid: bool | None
    citation_failure_reason: str | None
    verified_answer: JsonObject | None
    rendered_text: str | None
    evidence_resume_valid: bool | None
    evidence_resume_attempts: int
    approval_resume_valid: bool | None
    approval_resume_attempts: int
    last_resume_fingerprint: str | None
    processed_resume_fingerprints: list[str]
    approval_decision: str | None
    resume_error: str | None
    complaint_package: JsonObject | None
    outcome: WorkflowOutcome
    abstention_reason: str | None
    events: Annotated[list[WorkflowEvent], operator.add]


class WorkflowStateUpdate(TypedDict, total=False):
    validated: bool
    evidence_complete: bool
    evidence_graph_summary: JsonObject
    missing_evidence_fields: list[str]
    extracted_facts: list[JsonObject]
    current_query: str
    attempted_queries: list[str]
    retrieval_attempts: int
    retrieval_history: list[RetrievalAttemptState]
    retrieved_chunks: list[JsonObject]
    context_chunks: list[JsonObject]
    context_truncated: bool
    retrieval_sufficient: bool
    retrieval_failure_reason: str | None
    draft: JsonObject | None
    citation_attempts: int
    citations_valid: bool | None
    citation_failure_reason: str | None
    verified_answer: JsonObject | None
    rendered_text: str | None
    evidence: list[EvidenceState]
    confirmed_facts: list[ConfirmedFactState]
    evidence_resume_valid: bool | None
    evidence_resume_attempts: int
    approval_resume_valid: bool | None
    approval_resume_attempts: int
    last_resume_fingerprint: str | None
    processed_resume_fingerprints: list[str]
    approval_decision: str | None
    resume_error: str | None
    complaint_package: JsonObject | None
    outcome: WorkflowOutcome
    abstention_reason: str | None
    events: list[WorkflowEvent]


class WorkflowNode(Protocol):
    """Callable shape shared by dependency-bound graph nodes."""

    def __call__(self, state: DisputeWorkflowState) -> WorkflowStateUpdate: ...


_STATE_ADAPTER = TypeAdapter(DisputeWorkflowState)
_JSON_OBJECT_ADAPTER: TypeAdapter[JsonObject] = TypeAdapter(JsonObject)


def model_to_json_object(model: BaseModel) -> JsonObject:
    """Convert a validated model into primitives before it enters graph state."""

    return _JSON_OBJECT_ADAPTER.validate_json(model.model_dump_json())


def initial_workflow_state(
    *,
    case_id: str,
    dispute_type: DisputeType,
    created_at: datetime,
    question: str,
    requested_resolution: str,
    evidence: tuple[EvidenceText, ...],
    confirmed_facts: tuple[ConfirmedFact, ...],
) -> DisputeWorkflowState:
    """Create validated primitive initial state from application-owned records."""

    timestamp = created_at.isoformat()
    state: DisputeWorkflowState = {
        "schema_version": 6,
        "case_id": case_id,
        "dispute_type": dispute_type.value,
        "created_at": timestamp,
        "updated_at": timestamp,
        "question": question,
        "requested_resolution": requested_resolution,
        "evidence": [
            EvidenceState(evidence_id=item.evidence_id, text=item.text) for item in evidence
        ],
        "confirmed_facts": [
            ConfirmedFactState(
                name=fact.name.value,
                value=fact.value,
                evidence_ids=list(fact.evidence_ids),
            )
            for fact in confirmed_facts
        ],
        "validated": False,
        "evidence_complete": False,
        "evidence_graph_summary": model_to_json_object(EvidenceGraphSummary.empty()),
        "missing_evidence_fields": [],
        "extracted_facts": [],
        "current_query": question,
        "attempted_queries": [],
        "retrieval_attempts": 0,
        "retrieval_history": [],
        "retrieved_chunks": [],
        "context_chunks": [],
        "context_truncated": False,
        "retrieval_sufficient": False,
        "retrieval_failure_reason": None,
        "draft": None,
        "citation_attempts": 0,
        "citations_valid": None,
        "citation_failure_reason": None,
        "verified_answer": None,
        "rendered_text": None,
        "evidence_resume_valid": None,
        "evidence_resume_attempts": 0,
        "approval_resume_valid": None,
        "approval_resume_attempts": 0,
        "last_resume_fingerprint": None,
        "processed_resume_fingerprints": [],
        "approval_decision": None,
        "resume_error": None,
        "complaint_package": None,
        "outcome": "IN_PROGRESS",
        "abstention_reason": None,
        "events": [],
    }
    return _STATE_ADAPTER.validate_python(state)


def workflow_state_to_json(state: DisputeWorkflowState) -> str:
    """Validate and serialize state without accepting arbitrary Python objects."""

    validated = _STATE_ADAPTER.validate_python(state)
    return json.dumps(validated, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def validate_workflow_state(value: object) -> DisputeWorkflowState:
    """Validate a runtime mapping against the primitive-only state contract."""

    return _STATE_ADAPTER.validate_python(value)


def workflow_state_from_json(payload: str) -> DisputeWorkflowState:
    """Round-trip persisted JSON back into the exact typed state contract."""

    return _STATE_ADAPTER.validate_json(payload)
