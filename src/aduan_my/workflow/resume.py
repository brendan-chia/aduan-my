"""Validated human resume payloads and idempotent evidence merging."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum

from pydantic import Field, TypeAdapter, model_validator

from aduan_my.application.language_model_schemas import (
    ConfirmedFact,
    EvidenceText,
    LanguageModelSchema,
)
from aduan_my.workflow.state import (
    ConfirmedFactState,
    DisputeWorkflowState,
    EvidenceState,
    JsonValue,
)


class ApprovalDecision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class EvidenceResumePayload(LanguageModelSchema):
    """Synthetic evidence supplied when a missing-evidence interrupt resumes."""

    evidence: tuple[EvidenceText, ...] = Field(default=(), max_length=50)
    confirmed_facts: tuple[ConfirmedFact, ...] = Field(default=(), max_length=50)

    @model_validator(mode="after")
    def evidence_ids_are_unique(self) -> EvidenceResumePayload:
        evidence_ids = tuple(item.evidence_id for item in self.evidence)
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("resume evidence IDs must be unique")
        return self

    @model_validator(mode="after")
    def contains_an_update(self) -> EvidenceResumePayload:
        if not self.evidence and not self.confirmed_facts:
            raise ValueError("resume payload must contain evidence or confirmed facts")
        return self


class ApprovalResumePayload(LanguageModelSchema):
    """Explicit human decision at the final approval interrupt."""

    decision: ApprovalDecision


_JSON_VALUE_ADAPTER: TypeAdapter[JsonValue] = TypeAdapter(JsonValue)


def resume_payload_fingerprint(value: object) -> str:
    """Return a stable, content-free identity for one JSON resume command."""

    validated = _JSON_VALUE_ADAPTER.validate_python(value)
    canonical = json.dumps(validated, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def merge_evidence_resume(
    state: DisputeWorkflowState,
    payload: EvidenceResumePayload,
) -> tuple[list[EvidenceState], list[ConfirmedFactState]] | None:
    """Merge exact additions idempotently, rejecting conflicting IDs or references."""

    evidence_by_id = {item["evidence_id"]: item["text"] for item in state["evidence"]}
    for item in payload.evidence:
        existing_text = evidence_by_id.get(item.evidence_id)
        if existing_text is not None and existing_text != item.text:
            return None
        evidence_by_id[item.evidence_id] = item.text

    supplied_ids = set(evidence_by_id)
    if any(not set(fact.evidence_ids) <= supplied_ids for fact in payload.confirmed_facts):
        return None

    evidence = [
        EvidenceState(evidence_id=evidence_id, text=text)
        for evidence_id, text in evidence_by_id.items()
    ]
    fact_keys = {
        (item["name"], item["value"], tuple(item["evidence_ids"]))
        for item in state["confirmed_facts"]
    }
    confirmed_facts = list(state["confirmed_facts"])
    for fact in payload.confirmed_facts:
        key = (fact.name.value, fact.value, fact.evidence_ids)
        if key in fact_keys:
            continue
        confirmed_facts.append(
            ConfirmedFactState(
                name=fact.name.value,
                value=fact.value,
                evidence_ids=list(fact.evidence_ids),
            )
        )
        fact_keys.add(key)
    return evidence, confirmed_facts
