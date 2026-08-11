"""Shared behavior for immutable domain records."""

from pydantic import BaseModel, ConfigDict


class DomainModel(BaseModel):
    """Strict record semantics shared by all domain models."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        use_enum_values=False,
    )
