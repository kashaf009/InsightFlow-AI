"""Assemble the dashboard presentation from persisted widget views.

The builder is deterministic and read-only. It never queries the analytics
engine, never invents a value and never drops a warning. Anything that cannot be
stated honestly (a chart type without a data foundation, a KPI without a stored
value) is omitted or shown with its stored reason.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from ..core.errors import DashboardPresentationInvalidError
from ..schemas.analytics import (
    ComparisonMetric,
    MetricName,
    MetricUnit,
    ResolvedRange,
)
from ..schemas.dashboard_presentation import (
    ChartSpec,
    ComparisonSummary,
    DashboardPresentation,
    ExecutiveSummary,
    Insight,
    KpiCard,
    MethodSummary,
    PresentationScope,
    PresentationSection,
    QualitySummary,
    Recommendation,
)
from ..schemas.dashboards import DashboardWidgetView
from ..schemas.profiles import DatasetProfile
from .analytics_snapshot import AnalyticsSnapshot, build_analytics_snapshot
from .chart_specs import (
    build_box_plot,
    build_comparison_chart,
    build_group_chart,
    build_line_chart,
    build_waterfall_chart,
    pick_profile_column,
)
from .formatting import (
    direction_for,
    format_count,
    format_percent,
    format_range,
    format_with_unit,
)
from .insights import METRIC_LABELS, derive_insights
from .palette import (
    EMPHASIS,
    NEGATIVE,
    SPECTRUM,
    AccentAssigner,
    distinct_accents,
)

KPI_ORDER: tuple[MetricName, ...] = (
    "revenue",
    "average_order_value",
    "order_count",
    "units_sold",
)
_EXCLUDED_CHARTS = [
    "Scatter plot (no persisted record-level coordinates)",
    "Histogram (no persisted row-level distribution)",
    "Correlation heatmap (single-metric results only)",
    "Stacked bar (groups are reported as one metric at a time)",
    "Funnel (no persisted stage data)",
]
_SECTION_TITLES = {
    "trend": ("Trend analysis", "How the selected metric moved over the persisted period."),
    "category": ("Category analysis", "Ranked contribution across the mapped dimension."),
    "distribution": (
        "Distribution analysis",
        "Spread of a numeric column in the full dataset.",
    ),
    "comparative": (
        "Comparative analysis",
        "Latest period versus the previous period.",
    ),
    "advanced": ("Advanced analysis", "Concentration and contribution signals."),
}
_TOTAL_CHART_CAP = 8
# Axis label budgets. Line charts sample at most 8 x ticks, and horizontal bar
# charts use one y tick per group while the builder caps groups at 10 — so the
# gate must allow those real maxima or a 10-group dashboard fails to load.
_MAX_X_AXIS_TICKS = 12
_MAX_Y_AXIS_TICKS = 10


def _scope_note(snapshot: AnalyticsSnapshot) -> str:
    parts = [snapshot.dataset_name, f"{format_count(snapshot.row_count)} rows"]
    parts.extend(snapshot.date_ranges[:1] or ["Full dataset"])
    if snapshot.filters:
        parts.append("Filtered")
    else:
        parts.append("No filters")
    parts.append("Net of returns" if snapshot.returns_policy == "net" else "Returns excluded")
    return " · ".join(parts)


def _kpi_explanation(
    label: str,
    widget: DashboardWidgetView,
    comparison: ComparisonMetric | None,
    *,
    period_a: ResolvedRange | None,
    period_b: ResolvedRange | None,
) -> tuple[str, ComparisonSummary | None, str]:
    if not widget.available:
        return (
            widget.reason or f"{label} is unavailable in the persisted result.",
            None,
            "unknown",
        )
    if comparison is None or comparison.change_percent is None:
        return (
            f"{label} is shown for {format_range(widget.date_range).lower()}.",
            None,
            "unknown",
        )
    direction = direction_for(comparison.metric, comparison.change_percent)
    if direction == "flat":
        sentence = f"{label} is unchanged versus the previous period."
    elif direction == "improved":
        sentence = (
            f"{label} is {format_percent(abs(comparison.change_percent))} higher than "
            "the previous period."
        )
    else:
        sentence = (
            f"{label} is {format_percent(abs(comparison.change_percent))} lower than "
            "the previous period."
        )
    summary = ComparisonSummary(
        label_a=format_range(period_a),
        label_b=format_range(period_b),
        period_a=comparison.period_a,
        period_b=comparison.period_b,
        delta=comparison.delta,
        change_percent=comparison.change_percent,
        direction=direction,  # type: ignore[arg-type]
    )
    return sentence, summary, direction


_UNIT_LABELS: dict[MetricUnit, str] = {
    "currency": "Currency",
    "currency_per_order": "Per order",
    "units": "Units",
    "orders": "Orders",
}


def build_kpis(snapshot: AnalyticsSnapshot) -> list[KpiCard]:
    widgets = [widget for widget in snapshot.widgets if widget.widget_type == "kpi"]
    cards: list[KpiCard] = []
    for index, metric in enumerate(KPI_ORDER):
        widget = next((item for item in widgets if item.metric == metric), None)
        if widget is None:
            continue
        result = next(
            (item for item in widget.metrics or [] if item.metric == metric),
            snapshot.metrics.get(metric),
        )
        value = result.value if result is not None else None
        available = bool(widget.available and result is not None and result.available)
        comparison = snapshot.comparisons.get(metric)
        # Prefer this widget's own comparison window: a KPI can be persisted
        # against a different period than another widget on the same dashboard.
        periods = widget.comparison or snapshot.comparison
        explanation, summary, direction = _kpi_explanation(
            METRIC_LABELS[metric],
            widget,
            comparison,
            period_a=periods.period_a if periods else None,
            period_b=periods.period_b if periods else None,
        )
        cards.append(
            KpiCard(
                id=f"kpi-{metric}",
                metric=metric,
                label=METRIC_LABELS[metric],
                unit=widget.unit,
                unit_label=_UNIT_LABELS[widget.unit],
                available=available,
                value=value if available else None,
                value_text=(
                    format_with_unit(value, widget.unit, currency=snapshot.currency)
                    if available
                    else "Unavailable"
                ),
                direction=direction,  # type: ignore[arg-type]
                comparison=summary,
                explanation=explanation,
                reason_code=widget.reason_code,
                reason=widget.reason,
                accent=SPECTRUM[index % len(SPECTRUM)],
                result_id=widget.result_id,
                widget_ids=[widget.widget_id],
            )
        )
    return cards


def build_chart_sections(snapshot: AnalyticsSnapshot) -> list[PresentationSection]:
    assigner = AccentAssigner()
    trend: list[ChartSpec] = []
    category: list[ChartSpec] = []
    comparative: list[ChartSpec] = []
    distribution: list[ChartSpec] = []
    seen_series: set[tuple[str, str, str]] = set()
    seen_groups: set[tuple[str, str]] = set()

    for widget in snapshot.widgets:
        if len(trend) + len(category) + len(comparative) + len(distribution) >= _TOTAL_CHART_CAP:
            break
        if widget.series is not None and widget.widget_type == "line":
            key = ("line", widget.series.metric, widget.series.granularity)
            if key in seen_series:
                continue
            seen_series.add(key)
            chart = build_line_chart(
                widget,
                widget.series,
                accent=assigner.assign(),
                currency=snapshot.currency,
            )
            if chart is not None:
                trend.append(chart)
        if widget.groups is not None:
            key = (widget.groups.metric, widget.groups.dimension)
            if key in seen_groups:
                continue
            seen_groups.add(key)
            chart = build_group_chart(
                widget,
                widget.groups,
                accent=assigner.assign(),
                currency=snapshot.currency,
                prefer_donut=widget.groups.dimension == "category",
            )
            if chart is not None:
                category.append(chart)
        if widget.comparison is not None and len(comparative) < 2:
            comparison_chart = build_comparison_chart(
                widget,
                widget.comparison,
                accent=assigner.assign(),
                currency=snapshot.currency,
            )
            if comparison_chart is not None:
                comparative.append(comparison_chart)
            waterfall = build_waterfall_chart(
                widget,
                widget.comparison,
                accent=assigner.assign(),
                currency=snapshot.currency,
            )
            if waterfall is not None:
                comparative.append(waterfall)

    column = pick_profile_column(snapshot, None)
    # A box plot without a profile result id would fail the sanity gate, so it
    # is only built when the profile can be cited as its source.
    if column is not None and snapshot.profile_result_id is not None:
        box = build_box_plot(
            column,
            accent=assigner.assign(),
            result_id=snapshot.profile_result_id,
        )
        if box is not None:
            distribution.append(box)

    sections: list[PresentationSection] = []
    for key, charts in (
        ("trend", trend),
        ("category", category),
        ("distribution", distribution),
        ("comparative", comparative),
    ):
        if not charts:
            continue
        title, subtitle = _SECTION_TITLES[key]
        sections.append(
            PresentationSection(
                key=key,  # type: ignore[arg-type]
                title=title,
                subtitle=subtitle,
                accent=charts[0].accent,
                charts=charts,
            )
        )
    return sections


def _highlights(snapshot: AnalyticsSnapshot, kpis: list[KpiCard]) -> list[str]:
    highlights: list[str] = []
    for card in kpis:
        if not card.available:
            continue
        if card.comparison is not None and card.comparison.change_percent is not None:
            highlights.append(
                f"{card.label}: {card.value_text} "
                f"({format_percent(card.comparison.change_percent, signed=True)})"
            )
        else:
            highlights.append(f"{card.label}: {card.value_text}")
        if len(highlights) == 4:
            break
    return highlights


def build_executive(
    snapshot: AnalyticsSnapshot,
    kpis: list[KpiCard],
    insights: list[Insight],
) -> ExecutiveSummary:
    available = [card for card in kpis if card.available]
    if insights:
        headline = insights[0].headline
    elif available:
        headline = f"{available[0].label} is the primary stored indicator"
    else:
        headline = "No supported KPI was available in the persisted results"
    narrative: list[str] = []
    if available:
        narrative.append(
            " ".join(
                f"{card.label} is {card.value_text} ({card.unit_label.lower()})."
                for card in available[:2]
            )
        )
    else:
        narrative.append(
            "Every KPI state is shown with its stored reason; no replacement value is used."
        )
    if insights:
        narrative.append(insights[0].explanation)
    if snapshot.profile is not None and snapshot.profile.missing_value_percent > 0:
        narrative.append(
            f"{format_percent(snapshot.profile.missing_value_percent)} of cells are missing "
            "in the full dataset; metrics use the usable rows only."
        )
    return ExecutiveSummary(
        headline=headline,
        narrative=narrative,
        highlights=_highlights(snapshot, kpis),
        scope_line=_scope_note(snapshot),
    )


def build_recommendations(insights: list[Insight]) -> list[Recommendation]:
    priority_by_kind = {
        "largest_drag": "high",
        "unavailable": "high",
        "data_quality": "medium",
        "data_anomaly": "medium",
        "coverage": "medium",
        "concentration": "medium",
        "top_contributor": "medium",
        "volume_value": "medium",
        "order_economics": "low",
        "ranking_spread": "low",
        "spread": "low",
        "long_tail": "low",
        "trend_peak": "low",
        "recurring_peak": "low",
        "distribution": "low",
    }
    accent_by_priority = {"high": NEGATIVE, "medium": EMPHASIS, "low": SPECTRUM[2]}
    recommendations: list[Recommendation] = []
    seen_actions: set[str] = set()
    for insight in insights:
        if not insight.action or insight.action in seen_actions:
            continue
        seen_actions.add(insight.action)
        priority = priority_by_kind.get(insight.kind, "low")
        recommendations.append(
            Recommendation(
                id=f"rec-{insight.id}",
                priority=priority,  # type: ignore[arg-type]
                title=insight.action,
                detail=insight.explanation,
                rationale=insight.evidence,
                next_step=insight.implication,
                accent=accent_by_priority[priority],
                widget_ids=insight.widget_ids,
            )
        )
        if len(recommendations) == 5:
            break
    return recommendations


def build_quality(snapshot: AnalyticsSnapshot) -> QualitySummary:
    profile = snapshot.profile
    unavailable = sum(1 for metric in snapshot.metrics.values() if not metric.available)
    note = (
        "Derived from persisted metric results; the dataset profile is not available "
        "for this version."
        if profile is None
        else "Metric results are filter-scoped; the distribution chart uses the full dataset."
    )
    return QualitySummary(
        row_count=snapshot.row_count,
        column_count=profile.column_count if profile is not None else None,
        missing_value_percent=(profile.missing_value_percent if profile is not None else None),
        duplicate_row_count=(profile.duplicate_row_count if profile is not None else None),
        anomaly_count=len(profile.anomalies) if profile is not None else 0,
        unavailable_metrics=unavailable,
        warnings=snapshot.warnings,
        note=note,
    )


def build_method(snapshot: AnalyticsSnapshot) -> MethodSummary:
    return MethodSummary(
        assumptions=snapshot.assumptions,
        notes=[
            "Charts, KPIs and insights read only persisted analysis results.",
            "Unavailable metrics keep their stored reason and never show a zero.",
        ],
        result_ids=snapshot.result_ids,
        excluded_charts=_EXCLUDED_CHARTS,
    )


def build_dashboard_presentation(
    widgets: list[DashboardWidgetView],
    *,
    title: str,
    dataset_name: str,
    generated_at: datetime | None = None,
    profile: DatasetProfile | None = None,
    profile_result_id: UUID | None = None,
) -> DashboardPresentation:
    """Build the complete presentation payload for one stored dashboard."""

    snapshot = build_analytics_snapshot(
        widgets,
        dataset_name=dataset_name,
        profile=profile,
        profile_result_id=profile_result_id,
    )
    if profile is not None:
        snapshot = replace(
            snapshot,
            profile_column=pick_profile_column(snapshot, None),
        )
    kpis = build_kpis(snapshot)
    insights = derive_insights(snapshot)
    sections = build_chart_sections(snapshot)
    recommendations = build_recommendations(insights)
    timestamp = generated_at or snapshot.computed_at or datetime(1970, 1, 1, tzinfo=UTC)
    presentation = DashboardPresentation(
        mode="stored",
        generated_at=timestamp,
        title=title,
        dataset_name=dataset_name,
        scope=PresentationScope(
            dataset_name=dataset_name,
            row_count=snapshot.row_count,
            filters=snapshot.filters,
            returns_policy=snapshot.returns_policy,
            date_ranges=snapshot.date_ranges,
            anchor_date=snapshot.anchor_date,
            dataset_versions=snapshot.dataset_versions,
            metric_versions=snapshot.metric_versions,
            computed_at=snapshot.computed_at,
            currency=snapshot.currency,
            mode="stored",
            note=_scope_note(snapshot),
        ),
        executive=build_executive(snapshot, kpis, insights),
        kpis=kpis,
        insights=insights,
        sections=sections,
        recommendations=recommendations,
        quality=build_quality(snapshot),
        method=build_method(snapshot),
    )
    try:
        assert_presentation_sane(presentation)
    except ValueError as exc:
        # A QA failure must stay a readable, CORS-safe error instead of a raw
        # exception the browser reports as an unreachable API.
        raise DashboardPresentationInvalidError() from exc
    return presentation


def _is_finite(value: float | None) -> bool:
    return value is None or math.isfinite(value)


def assert_presentation_sane(presentation: DashboardPresentation) -> None:
    """Reject a presentation that could mislead or break a renderer.

    Failures are programming errors, not user data errors: the builder either
    degrades the affected widget to a table or omits it before this runs.
    """

    seen_kpis: set[str] = set()
    for card in presentation.kpis:
        if card.id in seen_kpis:
            raise ValueError(f"duplicate KPI id {card.id}")
        seen_kpis.add(card.id)
        if not card.value_text:
            raise ValueError(f"KPI {card.id} has no formatted value")
        if card.available and card.value is None:
            raise ValueError(f"KPI {card.id} is available without a value")

    seen_insights: set[str] = set()
    for insight in presentation.insights:
        if insight.id in seen_insights:
            raise ValueError(f"duplicate insight id {insight.id}")
        seen_insights.add(insight.id)
        if len(insight.headline.split()) > 22:
            raise ValueError(f"insight {insight.id} headline is too long")
        if not insight.evidence or not insight.explanation:
            raise ValueError(f"insight {insight.id} is missing evidence")

    chart_ids: set[str] = set()
    accents: list[str] = []
    for section in presentation.sections:
        if not section.charts:
            raise ValueError(f"section {section.key} is empty")
        for chart in section.charts:
            if chart.id in chart_ids:
                raise ValueError(f"duplicate chart id {chart.id}")
            chart_ids.add(chart.id)
            accents.append(chart.accent)
            if chart.section != section.key:
                raise ValueError(f"chart {chart.id} is in the wrong section")
            if not chart.title:
                raise ValueError(f"chart {chart.id} has no title")
            if not chart.categories:
                raise ValueError(f"chart {chart.id} has no categories")
            if chart.type != "box" and not chart.series:
                raise ValueError(f"chart {chart.id} has no series")
            if (
                len(chart.x_axis.ticks) > _MAX_X_AXIS_TICKS
                or len(chart.y_axis.ticks) > _MAX_Y_AXIS_TICKS
            ):
                raise ValueError(f"chart {chart.id} has too many axis ticks")
            if len(chart.table.columns) == 0:
                raise ValueError(f"chart {chart.id} has no table alternative")
            if chart.type == "donut":
                for series in chart.series:
                    if any(value is not None and value < 0 for value in series.values):
                        raise ValueError(f"donut {chart.id} contains a negative value")
            for series in chart.series:
                if all(value is None for value in series.values):
                    raise ValueError(f"chart {chart.id} series is entirely null")
                if not all(_is_finite(value) for value in series.values):
                    raise ValueError(f"chart {chart.id} contains a non-finite value")
            if chart.distribution is not None:
                values = [
                    chart.distribution.minimum,
                    chart.distribution.p25,
                    chart.distribution.median,
                    chart.distribution.p75,
                    chart.distribution.maximum,
                ]
                if not all(math.isfinite(value) for value in values):
                    raise ValueError(f"box plot {chart.id} contains a non-finite value")
            if not chart.result_ids:
                raise ValueError(f"chart {chart.id} has no source result")
            if not chart.widget_ids and chart.section != "distribution":
                raise ValueError(f"chart {chart.id} has no source widget")
    if len(accents) <= 6 and not distinct_accents(accents):
        raise ValueError("charts must use a distinct accent each")


def load_dataset_profile(
    session,
    *,
    dataset_id: UUID,
    owner_id: UUID,
    version_id: UUID | None = None,
) -> tuple[DatasetProfile, UUID] | None:
    """Load the persisted profile for a dashboard's dataset version, if any.

    A missing or unreadable profile only disables the distribution chart and the
    data-quality insight; it never blocks the dashboard itself.
    """

    from pydantic import ValidationError
    from sqlalchemy import select

    from ..db.models import AnalysisResult, Project, Run

    statement = (
        select(AnalysisResult)
        .join(Run, Run.id == AnalysisResult.run_id)
        .join(Project, Project.id == Run.project_id)
        .where(
            AnalysisResult.dataset_id == dataset_id,
            AnalysisResult.result_type == "profile",
            Project.owner_id == owner_id,
        )
        .order_by(AnalysisResult.created_at.desc(), AnalysisResult.id.desc())
    )
    if version_id is not None:
        statement = statement.where(Run.dataset_version_id == version_id)
    result = session.scalars(statement).first()
    if result is None:
        return None
    try:
        return DatasetProfile.model_validate(result.payload_json), result.id
    except ValidationError:
        return None
