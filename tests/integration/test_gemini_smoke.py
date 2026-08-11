"""Credentialed Gemini smoke test; excluded from default test runs."""

import os

import pytest

from aduan_my.adapters.llm.gemini import GeminiLanguageModel
from aduan_my.application.language_model_schemas import (
    EvidenceForGrading,
    GradeEvidenceSupportRequest,
)
from aduan_my.config import DEFAULT_GEMINI_MODEL, load_config


@pytest.mark.integration
def test_gemini_structured_output_smoke() -> None:
    """Run only by explicit opt-in; it may consume quota or incur service cost."""

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        pytest.skip("set GEMINI_API_KEY to run the opt-in Gemini smoke test")
    config = load_config(
        {
            "ADUANMY_LANGUAGE_MODEL_PROVIDER": "gemini",
            "GEMINI_API_KEY": api_key,
            "ADUANMY_GEMINI_MODEL": os.environ.get("ADUANMY_GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        }
    )
    model = GeminiLanguageModel(
        api_key=config.gemini_api_key or "",
        model_name=config.gemini_model,
        timeout_seconds=config.gemini_timeout_seconds,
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
