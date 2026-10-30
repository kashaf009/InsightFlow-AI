"""Typed contracts for deterministic, previewable cleaning rules."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .runs import RunResponse


class TrimWhitespaceOperation(BaseModel):
    """Trim leading and trailing whitespace from selected text columns."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["trim_whitespace"]
    columns: list[str] | None = Field(default=None, min_length=1)


class NormalizeColumnNamesOperation(BaseModel):
    """Normalize source headers to deterministic snake_case names."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["normalize_column_names"]


class ParseDatesOperation(BaseModel):
    """Parse one date column using one explicit ``strptime`` format."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["parse_dates"]
    column: str = Field(min_length=1)
    format: str = Field(min_length=1, max_length=100)
    errors: Literal["quarantine", "leave"] = "quarantine"


class ParseNumbersOperation(BaseModel):
    """Parse one numeric column with explicit separator settings."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["parse_numbers"]
    column: str = Field(min_length=1)
    decimal_separator: Literal[".", ","] = "."
    thousands_separator: Literal[".", ","] | None = None
    errors: Literal["quarantine", "leave"] = "quarantine"

    @model_validator(mode="after")
    def separators_must_differ(self) -> ParseNumbersOperation:
        if self.thousands_separator == self.decimal_separator:
            raise ValueError("decimal_separator and thousands_separator must differ")
        return self


class FlagDuplicatesOperation(BaseModel):
    """Detect repeated rows without deleting or changing any row."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["flag_duplicates"]
    columns: list[str] | None = Field(default=None, min_length=1)


class FlagOutliersOperation(BaseModel):
    """Detect IQR outliers without automatically removing them."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["flag_outliers"]
    columns: list[str] | None = Field(default=None, min_length=1)
    multiplier: float = Field(default=1.5, gt=0, le=100)


class MissingValuesOperation(BaseModel):
    """Apply an explicit missing-value policy to selected columns."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["missing_values"]
    columns: list[str] = Field(min_length=1)
    policy: Literal["leave", "quarantine", "fill_constant"]
    fill_value: str | int | float | bool | None = None

    @model_validator(mode="after")
    def validate_fill_value(self) -> MissingValuesOperation:
        if self.policy == "fill_constant" and self.fill_value is None:
            raise ValueError("fill_value is required for the fill_constant policy")
        if self.policy != "fill_constant" and self.fill_value is not None:
            raise ValueError("fill_value is only valid for the fill_constant policy")
        return self


CleaningOperation = Annotated[
    TrimWhitespaceOperation
    | NormalizeColumnNamesOperation
    | ParseDatesOperation
    | ParseNumbersOperation
    | FlagDuplicatesOperation
    | FlagOutliersOperation
    | MissingValuesOperation,
    Field(discriminator="operation"),
]


class CleaningPlan(BaseModel):
    """Ordered operations and the key columns protected by cleaning rules."""

    model_config = ConfigDict(extra="forbid")

    cleaning_version: str = Field(default="1.0", min_length=1, max_length=20)
    operations: list[CleaningOperation] = Field(min_length=1)
    key_columns: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def key_columns_must_be_unique(self) -> CleaningPlan:
        if len(self.key_columns) != len(set(self.key_columns)):
            raise ValueError("key_columns must not contain duplicates")
        return self


class CleaningChangeSample(BaseModel):
    """One bounded before/after value sample proving what an operation changed."""

    model_config = ConfigDict(extra="forbid")

    source_row_number: int | None = Field(default=None, ge=1)
    column: str
    before: Any = None
    after: Any = None


class CleaningOperationSummary(BaseModel):
    """JSON-safe evidence for one operation in a cleaning preview."""

    model_config = ConfigDict(extra="forbid")

    operation: str
    parameters: dict[str, Any]
    rows_before: int = Field(ge=0)
    rows_after: int = Field(ge=0)
    affected_rows: int = Field(ge=0)
    affected_cells: int = Field(ge=0)
    affected_row_percent: float = Field(ge=0, le=100)
    affected_cell_percent: float = Field(ge=0, le=100)
    quarantined_rows: int = Field(ge=0)
    requires_approval: bool
    anomaly_labels: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    samples: list[CleaningChangeSample] = Field(default_factory=list)


class QuarantinedRow(BaseModel):
    """One source row excluded from the transformed result with a safe reason."""

    model_config = ConfigDict(extra="forbid")

    source_row_number: int = Field(ge=1)
    operation: str
    reason: str
    values: dict[str, Any]


class CleaningPreviewSummary(BaseModel):
    """Complete JSON-safe summary for one deterministic in-memory preview."""

    model_config = ConfigDict(extra="forbid")

    cleaning_version: str
    row_count_before: int = Field(ge=0)
    row_count_after: int = Field(ge=0)
    column_names_before: list[str]
    column_names_after: list[str]
    operations: list[CleaningOperationSummary]
    quarantined_row_count: int = Field(ge=0)
    quarantined_rows: list[QuarantinedRow]


class CleaningPreviewRequest(BaseModel):
    """Request to calculate and persist one deterministic cleaning preview."""

    model_config = ConfigDict(extra="forbid")

    plan: CleaningPlan
    source_version_id: UUID | None = None


class CleaningPreviewResponse(BaseModel):
    """Persisted preview details safe for the owning user to inspect."""

    id: UUID
    dataset_id: UUID
    source_version_id: UUID
    source_version: int = Field(ge=1)
    run_id: UUID
    status: Literal["succeeded"]
    requires_approval: bool
    summary: CleaningPreviewSummary
    created_at: datetime


class CleaningApplyRequest(BaseModel):
    """Explicit approval for applying a preview."""

    model_config = ConfigDict(extra="forbid")

    approved: bool = False


class CleaningApplyResponse(BaseModel):
    """Tracked apply run returned after approval checks."""

    preview_id: UUID
    approved: bool
    run: RunResponse
