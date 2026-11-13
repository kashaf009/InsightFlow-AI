"""Intelligent, data-shape-aware chart selection.

Each function receives persisted widget views and returns a fully described
``ChartSpec``. When a shape has no honest chart (mixed units, negative donut,
no buckets) the function returns ``None`` and the caller falls back to a table.
"""

from __future__ import annotations

from uuid import UUID

from ..schemas.analytics import (
    ComparisonResult,
    MetricGroups,
    MetricName,
    MetricSeries,
    MetricUnit,
)
from ..schemas.dashboard_presentation import (
    BoxSummary,
    ChartAnnotation,
    ChartAxis,
    ChartLegend,
    ChartLegendItem,
    ChartSeries,
    ChartSpec,
    ChartTable,
)
from ..schemas.dashboards import DashboardWidgetView
from ..schemas.profiles import ProfileColumn
from .analytics_snapshot import AnalyticsSnapshot
from .formatting import format_compact, format_range, format_value, format_with_unit
from .insights import METRIC_LABELS
from .palette import tint

_DIMENSION_LABELS = {"category": "Category", "product": "Product", "region": "Region"}
_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _short(text: str, limit: int = 64) -> str:
    normalized = " ".join(text.split())
    return normalized if len(normalized) <= limit else normalized[: limit - 1].rstrip() + "…"


def _sample(labels: list[str], limit: int) -> list[str]:
    if len(labels) <= limit:
        return labels
    step = (len(labels) - 1) / (limit - 1)
    return [labels[round(index * step)] for index in range(limit)]


def _y_ticks(values: list[float], unit: MetricUnit, currency: str | None) -> list[str]:
    finite = [value for value in values if value is not None]
    if not finite:
        return []
    maximum = max(finite)
    minimum = min(min(finite), 0.0)
    if maximum == minimum:
        return [format_compact(maximum, unit, currency=currency)]
    ticks = [minimum + (maximum - minimum) * index / 4 for index in range(5)]
    return [format_compact(value, unit, currency=currency) for value in ticks]


def _bucket_label(start, granularity: str) -> str:
    if granularity == "month":
        return f"{_MONTHS[start.month - 1]} {start.year}"
    return f"{start.day} {_MONTHS[start.month - 1]}"


def _unit_axis_label(unit: MetricUnit) -> str:
    return {
        "currency": "Revenue",
        "currency_per_order": "Per order",
        "units": "Units",
        "orders": "Orders",
    }[unit]


def _table_rows(
    categories: list[str], values: list[float | None], unit, currency
) -> list[list[str]]:
    return [
        [category, format_value(value, unit, currency=currency)]
        for category, value in zip(categories, values, strict=True)
    ]


def build_line_chart(
    widget: DashboardWidgetView,
    series: MetricSeries,
    *,
    accent: str,
    currency: str | None,
    section: str = "trend",
) -> ChartSpec | None:
    buckets = [bucket for bucket in series.buckets if bucket.value is not None]
    if len(buckets) < 2:
        return None
    labels = [_bucket_label(bucket.start, series.granularity) for bucket in buckets]
    values = [bucket.value for bucket in buckets]
    label = METRIC_LABELS[series.metric]
    peak_index = max(range(len(values)), key=lambda index: values[index] or 0.0)
    subtitle = (
        f"{series.granularity.capitalize()}ly {label.lower()} · "
        f"{format_range(widget.date_range)}"
    )
    return ChartSpec(
        id=f"chart-{widget.widget_id}",
        section=section,  # type: ignore[arg-type]
        type="line",
        accent=accent,
        title=_short(widget.title or f"{label} trend"),
        subtitle=_short(subtitle, 110),
        unit=widget.unit,
        value_format="currency"
        if widget.unit in {"currency", "currency_per_order"}
        else "number",
        categories=labels,
        series=[
            ChartSeries(
                key=series.metric,
                label=label,
                color=accent,
                values=values,
            )
        ],
        legend=ChartLegend(visible=False),
        x_axis=ChartAxis(label=series.granularity.capitalize(), ticks=_sample(labels, 8)),
        y_axis=ChartAxis(
            label=_unit_axis_label(widget.unit),
            ticks=_y_ticks(values, widget.unit, currency),
        ),
        annotation=ChartAnnotation(
            label=f"Peak {labels[peak_index]}",
            detail=format_with_unit(values[peak_index], widget.unit, currency=currency),
            kind="peak",
        ),
        table=ChartTable(
            columns=[series.granularity.capitalize(), label],
            rows=_table_rows(labels, values, widget.unit, currency),
        ),
        widget_ids=[widget.widget_id],
        result_ids=[widget.result_id],
    )


