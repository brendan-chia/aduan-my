"""Ollama implementation of the structured language-model port."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, TypeVar

import httpx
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


class OllamaLanguageModel:
    """Call Ollama's local OpenAI-compatible API and validate every response."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model_name: str,
        timeout_seconds: int,
        max_repair_attempts: int = 1,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not base_url.strip():
            raise ConfigurationError("ADUANMY_OLLAMA_BASE_URL must not be blank")
        if not api_key.strip():
            raise ConfigurationError("ADUANMY_OLLAMA_API_KEY must not be blank")
        if not model_name.strip():
            raise ConfigurationError("ADUANMY_OLLAMA_MODEL must not be blank")
        if timeout_seconds <= 0:
            raise ConfigurationError("ADUANMY_OLLAMA_TIMEOUT_SECONDS must be greater than zero")
        if max_repair_attempts not in {0, 1}:
            raise ConfigurationError("ADUANMY_LLM_REPAIR_ATTEMPTS must be zero or one")
        self._base_url = base_url.rstrip("/")
        self._model_name = model_name
        self._max_repair_attempts = max_repair_attempts
        self._client = httpx.Client(
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=timeout_seconds,
            transport=transport,
        )

    @property
    def model_name(self) -> str:
        """Return the configured local model identifier."""

        return self._model_name

    def close(self) -> None:
        """Release the HTTP client's resources."""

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
                "language_model_request task=%s attempt=%d provider=ollama",
                task,
                attempt + 1,
            )
            payload = {
                "model": self._model_name,
                "messages": [
                    {"role": "system", "content": SYSTEM_RULES},
                    {
                        "role": "user",
                        "content": build_prompt(
                            task,
                            request,
                            repair=attempt > 0,
                            response_schema=response_type.model_json_schema(),
                        ),
                    },
                ],
                "temperature": 0,
                "stream": False,
                "response_format": {"type": "json_object"},
            }
            try:
                response = self._client.post(
                    f"{self._base_url}/chat/completions",
                    json=payload,
                )
                if response.status_code in {408, 504}:
                    raise LanguageModelTimeoutError(
                        f"Ollama timed out while performing {task.value}"
                    )
                response.raise_for_status()
                raw_text = self._response_text(response)
            except LanguageModelTimeoutError:
                _LOGGER.warning("language_model_timeout task=%s provider=ollama", task)
                raise
            except httpx.TimeoutException as exc:
                _LOGGER.warning("language_model_timeout task=%s provider=ollama", task)
                raise LanguageModelTimeoutError(
                    f"Ollama timed out while performing {task.value}"
                ) from exc
            except httpx.HTTPStatusError as exc:
                _LOGGER.warning(
                    "language_model_provider_error task=%s provider=ollama code=%d",
                    task,
                    exc.response.status_code,
                )
                raise LanguageModelProviderError(
                    f"Ollama could not perform {task.value} "
                    f"(provider code {exc.response.status_code})"
                ) from exc
            except httpx.RequestError as exc:
                _LOGGER.warning(
                    "language_model_provider_error task=%s provider=ollama exception_type=%s",
                    task,
                    type(exc).__name__,
                )
                raise LanguageModelProviderError(f"Ollama could not perform {task.value}") from exc
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                _LOGGER.warning(
                    "language_model_provider_error task=%s provider=ollama exception_type=%s",
                    task,
                    type(exc).__name__,
                )
                raise LanguageModelProviderError(
                    f"Ollama returned an invalid API response for {task.value}"
                ) from exc

            try:
                parsed = response_type.model_validate_json(raw_text)
                if validate is not None:
                    validate(parsed)
                return parsed
            except (ValidationError, ValueError):
                _LOGGER.warning(
                    "language_model_schema_invalid task=%s attempt=%d provider=ollama",
                    task,
                    attempt + 1,
                )

        raise MalformedLanguageModelOutputError(
            f"Ollama returned invalid structured output for {task.value} after "
            f"{self._max_repair_attempts + 1} attempt(s)"
        )

    @staticmethod
    def _response_text(response: httpx.Response) -> str:
        """Extract the assistant message without exposing provider payloads."""

        response_data: Any = response.json()
        raw_text = response_data["choices"][0]["message"]["content"]
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise ValueError("provider response contained no text")
        return raw_text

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
