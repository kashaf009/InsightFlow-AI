"""Owner-scoped version history and cleaning audit readback contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DatasetVersionItem(BaseModel):
    """One immutable dataset version without private storage paths."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int = Field(ge=1)
    kind: str
    parent_version_id: UUID | None = None
    row_count: int | None = Field(default=None, ge=0)
    cleaning_run_id: UUID | None = None
    created_at: datetime
    is_latest: bool = False
    parquet_ready: bool = False


class DatasetVersionListResponse(BaseModel):
    """Ordered version history for one dataset the caller owns."""

    dataset_id: UUID
    versions: list[DatasetVersionItem]


class CleaningAuditOperation(BaseModel):
    """One applied transformation recorded for a cleaned version."""

    id: UUID
    operation_type: str
    parameters: dict[str, Any]
    affected_rows: int = Field(ge=0)
    affected_cells: int = Field(ge=0)
    created_at: datetime


class DatasetVersionAuditResponse(BaseModel):
    """Complete provenance for one version: approval, source, and operations."""

    dataset_id: UUID
    version: DatasetVersionItem
    applied: bool
    source_version_id: UUID | None = None
    preview_id: UUID | None = None
    approved: bool = False
    approved_by: UUID | None = None
    run_id: UUID | None = None
    run_status: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    operations: list[CleaningAuditOperation]
