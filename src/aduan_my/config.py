"""Application configuration loaded once at the composition boundary."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from aduan_my.exceptions import ConfigurationError

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_CHECKPOINT_DB_PATH = Path("var/checkpoints/aduanmy.sqlite3")


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Validated configuration passed explicitly to application components."""

    environment: str = "development"
    log_level: str = "INFO"
    max_evidence_bytes: int = 5_000_000
    max_revision_attempts: int = 2
    language_model_provider: str = "fake"
    gemini_model: str = DEFAULT_GEMINI_MODEL
    gemini_api_key: str | None = field(default=None, repr=False)
    gemini_timeout_seconds: int = 30
    language_model_repair_attempts: int = 1
    checkpoint_db_path: Path = DEFAULT_CHECKPOINT_DB_PATH


def _positive_int(values: Mapping[str, str], name: str, default: int) -> int:
    raw_value = values.get(name, str(default))
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer") from exc
    if value <= 0:
        raise ConfigurationError(f"{name} must be greater than zero")
    return value


def _bounded_int(
    values: Mapping[str, str], name: str, default: int, *, minimum: int, maximum: int
) -> int:
    raw_value = values.get(name, str(default))
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ConfigurationError(f"{name} must be between {minimum} and {maximum}")
    return value


def load_config(environ: Mapping[str, str] | None = None) -> AppConfig:
    """Build configuration from one environment snapshot.

    Passing a mapping keeps tests deterministic. No other module should read
    ``os.environ`` directly.
    """

    values = os.environ if environ is None else environ
    environment = values.get("ADUANMY_ENVIRONMENT", "development").strip()
    if not environment:
        raise ConfigurationError("ADUANMY_ENVIRONMENT must not be blank")
    log_level = values.get("ADUANMY_LOG_LEVEL", "INFO").strip().upper()
    if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ConfigurationError("ADUANMY_LOG_LEVEL is invalid")
    language_model_provider = values.get("ADUANMY_LANGUAGE_MODEL_PROVIDER", "fake").strip().lower()
    if language_model_provider not in {"fake", "gemini"}:
        raise ConfigurationError("ADUANMY_LANGUAGE_MODEL_PROVIDER must be fake or gemini")
    gemini_model = values.get("ADUANMY_GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
    if not gemini_model:
        raise ConfigurationError("ADUANMY_GEMINI_MODEL must not be blank")
    gemini_api_key = values.get("GEMINI_API_KEY")
    if gemini_api_key is not None:
        gemini_api_key = gemini_api_key.strip() or None
    if language_model_provider == "gemini" and gemini_api_key is None:
        raise ConfigurationError(
            "GEMINI_API_KEY is required when ADUANMY_LANGUAGE_MODEL_PROVIDER=gemini"
        )
    checkpoint_path_value = values.get(
        "ADUANMY_CHECKPOINT_DB_PATH", str(DEFAULT_CHECKPOINT_DB_PATH)
    ).strip()
    if not checkpoint_path_value:
        raise ConfigurationError("ADUANMY_CHECKPOINT_DB_PATH must not be blank")
    return AppConfig(
        environment=environment,
        log_level=log_level,
        max_evidence_bytes=_positive_int(values, "ADUANMY_MAX_EVIDENCE_BYTES", 5_000_000),
        max_revision_attempts=_positive_int(values, "ADUANMY_MAX_REVISION_ATTEMPTS", 2),
        language_model_provider=language_model_provider,
        gemini_model=gemini_model,
        gemini_api_key=gemini_api_key,
        gemini_timeout_seconds=_positive_int(values, "ADUANMY_GEMINI_TIMEOUT_SECONDS", 30),
        language_model_repair_attempts=_bounded_int(
            values,
            "ADUANMY_LLM_REPAIR_ATTEMPTS",
            1,
            minimum=0,
            maximum=1,
        ),
        checkpoint_db_path=Path(checkpoint_path_value),
    )
