"""Gemini implementation of the narrow structured language-model port."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TypeVar

import httpx
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from aduan_my.adapters.llm.prompting import (
    SYSTEM_RULES,
    LanguageModelTask,
    build_prompt,
)
from aduan_my.application.language_model_schemas import (
    DraftCitedComplaintRequest,
    DraftCitedComplaintResponse,
    ExtractDisputeFactsRequest,
    ExtractDisputeFactsResponse,
    GradeEvidenceSupportRequest,
    GradeEvidenceSupportResponse,
    LanguageModelSchema,
    RewriteRetrievalQueryRequest,
    RewriteRetrievalQueryResponse,
)
from aduan_my.application.language_model_validation import (
    validate_draft_references,
    validate_extracted_fact_references,
    validate_grade_references,
)
from aduan_my.exceptions import (
    ConfigurationError,
    LanguageModelProviderError,
    LanguageModelTimeoutError,
    MalformedLanguageModelOutputError,
)

ResponseT = TypeVar("ResponseT", bound=LanguageModelSchema)

_LOGGER = logging.getLogger(__name__)


class GeminiLanguageModel:
    """Translate application schemas to and from the official Google Gen AI SDK."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        timeout_seconds: int,
        max_repair_attempts: int = 1,
    ) -> None:
        if not api_key.strip():
            raise ConfigurationError(
                "GEMINI_API_KEY is required when ADUANMY_LANGUAGE_MODEL_PROVIDER=gemini"
            )
        if not model_name.strip():
            raise ConfigurationError("ADUANMY_GEMINI_MODEL must not be blank")
        if timeout_seconds <= 0:
            raise ConfigurationError("ADUANMY_GEMINI_TIMEOUT_SECONDS must be greater than zero")
        if max_repair_attempts not in {0, 1}:
            raise ConfigurationError("ADUANMY_LLM_REPAIR_ATTEMPTS must be zero or one")
        self._model_name = model_name
        self._max_repair_attempts = max_repair_attempts
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=timeout_seconds * 1_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    @property
    def model_name(self) -> str:
        """Configured provider model identifier, retained only by the adapter."""

        return self._model_name

    def close(self) -> None:
        """Release the SDK's underlying HTTP resources."""

        self._client.close()

    def _generate(
        self,
        task: LanguageModelTask,
        request: LanguageModelSchema,
        response_type: type[ResponseT],
        validate: Callable[[ResponseT], None] | None = None,
    ) -> ResponseT:
        for attempt in range(self._max_repair_attempts + 1):
            _LOGGER.info(
                "language_model_request task=%s attempt=%d provider=gemini",
                task,
                attempt + 1,
            )
            try:
                response = self._client.models.generate_content(
                    model=self._model_name,
                    contents=build_prompt(task, request, repair=attempt > 0),
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_RULES,
                        temperature=0,
                        candidate_count=1,
                        response_mime_type="application/json",
                        response_schema=response_type,
                    ),
                )
            except httpx.TimeoutException as exc:
                _LOGGER.warning("language_model_timeout task=%s provider=gemini", task)
                raise LanguageModelTimeoutError(
                    f"Gemini timed out while performing {task.value}"
                ) from exc
            except errors.APIError as exc:
                if exc.code in {408, 504}:
                    _LOGGER.warning(
                        "language_model_timeout task=%s provider=gemini code=%d", task, exc.code
                    )
                    raise LanguageModelTimeoutError(
                        f"Gemini timed out while performing {task.value}"
                    ) from exc
                _LOGGER.warning(
                    "language_model_provider_error task=%s provider=gemini code=%d",
                    task,
                    exc.code,
                )
                raise LanguageModelProviderError(
                    f"Gemini could not perform {task.value} (provider code {exc.code})"
                ) from exc
            except Exception as exc:
                _LOGGER.warning(
                    "language_model_unexpected_error task=%s provider=gemini exception_type=%s",
                    task,
                    type(exc).__name__,
                )
                raise LanguageModelProviderError(f"Gemini could not perform {task.value}") from exc

            try:
                raw_text = response.text
                if not raw_text:
                    raise ValueError("provider response contained no text")
                parsed = response_type.model_validate_json(raw_text)
                if validate is not None:
                    validate(parsed)
                return parsed
            except (ValidationError, ValueError):
                _LOGGER.warning(
                    "language_model_schema_invalid task=%s attempt=%d provider=gemini",
                    task,
                    attempt + 1,
                )

        raise MalformedLanguageModelOutputError(
            f"Gemini returned invalid structured output for {task.value} after "
            f"{self._max_repair_attempts + 1} attempt(s)"
        )

    def extract_dispute_facts(
        self, request: ExtractDisputeFactsRequest
    ) -> ExtractDisputeFactsResponse:
        return self._generate(
            LanguageModelTask.EXTRACT_DISPUTE_FACTS,
            request,
            ExtractDisputeFactsResponse,
            lambda response: validate_extracted_fact_references(request, response),
        )

    def rewrite_retrieval_query(
        self, request: RewriteRetrievalQueryRequest
    ) -> RewriteRetrievalQueryResponse:
        return self._generate(
            LanguageModelTask.REWRITE_RETRIEVAL_QUERY,
            request,
            RewriteRetrievalQueryResponse,
        )

    def draft_cited_complaint(
        self, request: DraftCitedComplaintRequest
    ) -> DraftCitedComplaintResponse:
        return self._generate(
            LanguageModelTask.DRAFT_CITED_COMPLAINT,
            request,
            DraftCitedComplaintResponse,
            lambda response: validate_draft_references(request, response),
        )

    def grade_evidence_support(
        self, request: GradeEvidenceSupportRequest
    ) -> GradeEvidenceSupportResponse:
        return self._generate(
            LanguageModelTask.GRADE_EVIDENCE_SUPPORT,
            request,
            GradeEvidenceSupportResponse,
            lambda response: validate_grade_references(request, response),
        )
