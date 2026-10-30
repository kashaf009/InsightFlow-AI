"""Typed contracts for deterministic dataset validation checks."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ValidationStatus = Literal["ready", "action_required"]
ValidationCheckStatus = Literal["passed", "action_required"]


class ValidationCheck(BaseModel):
    """One deterministic check with a safe, human-readable result."""

    model_config = ConfigDict(extra="forbid")

    key: str
    title: str
    status: ValidationCheckStatus
    summary: str
    details: list[str] = Field(default_factory=list)


class DatasetValidationResponse(BaseModel):
    """Validation state for the latest immutable dataset version."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    status: ValidationStatus
    version_id: UUID | None = None
    version: int | None = Field(default=None, ge=1)
    version_kind: str | None = None
    row_count: int | None = Field(default=None, ge=0)
    mapping_confirmed: bool = False
    checks: list[ValidationCheck]
    checked_at: datetime
