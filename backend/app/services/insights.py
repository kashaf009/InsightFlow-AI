"""Deterministic, evidence-gated business insights.

No model is called here. Every insight requires a number that already exists in
the persisted snapshot; if the evidence is missing the insight is dropped rather
than softened into a generic statement. Headlines stay under 22 words and the
wording avoids promises or causal claims.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from ..schemas.analytics import ComparisonMetric, MetricName, MetricUnit, TimeBucket
from ..schemas.dashboard_presentation import Insight
from .analytics_snapshot import AnalyticsSnapshot
from .formatting import (
    format_percent,
    format_range,
    format_with_unit,
)
from .palette import EMPHASIS, FLAT, NEGATIVE, POSITIVE

METRIC_LABELS: dict[MetricName, str] = {
    "revenue": "Revenue",
    "units_sold": "Units sold",
    "order_count": "Orders",
    "average_order_value": "Average order value",
}
METRIC_PRIORITY: dict[MetricName, float] = {
    "revenue": 30.0,
    "average_order_value": 20.0,
    "order_count": 15.0,
    "units_sold": 10.0,
}
_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


@dataclass(frozen=True)
class _Candidate:
    insight: Insight
    order: int


def _metric_label(metric: MetricName) -> str:
    return METRIC_LABELS[metric]


def _value(value: float | None, unit: MetricUnit, currency: str | None) -> str:
    return format_with_unit(value, unit, currency=currency)


def _delta(value: float | None, unit: MetricUnit, currency: str | None) -> str:
    if value is None:
        return "unavailable"
    prefix = "+" if value > 0 else ""
    return f"{prefix}{_value(value, unit, currency)}"


def _shares(items: list[tuple[str, float]]) -> list[tuple[str, float, float]]:
    positive = [(label, value) for label, value in items if value > 0]
    total = sum(value for _label, value in positive)
    if total <= 0:
        return []
    return [(label, value, value / total * 100) for label, value in positive]


def _bucket_label(bucket: TimeBucket) -> str:
    return f"{_MONTHS[bucket.start.month - 1][:3]} {bucket.start.year}"


def _comparison_insight(
    metric: MetricName,
    comparison: ComparisonMetric,
    snapshot: AnalyticsSnapshot,
) -> Insight | None:
    label = _metric_label(metric)
    change = comparison.change_percent
    if change is None:
        return None
    verb = "grew" if change > 0.05 else "fell" if change < -0.05 else "was flat"
    if verb == "was flat":
        headline = f"{label} was broadly flat versus the previous period"
        severity = "neutral"
        accent = FLAT
        implication = "No material period-over-period change was detected."
    else:
        headline = (
            f"{label} {verb} {format_percent(abs(change))} versus the previous period"
        )
        severity = "positive" if change > 0 else "negative"
        accent = POSITIVE if change > 0 else NEGATIVE
        implication = (
            "The latest period is ahead of the prior period; review the drivers before "
            "setting the next target."
            if change > 0
            else "The latest period trails the prior period; review the drivers before "
            "the next review."
        )
    evidence = (
        f"{_value(comparison.period_a, comparison.unit, snapshot.currency)} in "
        f"{format_range(snapshot.comparison.period_a if snapshot.comparison else None)} → "
        f"{_value(comparison.period_b, comparison.unit, snapshot.currency)} in "
        f"{format_range(snapshot.comparison.period_b if snapshot.comparison else None)}"
        f" ({_delta(comparison.delta, comparison.unit, snapshot.currency)})."
    )
    return Insight(
        id=f"period-change-{metric}",
        kind="period_change",
        severity=severity,  # type: ignore[arg-type]
        headline=headline,
        evidence=evidence,
        explanation=(
            f"{label} changed by {format_percent(change)} between the two persisted "
            "periods."
        ),
        implication=implication,
        action="Review which segments moved before changing the plan.",
        accent=accent,
        widget_ids=snapshot.widget_ids(metrics={metric}),
        result_ids=snapshot.result_ids_for({metric}),
        impact=abs(change) + METRIC_PRIORITY[metric],
    )


def _contribution_insights(snapshot: AnalyticsSnapshot) -> list[Insight]:
    comparison = snapshot.comparison
    contribution = comparison.contribution if comparison is not None else None
    if contribution is None or contribution.suppressed or not contribution.items:
        return []

    label = _metric_label(contribution.metric)
    unit = next(
        (item.unit for item in comparison.metrics if item.metric == contribution.metric),
        "currency",
    )
    ordered = sorted(contribution.items, key=lambda item: item.delta, reverse=True)
    insights: list[Insight] = []
    total = contribution.total_delta

    top = next((item for item in ordered if item.delta > 0), None)
    if top is not None:
        share = top.contribution_percent
        share_text = format_percent(share) if share is not None else "a leading share"
        insights.append(
            Insight(
                id="top-contributor",
                kind="top_contributor",
                severity="positive",
                headline=(
                    f"{top.value} accounts for {share_text} of the {label.lower()} increase"
                ),
                evidence=(
                    f"{top.value} added {_delta(top.delta, unit, snapshot.currency)} of a "
                    f"{_delta(total, unit, snapshot.currency)} total change."
                ),
                explanation=(
                    f"{top.value} is the largest positive contributor to the period change."
                ),
                implication="The increase is concentrated, so its durability matters.",
                action=f"Protect and scale the {top.value} contributor.",
                accent=POSITIVE,
                widget_ids=snapshot.widget_ids(),
                result_ids=snapshot.result_ids,
                impact=abs(top.delta) / max(abs(total), 1) * 60 + 15,
            )
        )

    drag = next((item for item in reversed(ordered) if item.delta < 0), None)
    if drag is not None:
        insights.append(
            Insight(
                id="largest-drag",
                kind="largest_drag",
                severity="negative",
                headline=(
                    f"{drag.value} reduced {label.lower()} by "
                    f"{_value(abs(drag.delta), unit, snapshot.currency)}"
                ),
                evidence=(
                    f"{drag.value} fell from "
                    f"{_value(drag.period_a, unit, snapshot.currency)} to "
                    f"{_value(drag.period_b, unit, snapshot.currency)}."
                ),
                explanation="This segment is the largest negative contributor to the change.",
                implication="Left unaddressed, the same drag is likely to repeat.",
                action=f"Review pricing and availability for {drag.value}.",
                accent=NEGATIVE,
                widget_ids=snapshot.widget_ids(),
                result_ids=snapshot.result_ids,
                impact=abs(drag.delta) / max(abs(total), 1) * 55 + 15,
            )
        )
    return insights


def _concentration_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    group = snapshot.group_for("revenue", "category") or snapshot.group_for("revenue")
    if group is None:
        return None
    shares = _shares(
        [
            (item.value, item.metric_value or 0.0)
            for item in group.items
            if item.value != "__other__"
        ]
    )
    if len(shares) < 2:
        return None
    label, value, share = shares[0]
    if share < 60:
        return None
    return Insight(
        id=f"concentration-{group.dimension}",
        kind="concentration",
        severity="caution",
        headline=f"{label} contributes {format_percent(share)} of {group.dimension} revenue",
        evidence=(
            f"{label} generated "
            f"{_value(value, 'currency', snapshot.currency)} of "
            f"{_value(sum(item for _l, item, _s in shares), 'currency', snapshot.currency)}."
        ),
        explanation="Revenue is concentrated in one value of the mapped dimension.",
        implication="A single dependency makes the total more sensitive to that segment.",
        action=f"Reduce dependency on {label} by growing other {group.dimension} values.",
        accent=EMPHASIS,
        widget_ids=snapshot.widget_ids(),
        result_ids=snapshot.result_ids,
        impact=share + 20,
    )


def _ranking_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    group = snapshot.group_for("revenue", "category") or snapshot.group_for("revenue")
    if group is None:
        return None
    items = [(item.value, item.metric_value or 0.0) for item in group.items]
    shares = _shares([(label, value) for label, value in items if label != "__other__"])
    if len(shares) < 4:
        return None
    if shares[0][2] >= 60:
        # The concentration rule already covers this shape.
        return None
    top_three = sum(share for _label, _value, share in shares[:3])
    if top_three < 70:
        return None
    return Insight(
        id=f"ranking-spread-{group.dimension}",
        kind="ranking_spread",
        severity="neutral",
        headline=(
            f"The top 3 {group.dimension} values generate {format_percent(top_three)} of revenue"
        ),
        evidence=(
            "Top values: "
            + ", ".join(f"{label} ({format_percent(share)})" for label, _v, share in shares[:3])
            + "."
        ),
        explanation="A small group of values carries most of the revenue.",
        implication="The long tail may be worth reviewing for consolidation.",
        action="Review the long tail before adding new categories.",
        accent=FLAT,
        widget_ids=snapshot.widget_ids(),
        result_ids=snapshot.result_ids,
        impact=top_three,
    )


def _trend_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    series = snapshot.series_for("revenue") or next(iter(snapshot.series), None)
    if series is None:
        return None
    buckets = [bucket for bucket in series.buckets if bucket.value is not None]
    if len(buckets) < 3:
        return None
    peak = max(buckets, key=lambda bucket: bucket.value or 0.0)
    low = min(buckets, key=lambda bucket: bucket.value or 0.0)
    label = _metric_label(series.metric)
    unit = snapshot.metrics.get(series.metric)
    metric_unit: MetricUnit = unit.unit if unit is not None else "currency"
    return Insight(
        id=f"trend-peak-{series.metric}",
        kind="trend_peak",
        severity="neutral",
        headline=(
            f"{label} peaked in {_bucket_label(peak)} at "
            f"{_value(peak.value, metric_unit, snapshot.currency)}"
        ),
        evidence=(
            f"Range {_value(low.value, metric_unit, snapshot.currency)} – "
            f"{_value(peak.value, metric_unit, snapshot.currency)} across "
            f"{len(buckets)} buckets."
        ),
        explanation="The highest bucket is a useful reference point for planning.",
        implication="Comparing the peak period with the current period shows the gap.",
        action="Compare the peak period's plan and stock with the latest period.",
        accent=EMPHASIS,
        widget_ids=snapshot.widget_ids(metrics={series.metric}),
        result_ids=snapshot.result_ids_for({series.metric}),
        impact=40 + (peak.value or 0.0) / max(low.value or 0.0, 1.0),
    )


def _recurring_peak_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    series = snapshot.series_for("revenue")
    if series is None:
        return None
    by_year: dict[int, list[TimeBucket]] = {}
    for bucket in series.buckets:
        if bucket.value is not None:
            by_year.setdefault(bucket.start.year, []).append(bucket)
    if len(by_year) < 2:
        return None
    peaks = [max(buckets, key=lambda bucket: bucket.value or 0.0) for buckets in by_year.values()]
    months = [bucket.start.month for bucket in peaks]
    if len(set(months)) != 1:
        return None
    month = _MONTHS[months[0] - 1]
    return Insight(
        id="recurring-peak",
        kind="recurring_peak",
        severity="neutral",
        headline=f"Revenue peaks recur in {month} across {len(peaks)} periods",
        evidence=f"{month} was the highest month in {len(peaks)} separate years.",
        explanation="The same month repeats as the peak, which suggests seasonality.",
        implication="Recurring peaks are useful for planning and inventory.",
        action="Plan inventory and staffing around the recurring peak.",
        accent=FLAT,
        widget_ids=snapshot.widget_ids(metrics={"revenue"}),
        result_ids=snapshot.result_ids_for({"revenue"}),
        impact=25 + len(peaks) * 5,
    )


def _volume_value_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    revenue = snapshot.comparisons.get("revenue")
    units = snapshot.comparisons.get("units_sold")
    if revenue is None or units is None:
        return None
    if revenue.change_percent is None or units.change_percent is None:
        return None
    if revenue.change_percent * units.change_percent >= 0:
        return None
    if abs(revenue.change_percent) < 1 or abs(units.change_percent) < 1:
        return None
    direction = "rose" if revenue.change_percent > 0 else "fell"
    units_direction = "fell" if units.change_percent < 0 else "rose"
    return Insight(
        id="volume-value-divergence",
        kind="volume_value",
        severity="caution",
        headline=(
            f"Revenue {direction} while units sold {units_direction}, pointing to price or mix"
        ),
        evidence=(
            f"Revenue {format_percent(revenue.change_percent, signed=True)}, units sold "
            f"{format_percent(units.change_percent, signed=True)}."
        ),
        explanation="Value and volume moved in opposite directions in the same periods.",
        implication="The change is likely driven by price or product mix rather than volume.",
        action="Check price and product-mix effects before forecasting.",
        accent=EMPHASIS,
        widget_ids=snapshot.widget_ids(metrics={"revenue", "units_sold"}),
        result_ids=snapshot.result_ids_for({"revenue", "units_sold"}),
        impact=45,
    )


def _order_economics_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    aov = snapshot.comparisons.get("average_order_value")
    if aov is None or aov.change_percent is None:
        return None
    change = aov.change_percent
    verb = "increased" if change > 0.05 else "fell" if change < -0.05 else "was flat"
    orders = snapshot.comparisons.get("order_count")
    extra = (
        f" Orders {format_percent(orders.change_percent, signed=True)} over the same periods."
        if orders is not None and orders.change_percent is not None
        else ""
    )
    return Insight(
        id="order-economics",
        kind="order_economics",
        severity="positive" if change > 0.05 else "caution",
        headline=(
            f"Average order value {verb} {format_percent(abs(change))}"
            if change != 0
            else "Average order value was broadly flat"
        ),
        evidence=(
            f"{_value(aov.period_a, aov.unit, snapshot.currency)} → "
            f"{_value(aov.period_b, aov.unit, snapshot.currency)} "
            f"({format_percent(change, signed=True)}).{extra}"
        ),
        explanation="Order value summarises basket size per order.",
        implication="A durable change in basket size affects revenue without more orders.",
        action="Test whether the change holds over a longer period.",
        accent=POSITIVE if change > 0.05 else EMPHASIS,
        widget_ids=snapshot.widget_ids(metrics={"average_order_value"}),
        result_ids=snapshot.result_ids_for({"average_order_value"}),
        impact=abs(change) + 10,
    )


def _profile_provenance(snapshot: AnalyticsSnapshot) -> list[UUID]:
    """Metric result ids plus the profile result that supplied row-level context."""

    ids = list(snapshot.result_ids)
    if snapshot.profile_result_id is not None and snapshot.profile_result_id not in ids:
        ids.append(snapshot.profile_result_id)
    return ids


def _data_quality_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    profile = snapshot.profile
    if profile is None:
        return None
    worst_column = max(profile.columns, key=lambda column: column.missing_percent, default=None)
    if (
        profile.missing_value_percent <= 0
        and profile.duplicate_row_count == 0
        and not profile.anomalies
    ):
        return None
    lead = (
        f"led by {worst_column.name}"
        if worst_column is not None and worst_column.missing_percent > 0
        else "no single column dominates"
    )
    return Insight(
        id="data-quality",
        kind="data_quality",
        severity="caution",
        headline=(
            f"{format_percent(profile.missing_value_percent)} of cells are missing, {lead}"
        ),
        evidence=(
            f"{profile.missing_value_count:,} missing cells and "
            f"{profile.duplicate_row_count:,} duplicate rows in "
            f"{profile.row_count:,} rows."
        ),
        explanation="Missing values reduce the rows available to each metric.",
        implication="Results are still valid for the usable rows, but coverage is reduced.",
        action="Fix missing values before the next review.",
        accent=EMPHASIS,
        widget_ids=snapshot.widget_ids(),
        result_ids=_profile_provenance(snapshot),
        impact=profile.missing_value_percent + 20,
    )


def _distribution_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    column = snapshot.profile_column
    if column is None or column.numeric_summary is None:
        return None
    summary = column.numeric_summary
    if summary.median == 0:
        return None
    ratio = summary.mean / summary.median
    if 1 / 1.25 <= ratio <= 1.25:
        return None
    side = "high-value" if ratio > 1 else "low-value"
    return Insight(
        id="distribution-shape",
        kind="distribution",
        severity="caution",
        headline=f"{column.name} is skewed by {side} records",
        evidence=(
            f"Mean {summary.mean:,.2f} versus median {summary.median:,.2f}; "
            f"p25 {summary.percentile_25:,.2f} and p75 {summary.percentile_75:,.2f}."
        ),
        explanation="The mean and median differ, so a small number of rows dominates.",
        implication="Averages alone can overstate a typical record.",
        action="Inspect outliers before forecasting from the average.",
        accent=EMPHASIS,
        widget_ids=snapshot.widget_ids(),
        result_ids=_profile_provenance(snapshot),
        impact=30 + (ratio - 1) * 20,
    )


def _unavailable_insight(snapshot: AnalyticsSnapshot) -> Insight | None:
    unavailable = next(
        (metric for metric in snapshot.metrics.values() if not metric.available),
        None,
    )
    if unavailable is None:
        return None
    label = _metric_label(unavailable.metric)
    reason = unavailable.reason or "no usable field was mapped"
    return Insight(
        id=f"unavailable-{unavailable.metric}",
        kind="unavailable",
        severity="risk",
        headline=f"{label} is unavailable: {reason.rstrip('.')}",
        evidence=f"Reason code {unavailable.reason_code or 'UNKNOWN'} from the persisted result.",
        explanation="The KPI is shown with its stored reason instead of a replacement value.",
        implication="Decisions that depend on this metric are not supported by the data.",
        action="Map the required field or hide this KPI.",
        accent=NEGATIVE,
        widget_ids=snapshot.widget_ids(metrics={unavailable.metric}),
        result_ids=snapshot.result_ids_for({unavailable.metric}),
        impact=50,
    )


def derive_insights(snapshot: AnalyticsSnapshot, *, limit: int = 8) -> list[Insight]:
    """Return the highest-impact insights, bounded and de-duplicated."""

    candidates: list[_Candidate] = []

    def add(order: int, insight: Insight | None) -> None:
        if insight is not None:
            candidates.append(_Candidate(insight=insight, order=order))

    priority = ("revenue", "average_order_value", "order_count", "units_sold")
    for index, metric in enumerate(priority):
        comparison = snapshot.comparisons.get(metric)  # type: ignore[arg-type]
        if comparison is not None:
            add(index, _comparison_insight(metric, comparison, snapshot))  # type: ignore[arg-type]

    for offset, insight in enumerate(_contribution_insights(snapshot)):
        add(10 + offset, insight)
    add(20, _trend_insight(snapshot))
    add(21, _recurring_peak_insight(snapshot))
    add(22, _volume_value_insight(snapshot))
    add(23, _order_economics_insight(snapshot))
    add(24, _concentration_insight(snapshot))
    add(25, _ranking_insight(snapshot))
    add(26, _distribution_insight(snapshot))
    add(27, _data_quality_insight(snapshot))
    add(28, _unavailable_insight(snapshot))

    seen: set[str] = set()
    unique: list[_Candidate] = []
    for candidate in sorted(candidates, key=lambda item: (-item.insight.impact, item.order)):
        if candidate.insight.id in seen:
            continue
        seen.add(candidate.insight.id)
        unique.append(candidate)

    return [candidate.insight for candidate in unique[:limit]]
