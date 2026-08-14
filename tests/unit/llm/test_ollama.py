"""Offline contract tests for the Ollama OpenAI-compatible adapter."""

import json

import httpx

from aduan_my.adapters.llm.ollama import OllamaLanguageModel
from aduan_my.application.language_model_schemas import (
    GradeEvidenceSupportRequest,
    RewriteRetrievalQueryRequest,
)
from aduan_my.domain.enums import DisputeType


def test_ollama_parses_structured_openai_compatible_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url == httpx.URL("http://ollama.test/v1/chat/completions")
        assert body["model"] == "test-model"
        assert body["response_format"] == {"type": "json_object"}
        assert "RETURN_JSON_SCHEMA:" in body["messages"][1]["content"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"rewritten_query":"non-delivery order","preserved_terms":[]}'
                            )
                        }
                    }
                ]
            },
        )

    model = OllamaLanguageModel(
        base_url="http://ollama.test/v1",
        api_key="ollama",
        model_name="test-model",
        timeout_seconds=5,
        max_repair_attempts=0,
        transport=httpx.MockTransport(handler),
    )
    try:
        result = model.rewrite_retrieval_query(
            RewriteRetrievalQueryRequest(
                dispute_type=DisputeType.NON_DELIVERY,
                original_query="order was not delivered",
            )
        )
    finally:
        model.close()

    assert result.rewritten_query == "non-delivery order"


def test_ollama_sends_repair_request_after_invalid_structured_output() -> None:
    responses = iter(
        [
            {"choices": [{"message": {"content": "not-json"}}]},
            {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"grade":"unclear","supporting_evidence_ids":[],'
                                '"explanation":"Insufficient evidence."}'
                            )
                        }
                    }
                ]
            },
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=next(responses))

    model = OllamaLanguageModel(
        base_url="http://ollama.test/v1",
        api_key="ollama",
        model_name="test-model",
        timeout_seconds=5,
        max_repair_attempts=1,
        transport=httpx.MockTransport(handler),
    )
    try:
        result = model.grade_evidence_support(
            GradeEvidenceSupportRequest(
                proposed_claim="Synthetic order was not delivered.",
                supplied_evidence=({"evidence_id": "e1", "text": "Status unknown."},),
            )
        )
    finally:
        model.close()

    assert result.explanation == "Insufficient evidence."
