"""Typed contracts for deterministic metric queries."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

MetricName = Literal["revenue", "units_sold", "order_count", "average_order_value"]
DimensionName = Literal["category", "product", "region"]
Granularity = Literal["day", "week", "month"]
RelativeUnit = Literal["day", "week", "month", "quarter", "year"]
ReturnsPolicy = Literal["net", "exclude"]
MetricUnit = Literal["currency", "units", "orders", "currency_per_order"]
ReasonCode = Literal["MISSING_FIELDS", "MIXED_CURRENCY", "ZERO_ORDERS", "INVALID_VALUES"]

SUPPORTED_METRICS: tuple[MetricName, ...] = (
    "revenue",
    "units_sold",
    "order_count",
    "average_order_value",
)


class AbsoluteDateRange(BaseModel):
    """An inclusive calendar range chosen by the caller."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["absolute"] = "absolute"
    start: date
    end: date

    @model_validator(mode="after")
    def _ordered(self) -> AbsoluteDateRange:
        if self.start > self.end:
            raise ValueError("start must be on or before end")
        return self


class RelativeDateRange(BaseModel):
    """A range anchored to the dataset maximum date."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["relative"] = "relative"
    unit: RelativeUnit
    count: int = Field(ge=1, le=120)
    offset: int = Field(default=0, ge=0, le=120)


DateRange = Annotated[AbsoluteDateRange | RelativeDateRange, Field(discriminator="kind")]


class MetricFilter(BaseModel):
    """Exact-match filter on one mapped dimension."""

    model_config = ConfigDict(extra="forbid")

    field: DimensionName
    values: list[str] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def _clean_values(self) -> MetricFilter:
        cleaned = [value.strip() for value in self.values]
        if any(not value for value in cleaned):
            raise ValueError("filter values must not be empty")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("filter values must be unique")
        self.values = cleaned
        return self


class ComparisonRequest(BaseModel):
    """Two explicit or anchored periods to compare."""

    model_config = ConfigDict(extra="forbid")

    period_a: DateRange
    period_b: DateRange
    allow_overlap: bool = False


class MetricQueryRequest(BaseModel):
    """A bounded, non-LLM metric query."""

    model_config = ConfigDict(extra="forbid")

    metrics: list[MetricName] = Field(
        default_factory=lambda: list(SUPPORTED_METRICS),
        min_length=1,
        max_length=4,
    )
    version_id: UUID | None = None
    date_range: DateRange | None = None
    filters: list[MetricFilter] = Field(default_factory=list, max_length=5)
    group_by: DimensionName | None = None
    granularity: Granularity | None = None
    compare: ComparisonRequest | None = None
    contribution_metric: MetricName | None = None
    returns_policy: ReturnsPolicy = "net"

    @model_validator(mode="after")
    def _bounded_and_consistent(self) -> MetricQueryRequest:
        if len(set(self.metrics)) != len(self.metrics):
            raise ValueError("metrics must be unique")
        filter_fields = [metric_filter.field for metric_filter in self.filters]
        if len(set(filter_fields)) != len(filter_fields):
            raise ValueError("each dimension may be filtered once")
        if self.contribution_metric is not None:
            if self.compare is None:
                raise ValueError("contribution_metric requires a comparison")
            if self.group_by is None:
                raise ValueError("contribution_metric requires group_by")
            if self.contribution_metric not in self.metrics:
                raise ValueError("contribution_metric must be one of the requested metrics")
        return self


class MetricResult(BaseModel):
    """One computed KPI, available or explicitly unavailable."""

    model_config = ConfigDict(extra="forbid")

    metric: MetricName
    value: float | None
    unit: MetricUnit
    available: bool
    reason_code: ReasonCode | None = None
    reason: str | None = None


class MetricWarning(BaseModel):
    """A bounded, user-safe observation about the queried rows."""

    model_config = ConfigDict(extra="forbid")

    code: str
    count: int = Field(ge=1)
    message: str


class ResolvedRange(BaseModel):
    """The concrete inclusive range used for a query."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["absolute", "relative", "full"]
    start: date | None
    end: date | None
    unit: str | None = None
    count: int | None = None
    offset: int | None = None


class GroupItem(BaseModel):
    """One dimension value and its metric value."""

    model_config = ConfigDict(extra="forbid")

    value: str
    metric_value: float | None


class MetricGroups(BaseModel):
    """Bounded grouping for one metric."""

    model_config = ConfigDict(extra="forbid")

    metric: MetricName
    dimension: DimensionName
    items: list[GroupItem]
    other_group_count: int = Field(default=0, ge=0)


class TimeBucket(BaseModel):
    """One inclusive time-series bucket."""

    model_config = ConfigDict(extra="forbid")

    start: date
    end: date
    value: float | None


class MetricSeries(BaseModel):
    """Bounded time series for one metric."""

    model_config = ConfigDict(extra="forbid")

    metric: MetricName
    granularity: Granularity
    buckets: list[TimeBucket]


class ComparisonMetric(BaseModel):
    """Totals for one metric across two periods."""

    model_config = ConfigDict(extra="forbid")

    metric: MetricName
    unit: MetricUnit
    period_a: float | None
    period_b: float | None
    delta: float | None
    change_percent: float | None
    change_reason: str | None = None


class ComparisonGroupItem(BaseModel):
    """One group's contribution to the total delta."""

    model_config = ConfigDict(extra="forbid")

    value: str
    period_a: float
    period_b: float
    delta: float
    change_percent: float | None
    change_reason: str | None = None
    contribution_percent: float | None
    status: Literal["existing", "new", "vanished"]


class ContributionBlock(BaseModel):
    """Bounded contribution analysis for one metric and dimension."""

    model_config = ConfigDict(extra="forbid")

    metric: MetricName
    dimension: DimensionName
    period_a_total: float
    period_b_total: float
    total_delta: float
    suppressed: bool
    threshold: float
    items: list[ComparisonGroupItem]
    other_group_count: int = Field(default=0, ge=0)


class ComparisonResult(BaseModel):
    """Period comparison with optional contribution analysis."""

    model_config = ConfigDict(extra="forbid")

    period_a: ResolvedRange
    period_b: ResolvedRange
    metrics: list[ComparisonMetric]
    contribution: ContributionBlock | None = None


class MetricsQueryResponse(BaseModel):
    """Typed deterministic result returned by the metrics endpoint."""

    model_config = ConfigDict(extra="forbid")

    result_id: UUID | None = None
    dataset_id: UUID
    dataset_version_id: UUID
    dataset_version: int = Field(ge=1)
    version_kind: str
    row_count: int = Field(ge=0)
    metric_version: str
    computed_at: datetime | None = None
    anchor_date: date | None
    date_range: ResolvedRange | None
    filters: list[MetricFilter]
    returns_policy: ReturnsPolicy
    metrics: list[MetricResult]
    groups: list[MetricGroups] | None = None
    series: list[MetricSeries] | None = None
    comparison: ComparisonResult | None = None
    assumptions: list[str]
    warnings: list[MetricWarning]
    missing_fields: list[str]
