"""Typed dashboard specification and resolution contracts."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .analytics import MetricName, MetricUnit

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
    dataset_version_id: UUID
    dataset_version: int
    metric_version: str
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
