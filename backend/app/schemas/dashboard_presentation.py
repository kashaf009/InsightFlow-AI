"""Presentation contracts shared by the dashboard, report and exports.

The dashboard is rendered from this payload rather than from raw widget data.
Every value here is derived from a persisted ``MetricsQueryResponse`` (or a
persisted dataset profile); the payload is deterministic for identical inputs so
dashboard reloads and reports cannot disagree.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .analytics import MetricFilter, MetricName, MetricUnit, ReturnsPolicy

ChartType = Literal["line", "bar", "donut", "comparison", "waterfall", "box"]
ChartSection = Literal["trend", "category", "distribution", "comparative", "advanced"]
ValueFormat = Literal["currency", "number", "percent"]
DeltaDirection = Literal["improved", "declined", "flat", "unknown"]
InsightSeverity = Literal["positive", "negative", "caution", "neutral", "risk"]
RecommendationPriority = Literal["high", "medium", "low"]
PresentationMode = Literal["stored", "live"]


class PresentationScope(BaseModel):
    """The exact analytical scope printed above the dashboard."""

    model_config = ConfigDict(extra="forbid")

    dataset_name: str
    row_count: int = Field(ge=0)
    filters: list[MetricFilter] = Field(default_factory=list)
    returns_policy: ReturnsPolicy
    date_ranges: list[str] = Field(default_factory=list)
    anchor_date: date | None = None
    dataset_versions: list[int] = Field(default_factory=list)
    metric_versions: list[str] = Field(default_factory=list)
    computed_at: datetime | None = None
    currency: str | None = None
    mode: PresentationMode = "stored"
    note: str


class ComparisonSummary(BaseModel):
    """Two persisted periods behind one KPI delta."""

    model_config = ConfigDict(extra="forbid")

    label_a: str
    label_b: str
    period_a: float | None
    period_b: float | None
    delta: float | None
    change_percent: float | None
    direction: DeltaDirection


class KpiCard(BaseModel):
    """One executive KPI card; never contains an invented value."""

    model_config = ConfigDict(extra="forbid")

    id: str
    metric: MetricName
    label: str
    unit: MetricUnit
    unit_label: str
    available: bool
    value: float | None
    value_text: str
    direction: DeltaDirection
    comparison: ComparisonSummary | None = None
    explanation: str
    reason_code: str | None = None
    reason: str | None = None
    accent: str
    result_id: UUID
    widget_ids: list[str] = Field(default_factory=list)


class Insight(BaseModel):
    """One evidence-gated observation, derived without an LLM."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    severity: InsightSeverity
    headline: str
    evidence: str
    explanation: str
    implication: str
    action: str | None = None
    accent: str
    widget_ids: list[str] = Field(default_factory=list)
    result_ids: list[UUID] = Field(default_factory=list)
    impact: float = 0.0


class ChartSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    color: str
    values: list[float | None]
    dash: Literal["solid", "dashed", "dotted"] = "solid"


class ChartLegendItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    color: str


class ChartLegend(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visible: bool
    position: Literal["bottom", "right"] = "bottom"
    items: list[ChartLegendItem] = Field(default_factory=list)


class ChartAxis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    ticks: list[str] = Field(default_factory=list)


class ChartTable(BaseModel):
    """The accessible table alternative every chart carries."""

    model_config = ConfigDict(extra="forbid")

    columns: list[str]
    rows: list[list[str]]


class BoxSummary(BaseModel):
    """Five-number summary for the full-dataset distribution chart."""

    model_config = ConfigDict(extra="forbid")

    minimum: float
    p25: float
    median: float
    p75: float
    maximum: float


class ChartAnnotation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    detail: str | None = None
    kind: Literal["peak", "low", "delta", "scope"] = "delta"


class ChartSpec(BaseModel):
    """One chart, fully described server-side for every renderer."""

    model_config = ConfigDict(extra="forbid")

    id: str
    section: ChartSection
    type: ChartType
    accent: str
    title: str = Field(min_length=1, max_length=80)
    subtitle: str = Field(default="", max_length=120)
    unit: MetricUnit
    value_format: ValueFormat
    orientation: Literal["horizontal", "vertical"] = "vertical"
    categories: list[str] = Field(default_factory=list)
    series: list[ChartSeries] = Field(default_factory=list)
    legend: ChartLegend
    x_axis: ChartAxis
    y_axis: ChartAxis
    annotation: ChartAnnotation | None = None
    distribution: BoxSummary | None = None
    table: ChartTable
    widget_ids: list[str] = Field(default_factory=list)
    result_ids: list[UUID] = Field(default_factory=list)


class PresentationSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: ChartSection
    title: str
    subtitle: str
    accent: str
    charts: list[ChartSpec] = Field(default_factory=list)


class Recommendation(BaseModel):
    """An advisory next step; never a monetary promise."""

    model_config = ConfigDict(extra="forbid")

    id: str
    priority: RecommendationPriority
    title: str
    detail: str
    rationale: str
    next_step: str
    accent: str
    widget_ids: list[str] = Field(default_factory=list)


class QualitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_count: int = Field(ge=0)
    column_count: int | None = Field(default=None, ge=0)
    missing_value_percent: float | None = Field(default=None, ge=0, le=100)
    duplicate_row_count: int | None = Field(default=None, ge=0)
    anomaly_count: int = Field(default=0, ge=0)
    unavailable_metrics: int = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)
    note: str


class MethodSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assumptions: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    result_ids: list[UUID] = Field(default_factory=list)
    excluded_charts: list[str] = Field(default_factory=list)


class ExecutiveSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str
    narrative: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)
    scope_line: str


class DashboardPresentation(BaseModel):
    """Everything the dashboard UI needs, in display order."""

    model_config = ConfigDict(extra="forbid")

    presentation_version: Literal["1.0"] = "1.0"
    mode: PresentationMode = "stored"
    generated_at: datetime
    title: str
    dataset_name: str
    scope: PresentationScope
    executive: ExecutiveSummary
    kpis: list[KpiCard] = Field(default_factory=list)
    insights: list[Insight] = Field(default_factory=list)
    sections: list[PresentationSection] = Field(default_factory=list)
    recommendations: list[Recommendation] = Field(default_factory=list)
    quality: QualitySummary
    method: MethodSummary
