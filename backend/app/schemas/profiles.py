"""Typed contracts for deterministic dataset profiling results."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

InferredType = Literal["empty", "boolean", "integer", "number", "date", "string"]
AnomalyKind = Literal[
    "date_conversion_failure",
    "number_conversion_failure",
    "negative_values",
    "outlier_values",
    "empty_column",
]


class NumericSummary(BaseModel):
    """Deterministic descriptive statistics for an inferred numeric column."""

    model_config = ConfigDict(extra="forbid")

    minimum: float
    maximum: float
    mean: float
    median: float
    percentile_25: float = Field(alias="p25")
    percentile_75: float = Field(alias="p75")


class CategoricalValue(BaseModel):
    """One bounded frequency entry for a categorical column."""

    model_config = ConfigDict(extra="forbid")

    value: str
    count: int = Field(ge=1)


class CategoricalSummary(BaseModel):
    """Bounded frequency information without returning complete raw columns."""

    model_config = ConfigDict(extra="forbid")

    distinct_count: int = Field(ge=0)
    top_values: list[CategoricalValue] = Field(default_factory=list, max_length=5)


class ProfileAnomaly(BaseModel):
    """A deterministic observation that should be reviewed, not an error claim."""

    model_config = ConfigDict(extra="forbid")

    column: str | None = None
    kind: AnomalyKind
    count: int = Field(ge=1)
    message: str


class ProfileColumn(BaseModel):
    """Profile information for one source column, in source order."""

    model_config = ConfigDict(extra="forbid")

    name: str
    position: int = Field(ge=1)
    inferred_type: InferredType
    non_null_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    missing_percent: float = Field(ge=0, le=100)
    distinct_count: int = Field(ge=0)
    numeric_summary: NumericSummary | None = None
    categorical_summary: CategoricalSummary | None = None
    anomalies: list[ProfileAnomaly] = Field(default_factory=list, max_length=10)


class DatasetProfile(BaseModel):
    """Complete deterministic profile payload stored for a dataset version."""

    model_config = ConfigDict(extra="forbid")

    profile_version: str = "1.0"
    row_count: int = Field(ge=0)
    column_count: int = Field(ge=0)
    missing_value_count: int = Field(ge=0)
    missing_value_percent: float = Field(ge=0, le=100)
    duplicate_row_count: int = Field(ge=0)
    columns: list[ProfileColumn]
    anomalies: list[ProfileAnomaly] = Field(default_factory=list, max_length=50)