def _group_items(groups: MetricGroups) -> list[tuple[str, float]]:
    return [
        ("Other groups" if item.value == "__other__" else item.value, item.metric_value)
        for item in groups.items
        if item.metric_value is not None
    ]


def build_group_chart(
    widget: DashboardWidgetView,
    groups: MetricGroups,
    *,
    accent: str,
    currency: str | None,
    section: str = "category",
    prefer_donut: bool = False,
) -> ChartSpec | None:
    items = _group_items(groups)
    if not items:
        return None
    items = items[:10]
    categories = [label for label, _value in items]
    values = [value for _label, value in items]
    metric = METRIC_LABELS[groups.metric]
    dimension = _DIMENSION_LABELS.get(groups.dimension, groups.dimension)
    use_donut = (
        prefer_donut
        and len(items) <= 6
        and all(value >= 0 for value in values)
        and sum(values) > 0
        and not groups.other_group_count
    )
    if use_donut:
        colors = [
            accent,
            tint(accent, 0.18),
            tint(accent, 0.34),
            tint(accent, 0.48),
            tint(accent, 0.6),
        ]
        series = [
            ChartSeries(
                key=f"{groups.metric}-{label}",
                label=label,
                color=colors[index % len(colors)],
                values=[value],
            )
            for index, (label, value) in enumerate(items)
        ]
        total = sum(values)
        table = ChartTable(
            columns=[dimension, metric, "Share"],
            rows=[
                [
                    label,
                    format_value(value, widget.unit, currency=currency),
                    f"{value / total * 100:,.1f}%",
                ]
                for label, value in items
            ],
        )
        return ChartSpec(
            id=f"chart-{widget.widget_id}",
            section=section,  # type: ignore[arg-type]
            type="donut",
            accent=accent,
            title=_short(widget.title or f"{metric} by {dimension.lower()}"),
            subtitle=_short(f"{dimension} share · {len(items)} values"),
            unit=widget.unit,
            value_format="currency"
            if widget.unit in {"currency", "currency_per_order"}
            else "number",
            categories=categories,
            series=series,
            legend=ChartLegend(
                visible=True,
                position="bottom",
                items=[
                    ChartLegendItem(key=item.key, label=item.label, color=item.color)
                    for item in series
                ],
            ),
            x_axis=ChartAxis(label=""),
            y_axis=ChartAxis(label=metric),
            table=table,
            widget_ids=[widget.widget_id],
            result_ids=[widget.result_id],
        )

    return ChartSpec(
        id=f"chart-{widget.widget_id}",
        section=section,  # type: ignore[arg-type]
        type="bar",
        accent=accent,
        title=_short(widget.title or f"{metric} by {dimension.lower()}"),
        subtitle=_short(f"{dimension} ranking · {len(items)} values"),
        unit=widget.unit,
        value_format="currency"
        if widget.unit in {"currency", "currency_per_order"}
        else "number",
        orientation="horizontal",
        categories=categories,
        series=[ChartSeries(key=groups.metric, label=metric, color=accent, values=values)],
        legend=ChartLegend(visible=False),
        x_axis=ChartAxis(label=metric, ticks=_y_ticks(values, widget.unit, currency)),
        y_axis=ChartAxis(label=dimension, ticks=categories),
        table=ChartTable(
            columns=[dimension, metric],
            rows=_table_rows(categories, values, widget.unit, currency),
        ),
        widget_ids=[widget.widget_id],
        result_ids=[widget.result_id],
    )


