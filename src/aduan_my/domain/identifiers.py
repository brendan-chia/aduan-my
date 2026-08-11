"""Deterministic content normalization and stable identifier generation."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from enum import Enum

type StableComponent = str | int | bool | date | datetime | Decimal | Enum | None


def normalize_content(value: str) -> str:
    """Canonicalize text without mutating the separately retained original."""

    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def _canonical_value(value: StableComponent) -> str | int | bool | None:
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, str):
        return normalize_content(value)
    return value


def stable_id(namespace: str, *components: StableComponent) -> str:
    """Return a versioned SHA-256 ID from unambiguous canonical JSON."""

    payload = json.dumps(
        [_canonical_value(component) for component in components],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    return f"{namespace}_v1_{digest}"
