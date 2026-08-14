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
            "ADUANMY_LANGUAGE_MODEL_PROVIDER": "ollama",
            "ADUANMY_OLLAMA_BASE_URL": "http://127.0.0.1:11434/v1",
            "ADUANMY_OLLAMA_MODEL": "configured-model",
            "ADUANMY_OLLAMA_API_KEY": "synthetic-key",
            "ADUANMY_OLLAMA_TIMEOUT_SECONDS": "12",
            "ADUANMY_LLM_REPAIR_ATTEMPTS": "0",
            "ADUANMY_CHECKPOINT_DB_PATH": "var/test-checkpoints.sqlite3",
        }
    )
    assert config == AppConfig(
        environment="test",
        log_level="DEBUG",
        max_evidence_bytes=2048,
        max_revision_attempts=3,
        language_model_provider="ollama",
        ollama_base_url="http://127.0.0.1:11434/v1",
        ollama_model="configured-model",
        ollama_api_key="synthetic-key",
        ollama_timeout_seconds=12,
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
        ({"ADUANMY_LANGUAGE_MODEL_PROVIDER": "other"}, "must be fake or ollama"),
        ({"ADUANMY_OLLAMA_BASE_URL": " "}, "OLLAMA_BASE_URL must not be blank"),
        ({"ADUANMY_OLLAMA_MODEL": " "}, "OLLAMA_MODEL must not be blank"),
        ({"ADUANMY_OLLAMA_TIMEOUT_SECONDS": "0"}, "greater than zero"),
        ({"ADUANMY_LLM_REPAIR_ATTEMPTS": "2"}, "must be between 0 and 1"),
        ({"ADUANMY_CHECKPOINT_DB_PATH": "  "}, "CHECKPOINT_DB_PATH must not be blank"),
    ],
)
def test_invalid_config_is_rejected(values: dict[str, str], message: str) -> None:
    with pytest.raises(ConfigurationError, match=message):
        load_config(values)


def test_ollama_api_key_is_required_when_ollama_is_selected() -> None:
    assert load_config({"ADUANMY_LANGUAGE_MODEL_PROVIDER": "fake"}).ollama_api_key == "ollama"
    with pytest.raises(ConfigurationError, match="OLLAMA_API_KEY must not be blank"):
        load_config(
            {
                "ADUANMY_LANGUAGE_MODEL_PROVIDER": "ollama",
                "ADUANMY_OLLAMA_API_KEY": " ",
            }
        )


def test_api_key_is_redacted_from_config_representation() -> None:
    config = load_config(
        {
            "ADUANMY_LANGUAGE_MODEL_PROVIDER": "ollama",
            "ADUANMY_OLLAMA_API_KEY": "do-not-display",
        }
    )
    assert "do-not-display" not in repr(config)