def build_comparison_chart(
    widget: DashboardWidgetView,
    comparison: ComparisonResult,
    *,
    accent: str,
    currency: str | None,
    section: str = "comparative",
) -> ChartSpec | None:
    metric_name: MetricName = next(
        (item.metric for item in comparison.metrics if item.metric == "revenue"),
        comparison.metrics[0].metric if comparison.metrics else "revenue",
    )
    item = next((entry for entry in comparison.metrics if entry.metric == metric_name), None)
    if item is None:
        return None
    if item.period_a is None or item.period_b is None:
        return None
    label = METRIC_LABELS[metric_name]
    label_a = format_range(comparison.period_a)
    label_b = format_range(comparison.period_b)
    return ChartSpec(
        id=f"chart-{widget.widget_id}",
        section=section,  # type: ignore[arg-type]
        type="comparison",
        accent=accent,
        title=_short(widget.title or f"{label} period comparison"),
        subtitle=_short(f"{label_a} versus {label_b}", 110),
        unit=item.unit,
        value_format=(
            "currency" if item.unit in {"currency", "currency_per_order"} else "number"
        ),
        categories=[label_a, label_b],
        series=[
            ChartSeries(
                key="period_a",
                label=label_a,
                color=tint(accent, 0.45),
                values=[item.period_a, item.period_b],
            ),
        ],
        legend=ChartLegend(
            visible=True,
            position="bottom",
            items=[
                ChartLegendItem(key="period_a", label=label_a, color=tint(accent, 0.45)),
                ChartLegendItem(key="period_b", label=label_b, color=accent),
            ],
        ),
        x_axis=ChartAxis(label="Period", ticks=[label_a, label_b]),
        y_axis=ChartAxis(
            label=label,
            ticks=_y_ticks([item.period_a, item.period_b], item.unit, currency),
        ),
        annotation=ChartAnnotation(
            label=(
                f"{item.change_percent:+.1f}% change"
                if item.change_percent is not None
                else "Change"
            ),
            detail=format_with_unit(item.delta, item.unit, currency=currency),
            kind="delta",
        ),
        table=ChartTable(
            columns=["Period", label],
            rows=[
                [label_a, format_value(item.period_a, item.unit, currency=currency)],
                [label_b, format_value(item.period_b, item.unit, currency=currency)],
            ],
        ),
        widget_ids=[widget.widget_id],
        result_ids=[widget.result_id],
    )


