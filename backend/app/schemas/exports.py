"""Typed contracts for private, short-lived export downloads."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ExportKind = Literal["csv", "report"]


class ExportCreate(BaseModel):
    """One explicit CSV or HTML report export request."""

    model_config = ConfigDict(extra="forbid")

    kind: ExportKind
    dataset_id: UUID | None = None
    dataset_version_id: UUID | None = None
    dashboard_id: UUID | None = None


class ExportDetail(BaseModel):
    """A safe export descriptor with a fresh capability or provider URL."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    kind: ExportKind
    filename: str = Field(min_length=1, max_length=200)
    content_type: str = Field(min_length=1, max_length=120)
    created_at: datetime
    expires_at: datetime
    expires_in_seconds: int = Field(ge=30, le=3600)
    download_url: str = Field(min_length=1, max_length=4_096)


__all__ = ["ExportCreate", "ExportDetail", "ExportKind"]
