"""Opt-in local Ollama smoke test; excluded from default test runs."""

import os

import httpx
import pytest

from aduan_my.adapters.llm.ollama import OllamaLanguageModel
from aduan_my.application.language_model_schemas import (
    EvidenceForGrading,
    GradeEvidenceSupportRequest,
)
from aduan_my.config import (
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    load_config,
)


@pytest.mark.integration
def test_ollama_structured_output_smoke() -> None:
    """Run only by explicit opt-in against the user's local Ollama service."""

    base_url = os.environ.get("ADUANMY_OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
    model_name = os.environ.get("ADUANMY_OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
    try:
        httpx.get(f"{base_url.rstrip('/')}/models", timeout=3).raise_for_status()
    except httpx.HTTPError:
        pytest.skip("start Ollama and make the configured model available to run this smoke test")

    config = load_config(
        {
            "ADUANMY_LANGUAGE_MODEL_PROVIDER": "ollama",
            "ADUANMY_OLLAMA_BASE_URL": base_url,
            "ADUANMY_OLLAMA_MODEL": model_name,
            "ADUANMY_OLLAMA_API_KEY": os.environ.get("ADUANMY_OLLAMA_API_KEY", "ollama"),
        }
    )
    model = OllamaLanguageModel(
        base_url=config.ollama_base_url,
        api_key=config.ollama_api_key,
        model_name=config.ollama_model,
        timeout_seconds=config.ollama_timeout_seconds,
        max_repair_attempts=config.language_model_repair_attempts,
    )
    try:
        result = model.grade_evidence_support(
            GradeEvidenceSupportRequest(
                proposed_claim="Synthetic order SYNTH-001 was not delivered.",
                supplied_evidence=(
                    EvidenceForGrading(
                        evidence_id="synthetic-status",
                        text="Synthetic delivery status for SYNTH-001: not delivered.",
                    ),
                ),
            )
        )
        assert result.explanation
    finally:
        model.close()