def build_waterfall_chart(
    widget: DashboardWidgetView,
    comparison: ComparisonResult,
    *,
    accent: str,
    currency: str | None,
    section: str = "comparative",
) -> ChartSpec | None:
    contribution = comparison.contribution
    if contribution is None or contribution.suppressed or not contribution.items:
        return None
    unit = next(
        (item.unit for item in comparison.metrics if item.metric == contribution.metric),
        "currency",
    )
    ordered = sorted(contribution.items, key=lambda item: item.delta, reverse=True)[:6]
    categories = ["Previous period", *[item.value for item in ordered], "Latest period"]
    values: list[float | None] = [
        contribution.period_a_total,
        *[item.delta for item in ordered],
        contribution.period_b_total,
    ]
    return ChartSpec(
        id=f"chart-{widget.widget_id}-waterfall",
        section=section,  # type: ignore[arg-type]
        type="waterfall",
        accent=accent,
        title=_short(f"{METRIC_LABELS[contribution.metric]} change drivers"),
        subtitle=_short(
            f"{_DIMENSION_LABELS.get(contribution.dimension, contribution.dimension)} "
            "contribution to the period change",
            110,
        ),
        unit=unit,
        value_format="currency" if unit in {"currency", "currency_per_order"} else "number",
        categories=categories,
        series=[
            ChartSeries(
                key="delta",
                label="Change",
                color=accent,
                values=values,
            )
        ],
        legend=ChartLegend(visible=False),
        x_axis=ChartAxis(label="Step", ticks=categories),
        y_axis=ChartAxis(
            label=METRIC_LABELS[contribution.metric],
            ticks=_y_ticks(
                [value for value in values if value is not None], unit, currency
            ),
        ),
        annotation=ChartAnnotation(
            label=(
                "Total change "
                f"{format_with_unit(contribution.total_delta, unit, currency=currency)}"
            ),
            kind="delta",
        ),
        table=ChartTable(
            columns=[
                "Step",
                METRIC_LABELS[contribution.metric],
                "Contribution",
            ],
            rows=[
                [
                    "Previous period",
                    format_value(contribution.period_a_total, unit, currency=currency),
                    "—",
                ],
                *[
                    [
                        item.value,
                        format_value(item.delta, unit, currency=currency),
                        f"{item.contribution_percent:,.1f}%"
                        if item.contribution_percent is not None
                        else "—",
                    ]
                    for item in ordered
                ],
                [
                    "Latest period",
                    format_value(contribution.period_b_total, unit, currency=currency),
                    "—",
                ],
            ],
        ),
        widget_ids=[widget.widget_id],
        result_ids=[widget.result_id],
    )


def build_box_plot(
    column: ProfileColumn,
    *,
    accent: str,
    section: str = "distribution",
    result_id: UUID | None = None,
) -> ChartSpec | None:
    summary = column.numeric_summary
    if summary is None:
        return None
    if summary.maximum < summary.minimum:
        return None
    return ChartSpec(
        id=f"chart-distribution-{column.position}",
        section=section,  # type: ignore[arg-type]
        type="box",
        accent=accent,
        title=_short(f"{column.name} distribution"),
        subtitle="Full dataset · not filter-scoped",
        unit="units",
        value_format="number",
        categories=[column.name],
        series=[],
        legend=ChartLegend(visible=False),
        x_axis=ChartAxis(label=column.name, ticks=[column.name]),
        y_axis=ChartAxis(
            label=column.name,
            ticks=[
                format_compact(summary.minimum, "units"),
                format_compact(summary.percentile_25, "units"),
                format_compact(summary.median, "units"),
                format_compact(summary.percentile_75, "units"),
                format_compact(summary.maximum, "units"),
            ],
        ),
        distribution=BoxSummary(
            minimum=summary.minimum,
            p25=summary.percentile_25,
            median=summary.median,
            p75=summary.percentile_75,
            maximum=summary.maximum,
        ),
        table=ChartTable(
            columns=["Statistic", column.name],
            rows=[
                ["Minimum", f"{summary.minimum:,.2f}"],
                ["25th percentile", f"{summary.percentile_25:,.2f}"],
                ["Median", f"{summary.median:,.2f}"],
                ["75th percentile", f"{summary.percentile_75:,.2f}"],
                ["Maximum", f"{summary.maximum:,.2f}"],
            ],
        ),
        result_ids=[result_id] if result_id is not None else [],
    )


def pick_profile_column(
    snapshot: AnalyticsSnapshot, mapping: dict[str, str] | None
) -> ProfileColumn | None:
    """Prefer the mapped revenue column, else the widest numeric column."""

    profile = snapshot.profile
    if profile is None:
        return None
    numeric = [column for column in profile.columns if column.numeric_summary is not None]
    if not numeric:
        return None
    if mapping:
        for field in ("revenue", "unit_price", "quantity"):
            name = mapping.get(field)
            if name:
                match = next((column for column in numeric if column.name == name), None)
                if match is not None:
                    return match
    return max(numeric, key=lambda column: column.distinct_count)
