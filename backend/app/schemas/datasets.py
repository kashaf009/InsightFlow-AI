"""Dataset API contracts for raw upload persistence."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .runs import RunResponse


class DatasetVersionResponse(BaseModel):
    """A version reference safe to return to the dataset owner."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int = Field(ge=1)
    kind: str
    row_count: int | None = Field(default=None, ge=0)
    created_at: datetime
    parquet_ready: bool = False


class DatasetResponse(BaseModel):
    """Dataset metadata without private storage paths."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    project_id: UUID
    name: str
    source_filename: str
    row_count: int | None = Field(default=None, ge=0)
    column_count: int | None = Field(default=None, ge=0)
    dataset_schema: dict[str, Any] | None = Field(default=None, alias="schema_json")
    created_at: datetime
    raw_version: DatasetVersionResponse
    ingestion_run: RunResponse | None = None


class DatasetSummary(BaseModel):
    """Bounded dataset metadata for the project workspace."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    name: str
    source_filename: str
    row_count: int | None = Field(default=None, ge=0)
    column_count: int | None = Field(default=None, ge=0)
    created_at: datetime
    raw_version: DatasetVersionResponse


class DatasetListResponse(BaseModel):
    """A bounded newest-first dataset list."""

    model_config = ConfigDict(extra="forbid")

    items: list[DatasetSummary]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=50)
    offset: int = Field(ge=0)
