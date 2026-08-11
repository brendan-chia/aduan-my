"""Deterministic, offline language-model adapter for tests and local development."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import TypeVar

from pydantic import ValidationError

from aduan_my.adapters.llm.prompting import LanguageModelTask
from aduan_my.application.language_model_schemas import (
    CitedClaim,
    DraftCitedComplaintRequest,
    DraftCitedComplaintResponse,
    ExtractDisputeFactsRequest,
    ExtractDisputeFactsResponse,
    ExtractedFact,
    FactName,
    FactStatus,
    GradeEvidenceSupportRequest,
    GradeEvidenceSupportResponse,
    LanguageModelSchema,
    RewriteRetrievalQueryRequest,
    RewriteRetrievalQueryResponse,
    SupportGrade,
)
from aduan_my.application.language_model_validation import (
    validate_draft_references,
    validate_extracted_fact_references,
    validate_grade_references,
)
from aduan_my.exceptions import LanguageModelError, MalformedLanguageModelOutputError

ResponseT = TypeVar("ResponseT", bound=LanguageModelSchema)
ScriptedOutcome = str | LanguageModelError

_LOGGER = logging.getLogger(__name__)


class DeterministicFakeLanguageModel:
    """Return deterministic structured results or explicitly scripted failures."""

    def __init__(
        self,
        scripted_outcomes: Mapping[LanguageModelTask, tuple[ScriptedOutcome, ...]] | None = None,
        *,
        max_repair_attempts: int = 1,
    ) -> None:
        if max_repair_attempts not in {0, 1}:
            raise ValueError("max_repair_attempts must be zero or one")
        self._scripted_outcomes = dict(scripted_outcomes or {})
        self._max_repair_attempts = max_repair_attempts
        self._call_counts: dict[LanguageModelTask, int] = {}

    def call_count(self, task: LanguageModelTask) -> int:
        """Return calls for assertions without exposing request content."""

        return self._call_counts.get(task, 0)

    def _structured_response(
        self,
        task: LanguageModelTask,
        response_type: type[ResponseT],
        default: ResponseT,
        validate: Callable[[ResponseT], None] | None = None,
    ) -> ResponseT:
        outcomes = self._scripted_outcomes.get(task)
        for attempt in range(self._max_repair_attempts + 1):
            call_index = self._call_counts.get(task, 0)
            self._call_counts[task] = call_index + 1
            _LOGGER.info(
                "language_model_request task=%s attempt=%d provider=fake", task, attempt + 1
            )
            outcome: ScriptedOutcome = (
                outcomes[call_index]
                if outcomes is not None and call_index < len(outcomes)
                else default.model_dump_json()
            )
            if isinstance(outcome, LanguageModelError):
                raise outcome
            try:
                parsed = response_type.model_validate_json(outcome)
                if validate is not None:
                    validate(parsed)
                return parsed
            except (ValidationError, ValueError):
                _LOGGER.warning(
                    "language_model_schema_invalid task=%s attempt=%d provider=fake",
                    task,
                    attempt + 1,
                )
        raise MalformedLanguageModelOutputError(
            f"fake returned invalid structured output for {task.value} after "
            f"{self._max_repair_attempts + 1} attempt(s)"
        )

    def extract_dispute_facts(
        self, request: ExtractDisputeFactsRequest
    ) -> ExtractDisputeFactsResponse:
        first = request.evidence[0]
        default = ExtractDisputeFactsResponse(
            facts=(
                ExtractedFact(
                    name=FactName.MERCHANT_RESPONSE,
                    original_value=first.text,
                    evidence_ids=(first.evidence_id,),
                    status=FactStatus.PROPOSED,
                ),
            )
        )
        return self._structured_response(
            LanguageModelTask.EXTRACT_DISPUTE_FACTS,
            ExtractDisputeFactsResponse,
            default,
            lambda response: validate_extracted_fact_references(request, response),
        )

    def rewrite_retrieval_query(
        self, request: RewriteRetrievalQueryRequest
    ) -> RewriteRetrievalQueryResponse:
        default = RewriteRetrievalQueryResponse(
            rewritten_query=f"{request.dispute_type.value} {request.original_query}",
            preserved_terms=(request.original_query,),
        )
        return self._structured_response(
            LanguageModelTask.REWRITE_RETRIEVAL_QUERY,
            RewriteRetrievalQueryResponse,
            default,
        )

    def draft_cited_complaint(
        self, request: DraftCitedComplaintRequest
    ) -> DraftCitedComplaintResponse:
        default = DraftCitedComplaintResponse(
            subject=f"Synthetic {request.dispute_type.value} complaint",
            chronology=tuple(fact.value for fact in request.confirmed_facts),
            issue_summary="Synthetic dispute summary for manual review.",
            requested_resolution=request.requested_resolution,
            cited_claims=(
                CitedClaim(
                    text="See the supplied official guidance for educational information.",
                    supporting_chunk_ids=(request.retrieved_content[0].chunk_id,),
                ),
            ),
            evidence_ids=tuple(
                dict.fromkeys(
                    evidence_id
                    for fact in request.confirmed_facts
                    for evidence_id in fact.evidence_ids
                )
            ),
            placeholders=(),
            disclaimer="Educational drafting assistance only; this is not legal advice.",
        )
        return self._structured_response(
            LanguageModelTask.DRAFT_CITED_COMPLAINT,
            DraftCitedComplaintResponse,
            default,
            lambda response: validate_draft_references(request, response),
        )

    def grade_evidence_support(
        self, request: GradeEvidenceSupportRequest
    ) -> GradeEvidenceSupportResponse:
        default = GradeEvidenceSupportResponse(
            grade=SupportGrade.UNCLEAR,
            supporting_evidence_ids=(),
            explanation="The deterministic fake does not infer evidentiary support.",
        )
        return self._structured_response(
            LanguageModelTask.GRADE_EVIDENCE_SUPPORT,
            GradeEvidenceSupportResponse,
            default,
            lambda response: validate_grade_references(request, response),
        )
