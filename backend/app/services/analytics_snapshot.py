"""One deterministic snapshot behind every dashboard deliverable.

A dashboard can contain many widgets that read the same persisted result. This
module folds those views into a single, de-duplicated snapshot so the KPI strip,
insights, chart specifications and (later) the report all read the same numbers.
Values are copied, never recomputed; only display strings and shares are derived.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

from ..schemas.analytics import (
    ComparisonMetric,
    ComparisonResult,
    MetricFilter,
    MetricGroups,
    MetricName,
    MetricResult,
    MetricSeries,
    ReturnsPolicy,
)
from ..schemas.dashboards import DashboardWidgetView
from ..schemas.profiles import DatasetProfile, ProfileColumn
from .formatting import format_range, resolve_currency


@dataclass(frozen=True)
class AnalyticsSnapshot:
    """Persisted values plus derived display context for one dashboard."""

    dataset_name: str
    row_count: int
    filters: list[MetricFilter]
    returns_policy: ReturnsPolicy
    date_ranges: list[str]
    anchor_date: date | None
    dataset_versions: list[int]
    metric_versions: list[str]
    computed_at: datetime | None
    currency: str | None
    metrics: dict[MetricName, MetricResult]
    comparisons: dict[MetricName, ComparisonMetric]
    comparison: ComparisonResult | None
    groups: list[MetricGroups]
    series: list[MetricSeries]
    warnings: list[str]
    assumptions: list[str]
    result_ids: list[UUID]
    widgets: list[DashboardWidgetView] = field(default_factory=list)
    profile: DatasetProfile | None = None
    profile_column: ProfileColumn | None = None
    profile_result_id: UUID | None = None

    def group_for(
        self,
        metric: MetricName,
        dimension: str | None = None,
    ) -> MetricGroups | None:
        if dimension is None:
            return next((group for group in self.groups if group.metric == metric), None)
        return next(
            (
                group
                for group in self.groups
                if group.metric == metric and group.dimension == dimension
            ),
            None,
        )

    def series_for(self, metric: MetricName) -> MetricSeries | None:
        return next((series for series in self.series if series.metric == metric), None)

    def widget_ids(self, *, metrics: set[MetricName] | None = None) -> list[str]:
        if metrics is None:
            return [widget.widget_id for widget in self.widgets]
        return [
            widget.widget_id for widget in self.widgets if widget.metric in metrics
        ]

    def result_ids_for(self, metrics: set[MetricName] | None = None) -> list[UUID]:
        ordered: list[UUID] = []
        for widget in self.widgets:
            if metrics is not None and widget.metric not in metrics:
                continue
            if widget.result_id not in ordered:
                ordered.append(widget.result_id)
        return ordered


def _dedupe(values: list[str]) -> list[str]:
    ordered: list[str] = []
    for value in values:
        if value not in ordered:
            ordered.append(value)
    return ordered


def _dedupe_uuids(values: list[UUID]) -> list[UUID]:
    ordered: list[UUID] = []
    for value in values:
        if value not in ordered:
            ordered.append(value)
    return ordered


def build_analytics_snapshot(
    widgets: list[DashboardWidgetView],
    *,
    dataset_name: str,
    profile: DatasetProfile | None = None,
    profile_column: ProfileColumn | None = None,
    profile_result_id: UUID | None = None,
) -> AnalyticsSnapshot:
    """Fold resolved widget views into one snapshot.

    The function is pure: identical widget views always produce an identical
    snapshot, with no clock reads and no additional queries.
    """

    metrics: dict[MetricName, MetricResult] = {}
    comparisons: dict[MetricName, ComparisonMetric] = {}
    comparison: ComparisonResult | None = None
    groups: list[MetricGroups] = []
    series: list[MetricSeries] = []
    group_keys: set[tuple[str, str]] = set()
    series_keys: set[tuple[str, str]] = set()

    for widget in widgets:
        for metric in widget.metrics or []:
            if metric.metric in metrics and widget.widget_type != "kpi":
                continue
            metrics[metric.metric] = metric
        if widget.comparison is not None:
            if comparison is None:
                comparison = widget.comparison
            for item in widget.comparison.metrics:
                comparisons.setdefault(item.metric, item)
        for block in [widget.groups] if widget.groups is not None else []:
            key = (block.metric, block.dimension)
            if key not in group_keys:
                group_keys.add(key)
                groups.append(block)
        for block in [widget.series] if widget.series is not None else []:
            key = (block.metric, block.granularity)
            if key not in series_keys:
                series_keys.add(key)
                series.append(block)

    computed = [widget.computed_at for widget in widgets if widget.computed_at is not None]
    versions: list[int] = []
    metric_versions: list[str] = []
    for widget in widgets:
        if widget.dataset_version is not None and widget.dataset_version not in versions:
            versions.append(widget.dataset_version)
        if widget.metric_version is not None and widget.metric_version not in metric_versions:
            metric_versions.append(widget.metric_version)

    filters: list[MetricFilter] = []
    for widget in widgets:
        for metric_filter in widget.filters:
            if all(existing.field != metric_filter.field for existing in filters):
                filters.append(metric_filter)

    date_ranges = _dedupe([format_range(widget.date_range) for widget in widgets])
    warnings = _dedupe(
        [f"{warning.code}: {warning.message}" for widget in widgets for warning in widget.warnings]
    )
    assumptions = _dedupe(
        [assumption for widget in widgets for assumption in widget.assumptions]
    )
    row_counts = [widget.row_count for widget in widgets]

    return AnalyticsSnapshot(
        dataset_name=dataset_name,
        row_count=max(row_counts, default=0),
        filters=filters,
        returns_policy=widgets[0].returns_policy if widgets else "net",
        date_ranges=date_ranges,
        anchor_date=next(
            (widget.anchor_date for widget in widgets if widget.anchor_date is not None),
            None,
        ),
        dataset_versions=versions,
        metric_versions=metric_versions,
        computed_at=max(computed) if computed else None,
        currency=resolve_currency(assumptions),
        metrics=metrics,
        comparisons=comparisons,
        comparison=comparison,
        groups=groups,
        series=series,
        warnings=warnings,
        assumptions=assumptions,
        result_ids=_dedupe_uuids([widget.result_id for widget in widgets]),
        widgets=widgets,
        profile=profile,
        profile_column=profile_column,
        profile_result_id=profile_result_id,
    )
