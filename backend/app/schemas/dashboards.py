"""Typed dashboard specification and resolution contracts."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .analytics import (
    ComparisonResult,
    MetricFilter,
    MetricGroups,
    MetricName,
    MetricResult,
    MetricSeries,
    MetricUnit,
    MetricWarning,
    ResolvedRange,
    ReturnsPolicy,
)
from .dashboard_presentation import DashboardPresentation

WidgetType = Literal["kpi", "line", "bar", "table"]
TableSource = Literal["metrics", "groups", "series", "comparison"]
WidgetId = Annotated[str, Field(min_length=1, max_length=64)]

_WIDGET_ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class DashboardWidget(BaseModel):
    """One persisted-result widget inside a dashboard specification."""

    model_config = ConfigDict(extra="forbid")

    id: WidgetId
    type: WidgetType
    title: str = Field(min_length=1, max_length=120)
    result_id: UUID
    metric: MetricName
    table_source: TableSource | None = None

    @field_validator("id")
    @classmethod
    def _valid_id(cls, value: str) -> str:
        normalized = value.strip()
        if not _WIDGET_ID.fullmatch(normalized):
            raise ValueError("widget id must use lowercase letters, digits, '_' or '-'")
        return normalized

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("widget title must not be empty")
        return normalized

    @model_validator(mode="after")
    def _table_source_required(self) -> DashboardWidget:
        if self.type == "table" and self.table_source is None:
            raise ValueError("table widgets require table_source")
        if self.type != "table" and self.table_source is not None:
            raise ValueError("table_source is only valid for table widgets")
        return self


class DashboardSpec(BaseModel):
    """A bounded, versioned dashboard definition."""

    model_config = ConfigDict(extra="forbid")

    spec_version: Literal[1] = 1
    widgets: list[DashboardWidget] = Field(min_length=1, max_length=12)


class WidgetResolution(BaseModel):
    """Safe validation summary for one widget; never copies the metric value."""

    model_config = ConfigDict(extra="forbid")

    widget_id: str
    widget_type: WidgetType
    title: str
    result_id: UUID
    metric: MetricName
    unit: MetricUnit
    available: bool
    reason_code: str | None
    reason: str | None
    dataset_version_id: UUID | None
    dataset_version: int | None
    metric_version: str | None
    anchor_date: date | None
    computed_at: datetime | None
    has_groups: bool
    has_series: bool
    has_comparison: bool


class DashboardSpecValidation(BaseModel):
    """Normalized spec plus one resolution summary per widget."""

    model_config = ConfigDict(extra="forbid")

    spec: DashboardSpec
    widgets: list[WidgetResolution]


def _clean_dashboard_title(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("title must not be empty")
    return normalized


class DashboardCreate(BaseModel):
    """A new dashboard for one owned dataset."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=160)
    dataset_id: UUID
    spec: DashboardSpec

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _clean_dashboard_title(value)


class DashboardUpdate(BaseModel):
    """A partial dashboard update; at least one field is required."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=160)
    spec: DashboardSpec | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        return _clean_dashboard_title(value) if value is not None else None

    @model_validator(mode="after")
    def _at_least_one_field(self) -> DashboardUpdate:
        if self.title is None and self.spec is None:
            raise ValueError("provide title or spec")
        return self


class DashboardSummary(BaseModel):
    """Bounded dashboard metadata for project lists."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    dataset_id: UUID
    dataset_name: str
    title: str
    widget_count: int = Field(ge=1, le=12)
    created_at: datetime
    updated_at: datetime


class DashboardListResponse(BaseModel):
    """A bounded newest-first dashboard list."""

    model_config = ConfigDict(extra="forbid")

    items: list[DashboardSummary]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=50)
    offset: int = Field(ge=0)


class DashboardWidgetView(WidgetResolution):
    """Resolved widget data, read from the persisted analysis result."""

    table_source: TableSource | None
    version_kind: str | None
    row_count: int = Field(ge=0)
    date_range: ResolvedRange | None
    filters: list[MetricFilter]
    returns_policy: ReturnsPolicy
    warnings: list[MetricWarning]
    assumptions: list[str]
    metrics: list[MetricResult] | None = None
    groups: MetricGroups | None = None
    series: MetricSeries | None = None
    comparison: ComparisonResult | None = None


class DashboardDetail(BaseModel):
    """One saved dashboard with backend-resolved widget data."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    dataset_id: UUID
    dataset_name: str
    title: str
    spec: DashboardSpec
    widgets: list[DashboardWidgetView]
    presentation: DashboardPresentation | None = None
    created_at: datetime
    updated_at: datetime
