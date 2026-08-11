"""Explicit representation of evidence gaps."""

from __future__ import annotations

from pydantic import Field, model_validator

from aduan_my.domain.enums import DisputeType, EvidenceKind
from aduan_my.domain.identifiers import stable_id
from aduan_my.domain.model import DomainModel


class MissingEvidenceItem(DomainModel):
    """A visible evidence requirement that the system must not invent."""

    missing_evidence_id: str = ""
    dispute_type: DisputeType
    kind: EvidenceKind
    description: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    blocking: bool = True

    @model_validator(mode="after")
    def assign_missing_evidence_id(self) -> MissingEvidenceItem:
        expected_id = stable_id(
            "missing",
            self.dispute_type,
            self.kind,
            self.description,
            self.reason,
            self.blocking,
        )
        if self.missing_evidence_id and self.missing_evidence_id != expected_id:
            raise ValueError("missing_evidence_id does not match the missing evidence content")
        object.__setattr__(self, "missing_evidence_id", expected_id)
        return self
