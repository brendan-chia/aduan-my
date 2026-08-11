"""Configuration boundary tests."""

from pathlib import Path

import pytest

from aduan_my.config import AppConfig, load_config
from aduan_my.exceptions import ConfigurationError


def test_config_uses_defaults_without_mutating_environment() -> None:
    assert load_config({}) == AppConfig()


def test_config_reads_only_the_provided_snapshot() -> None:
    config = load_config(
        {
            "ADUANMY_ENVIRONMENT": "test",
            "ADUANMY_LOG_LEVEL": "debug",
            "ADUANMY_MAX_EVIDENCE_BYTES": "2048",
            "ADUANMY_MAX_REVISION_ATTEMPTS": "3",
            "ADUANMY_LANGUAGE_MODEL_PROVIDER": "gemini",
            "ADUANMY_GEMINI_MODEL": "configured-model",
            "GEMINI_API_KEY": "synthetic-key",
            "ADUANMY_GEMINI_TIMEOUT_SECONDS": "12",
            "ADUANMY_LLM_REPAIR_ATTEMPTS": "0",
            "ADUANMY_CHECKPOINT_DB_PATH": "var/test-checkpoints.sqlite3",
        }
    )
    assert config == AppConfig(
        environment="test",
        log_level="DEBUG",
        max_evidence_bytes=2048,
        max_revision_attempts=3,
        language_model_provider="gemini",
        gemini_model="configured-model",
        gemini_api_key="synthetic-key",
        gemini_timeout_seconds=12,
        language_model_repair_attempts=0,
        checkpoint_db_path=Path("var/test-checkpoints.sqlite3"),
    )


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"ADUANMY_ENVIRONMENT": "  "}, "must not be blank"),
        ({"ADUANMY_LOG_LEVEL": "verbose"}, "LOG_LEVEL is invalid"),
        ({"ADUANMY_MAX_EVIDENCE_BYTES": "lots"}, "must be an integer"),
        ({"ADUANMY_MAX_REVISION_ATTEMPTS": "0"}, "greater than zero"),
        ({"ADUANMY_LANGUAGE_MODEL_PROVIDER": "other"}, "must be fake or gemini"),
        ({"ADUANMY_GEMINI_MODEL": " "}, "GEMINI_MODEL must not be blank"),
        ({"ADUANMY_GEMINI_TIMEOUT_SECONDS": "0"}, "greater than zero"),
        ({"ADUANMY_LLM_REPAIR_ATTEMPTS": "2"}, "must be between 0 and 1"),
        ({"ADUANMY_CHECKPOINT_DB_PATH": "  "}, "CHECKPOINT_DB_PATH must not be blank"),
    ],
)
def test_invalid_config_is_rejected(values: dict[str, str], message: str) -> None:
    with pytest.raises(ConfigurationError, match=message):
        load_config(values)


def test_api_key_is_required_only_when_gemini_is_selected() -> None:
    assert load_config({"ADUANMY_LANGUAGE_MODEL_PROVIDER": "fake"}).gemini_api_key is None
    with pytest.raises(ConfigurationError, match="GEMINI_API_KEY is required"):
        load_config({"ADUANMY_LANGUAGE_MODEL_PROVIDER": "gemini"})


def test_api_key_is_redacted_from_config_representation() -> None:
    config = load_config(
        {
            "ADUANMY_LANGUAGE_MODEL_PROVIDER": "gemini",
            "GEMINI_API_KEY": "do-not-display",
        }
    )
    assert "do-not-display" not in repr(config)
