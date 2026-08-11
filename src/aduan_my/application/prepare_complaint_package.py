"""Deterministic preparation of a complaint package for manual use only."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import Field

from aduan_my.application.grounded_rag_models import GroundedAnswer
from aduan_my.application.language_model_schemas import LanguageModelSchema


class ComplaintPackage(LanguageModelSchema):
    """A verified local artifact that has not been submitted or communicated."""

    package_id: str = Field(pattern=r"^complaint_package_v1_[0-9a-f]{64}$")
    case_id: str = Field(min_length=1, max_length=100)
    rendered_text: str = Field(min_length=1)
    verified_answer: GroundedAnswer
    use: Literal["manual_only"] = "manual_only"
    submission_status: Literal["not_submitted"] = "not_submitted"


def prepare_complaint_package(
    *,
    case_id: str,
    rendered_text: str,
    verified_answer: GroundedAnswer,
) -> ComplaintPackage:
    """Build the same package identity for the same verified case output."""

    identity = json.dumps(
        {
            "case_id": case_id,
            "rendered_text": rendered_text,
            "verified_answer": verified_answer.model_dump(mode="json"),
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return ComplaintPackage(
        package_id=f"complaint_package_v1_{digest}",
        case_id=case_id,
        rendered_text=rendered_text,
        verified_answer=verified_answer,
    )
