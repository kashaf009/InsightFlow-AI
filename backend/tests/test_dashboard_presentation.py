"""Unit tests for the deterministic dashboard presentation layer."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

import pytest
from app.core.errors import DashboardPresentationInvalidError
from app.schemas.analytics import (
    ComparisonGroupItem,
    ComparisonMetric,
    ComparisonResult,
    ContributionBlock,
    GroupItem,
    MetricFilter,
    MetricGroups,
    MetricResult,
    MetricSeries,
    ResolvedRange,
    TimeBucket,
)
from app.schemas.dashboard_presentation import DashboardPresentation
from app.schemas.dashboards import DashboardWidgetView
from app.schemas.profiles import (
    CategoricalSummary,
    DatasetProfile,
    NumericSummary,
    ProfileAnomaly,
    ProfileColumn,
)
from app.services.dashboard_presentation import (
    assert_presentation_sane,
    build_dashboard_presentation,
)
from app.services.formatting import (
    direction_for,
    format_compact,
    format_percent,
    format_range,
    format_with_unit,
    resolve_currency,
)
from app.services.palette import (
    NEUTRAL_SLOTS,
    AccentAssigner,
    contrast_ratio,
    distinct_accents,
)

RESULT = UUID("f1111111-1111-4111-8111-111111111111")
DATASET = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
VERSION = UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")
CURRENCY_ASSUMPTION = "One currency token was detected: ₹. No conversion is applied."
GENERATED_AT = datetime(2026, 4, 1, 9, 30, tzinfo=UTC)


def _range(start: str, end: str) -> ResolvedRange:
    return ResolvedRange(
        kind="absolute",
        start=date.fromisoformat(start),
        end=date.fromisoformat(end),
    )


def _metric(metric: str, value: float | None, unit: str, available: bool = True) -> MetricResult:
    return MetricResult(
        metric=metric,  # type: ignore[arg-type]
        value=value,
        unit=unit,  # type: ignore[arg-type]
        available=available,
        reason_code=None if available else "MISSING_FIELDS",
        reason=None if available else "The required field is not mapped.",
    )


def _view(
    widget_id: str,
    widget_type: str,
    metric: str,
    *,
    unit: str = "currency",
    title: str | None = None,
    metrics: list[MetricResult] | None = None,
    groups: MetricGroups | None = None,
    series: MetricSeries | None = None,
    comparison: ComparisonResult | None = None,
    table_source: str | None = None,
    available: bool = True,
    filters: list[MetricFilter] | None = None,
    warnings: list | None = None,
) -> DashboardWidgetView:
    return DashboardWidgetView(
        widget_id=widget_id,
        widget_type=widget_type,  # type: ignore[arg-type]
        title=title or widget_id.replace("-", " ").title(),
        result_id=RESULT,
        metric=metric,  # type: ignore[arg-type]
        unit=unit,  # type: ignore[arg-type]
        available=available,
        reason_code=None if available else "MISSING_FIELDS",
        reason=None if available else "The required field is not mapped.",
        dataset_version_id=VERSION,
        dataset_version=1,
        metric_version="1.0",
        anchor_date=date(2026, 3, 31),
        computed_at=datetime(2026, 3, 31, 12, 0, tzinfo=UTC),
        has_groups=groups is not None,
        has_series=series is not None,
        has_comparison=comparison is not None,
        table_source=table_source,  # type: ignore[arg-type]
        version_kind="raw",
        row_count=1200,
        date_range=_range("2026-01-01", "2026-03-31"),
        filters=filters or [],
        returns_policy="net",
        warnings=warnings or [],
        assumptions=[CURRENCY_ASSUMPTION],
        metrics=metrics,
        groups=groups,
        series=series,
        comparison=comparison,
    )


def _comparison() -> ComparisonResult:
    period_a = _range("2026-01-01", "2026-01-31")
    period_b = _range("2026-02-01", "2026-02-28")
    return ComparisonResult(
        period_a=period_a,
        period_b=period_b,
        metrics=[
            ComparisonMetric(
                metric="revenue",
                unit="currency",
                period_a=80000.0,
                period_b=94800.0,
                delta=14800.0,
                change_percent=18.5,
            ),
            ComparisonMetric(
                metric="units_sold",
                unit="units",
                period_a=1000.0,
                period_b=940.0,
                delta=-60.0,
                change_percent=-6.0,
            ),
            ComparisonMetric(
                metric="order_count",
                unit="orders",
                period_a=640.0,
                period_b=680.0,
                delta=40.0,
                change_percent=6.25,
            ),
            ComparisonMetric(
                metric="average_order_value",
                unit="currency_per_order",
                period_a=125.0,
                period_b=139.41,
                delta=14.41,
                change_percent=11.53,
            ),
        ],
        contribution=ContributionBlock(
            metric="revenue",
            dimension="category",
            period_a_total=80000.0,
            period_b_total=94800.0,
            total_delta=14800.0,
            suppressed=False,
            threshold=0.0,
            items=[
                ComparisonGroupItem(
                    value="Home",
                    period_a=48000.0,
                    period_b=62300.0,
                    delta=14300.0,
                    change_percent=29.8,
                    contribution_percent=96.6,
                    status="existing",
                ),
                ComparisonGroupItem(
                    value="Garden",
                    period_a=32000.0,
                    period_b=32500.0,
                    delta=500.0,
                    change_percent=1.6,
                    contribution_percent=3.4,
                    status="existing",
                ),
            ],
        ),
    )


def _category_groups() -> MetricGroups:
    return MetricGroups(
        metric="revenue",
        dimension="category",
        items=[
            GroupItem(value="Home", metric_value=62300.0),
            GroupItem(value="Garden", metric_value=21400.0),
            GroupItem(value="Outdoor", metric_value=8900.0),
            GroupItem(value="Other", metric_value=2200.0),
        ],
    )


def _region_groups() -> MetricGroups:
    return MetricGroups(
        metric="revenue",
        dimension="region",
        items=[
            GroupItem(value="North", metric_value=52000.0),
            GroupItem(value="South", metric_value=30000.0),
            GroupItem(value="West", metric_value=12800.0),
        ],
    )


def _series() -> MetricSeries:
    return MetricSeries(
        metric="revenue",
        granularity="month",
        buckets=[
            TimeBucket(start=date(2026, 1, 1), end=date(2026, 1, 31), value=80000.0),
            TimeBucket(start=date(2026, 2, 1), end=date(2026, 2, 28), value=94800.0),
            TimeBucket(start=date(2026, 3, 1), end=date(2026, 3, 31), value=91200.0),
        ],
    )


def _profile() -> DatasetProfile:
    return DatasetProfile(
        row_count=1200,
        column_count=6,
        missing_value_count=144,
        missing_value_percent=2.0,
        duplicate_row_count=3,
        anomalies=[
            ProfileAnomaly(kind="outlier_values", count=4, message="Four outliers were kept.")
        ],
        columns=[
            ProfileColumn(
                name="revenue",
                position=1,
                inferred_type="number",
                non_null_count=1180,
                missing_count=20,
                missing_percent=1.7,
                distinct_count=980,
                numeric_summary=NumericSummary(
                    minimum=0.0,
                    maximum=9000.0,
                    mean=210.0,
                    median=95.0,
                    p25=40.0,
                    p75=240.0,
                ),
            ),
            ProfileColumn(
                name="category",
                position=2,
                inferred_type="string",
                non_null_count=1200,
                missing_count=0,
                missing_percent=0.0,
                distinct_count=8,
                categorical_summary=CategoricalSummary(distinct_count=8, top_values=[]),
            ),
        ],
    )


def _widgets(*, include_comparison: bool = True) -> list[DashboardWidgetView]:
    kpis = [
        _view(
            "revenue-kpi",
            "kpi",
            "revenue",
            metrics=[_metric("revenue", 169200.0, "currency")],
        ),
        _view(
            "aov-kpi",
            "kpi",
            "average_order_value",
            unit="currency_per_order",
            metrics=[_metric("average_order_value", 139.41, "currency_per_order")],
        ),
        _view(
            "orders-kpi",
            "kpi",
            "order_count",
            unit="orders",
            metrics=[_metric("order_count", 1214.0, "orders")],
        ),
        _view(
            "units-kpi",
            "kpi",
            "units_sold",
            unit="units",
            metrics=[_metric("units_sold", 2160.0, "units")],
        ),
    ]
    line = _view(
        "revenue-trend",
        "line",
        "revenue",
        title="Revenue trend",
        series=_series(),
    )
    category = _view(
        "revenue-category",
        "bar",
        "revenue",
        title="Revenue by category",
        groups=_category_groups(),
    )
    region = _view(
        "revenue-region",
        "bar",
        "revenue",
        title="Revenue by region",
        groups=_region_groups(),
    )
    comparison = _view(
        "revenue-comparison",
        "table",
        "revenue",
        title="Revenue period comparison",
        table_source="comparison",
        comparison=_comparison(),
    )
    widgets = [*kpis, line, category, region]
    if include_comparison:
        widgets.append(comparison)
    return widgets


@pytest.fixture
def presentation() -> DashboardPresentation:
    return build_dashboard_presentation(
        _widgets(),
        title="Sales performance",
        dataset_name="Sales data",
        generated_at=GENERATED_AT,
        profile=_profile(),
        profile_result_id=UUID("f9999999-9999-4999-8999-999999999999"),
    )


def test_currency_is_read_from_the_persisted_assumption() -> None:
    assert resolve_currency([CURRENCY_ASSUMPTION]) == "₹"
    assert resolve_currency(["Returns are net-included."]) is None
    assert format_with_unit(1234.5, "currency", currency="₹") == "₹1,234.50"
    assert format_with_unit(-1234.5, "currency", currency="₹") == "-₹1,234.50"
    assert format_with_unit(1234.0, "units") == "1,234 units"
    assert format_compact(1_250_000, "currency", currency="₹") == "₹1.2M"
    assert format_percent(18.463, signed=True) == "+18.5%"


def test_direction_is_metric_aware_and_flat_is_explicit() -> None:
    assert direction_for("revenue", 4.2) == "improved"
    assert direction_for("revenue", -4.2) == "declined"
    assert direction_for("units_sold", 0.0) == "flat"
    assert direction_for("orders", None) == "unknown"


def test_spectrum_accents_are_distinct_and_contrast_safe() -> None:
    assigner = AccentAssigner()
    colors = [assigner.assign() for _ in range(len(NEUTRAL_SLOTS))]
    assert distinct_accents(colors)
    assert all(contrast_ratio(color, "#071733") >= 3.0 for color in colors)
    assert assigner.assign(purpose="negative") == "#fb7185"
    assert assigner.assign(purpose="emphasis") == "#fcd34d"


def test_ten_group_bar_chart_passes_the_axis_gate() -> None:
    groups = MetricGroups(
        metric="revenue",
        dimension="category",
        items=[
            GroupItem(value=f"Category {index}", metric_value=10_000.0 - index * 500)
            for index in range(10)
        ],
    )
    widgets = [
        _view(
            "revenue-category",
            "bar",
            "revenue",
            title="Revenue by category",
            groups=groups,
        )
    ]

    presentation = build_dashboard_presentation(
        widgets,
        title="Category coverage",
        dataset_name="Electronic sales",
        generated_at=GENERATED_AT,
    )

    chart = presentation.sections[0].charts[0]
    assert chart.type == "bar"
    assert len(chart.y_axis.ticks) == 10
    assert len(chart.categories) == 10
    assert_presentation_sane(presentation)


def test_gate_failure_raises_a_user_safe_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(_presentation: DashboardPresentation) -> None:
        raise ValueError("chart internal detail")

    monkeypatch.setattr(
        "app.services.dashboard_presentation.assert_presentation_sane",
        reject,
    )

    with pytest.raises(DashboardPresentationInvalidError):
        build_dashboard_presentation(
            _widgets(),
            title="Sales performance",
            dataset_name="Sales data",
            generated_at=GENERATED_AT,
        )


def test_presentation_has_kpis_with_deltas_and_one_accent_per_chart(
    presentation: DashboardPresentation,
) -> None:
    assert [card.metric for card in presentation.kpis] == [
        "revenue",
        "average_order_value",
        "order_count",
        "units_sold",
    ]
    revenue = presentation.kpis[0]
    assert revenue.value_text == "₹169,200.00"
    assert revenue.comparison is not None
    assert revenue.comparison.change_percent == 18.5
    assert revenue.direction == "improved"
    assert "higher" in revenue.explanation

    charts = [chart for section in presentation.sections for chart in section.charts]
    assert [section.key for section in presentation.sections] == [
        "trend",
        "category",
        "distribution",
        "comparative",
    ]
    assert len(charts) >= 5
    assert distinct_accents([chart.accent for chart in charts])
    assert all(chart.table.rows for chart in charts)
    assert all(chart.title and chart.result_ids for chart in charts)


def test_insights_are_evidence_based_and_bounded(
    presentation: DashboardPresentation,
) -> None:
    assert 1 <= len(presentation.insights) <= 8
    assert len({insight.id for insight in presentation.insights}) == len(presentation.insights)
    for insight in presentation.insights:
        assert insight.evidence
        assert insight.explanation
        assert len(insight.headline.split()) <= 22
    kinds = {insight.kind for insight in presentation.insights}
    assert "period_change" in kinds
    assert "volume_value" in kinds
    assert "top_contributor" in kinds


def test_recommendations_are_prioritised_and_advisory(
    presentation: DashboardPresentation,
) -> None:
    assert presentation.recommendations
    assert all(
        recommendation.priority in {"high", "medium", "low"}
        for recommendation in presentation.recommendations
    )
    assert len(presentation.recommendations) <= 5


def test_presentation_is_deterministic() -> None:
    first = build_dashboard_presentation(
        _widgets(),
        title="Sales performance",
        dataset_name="Sales data",
        generated_at=GENERATED_AT,
        profile=_profile(),
        profile_result_id=UUID("f9999999-9999-4999-8999-999999999999"),
    )
    second = build_dashboard_presentation(
        _widgets(),
        title="Sales performance",
        dataset_name="Sales data",
        generated_at=GENERATED_AT,
        profile=_profile(),
        profile_result_id=UUID("f9999999-9999-4999-8999-999999999999"),
    )
    assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_unavailable_metrics_degrade_without_fake_values() -> None:
    widgets = [
        _view(
            "units-kpi",
            "kpi",
            "units_sold",
            unit="units",
            available=False,
            metrics=[
                _metric("units_sold", None, "units", available=False),
            ],
        )
    ]
    presentation = build_dashboard_presentation(
        widgets,
        title="Units",
        dataset_name="Sales data",
        generated_at=GENERATED_AT,
    )
    card = presentation.kpis[0]
    assert card.available is False
    assert card.value is None
    assert card.value_text == "Unavailable"
    assert card.reason_code == "MISSING_FIELDS"
    assert presentation.sections == []
    assert "Units sold is unavailable" in presentation.executive.headline


def test_sanity_gate_rejects_duplicate_chart_accents(
    presentation: DashboardPresentation,
) -> None:
    payload = presentation.model_dump(mode="json")
    first = payload["sections"][0]["charts"][0]
    payload["sections"][1]["charts"][0]["accent"] = first["accent"]
    with pytest.raises(ValueError):
        assert_presentation_sane(DashboardPresentation.model_validate(payload))


def test_box_plot_is_omitted_without_a_profile_result() -> None:
    presentation = build_dashboard_presentation(
        _widgets(),
        title="Sales performance",
        dataset_name="Sales data",
        generated_at=GENERATED_AT,
        profile=_profile(),
        profile_result_id=None,
    )
    charts = [chart for section in presentation.sections for chart in section.charts]
    assert charts
    assert all(chart.type != "box" for chart in charts)


def test_profile_insights_cite_the_profile_result(
    presentation: DashboardPresentation,
) -> None:
    profile_id = UUID("f9999999-9999-4999-8999-999999999999")
    profile_insights = [
        insight
        for insight in presentation.insights
        if insight.kind in {"data_quality", "distribution"}
    ]
    assert profile_insights
    for insight in profile_insights:
        assert profile_id in insight.result_ids


def test_kpi_comparison_labels_follow_the_kpi_widget() -> None:
    other_comparison = _comparison().model_copy(
        update={
            "period_a": _range("2025-01-01", "2025-01-31"),
            "period_b": _range("2025-02-01", "2025-02-28"),
        }
    )
    comparison_widget = _view(
        "revenue-comparison",
        "table",
        "revenue",
        table_source="comparison",
        comparison=other_comparison,
    )
    revenue_kpi = _view(
        "revenue-kpi",
        "kpi",
        "revenue",
        metrics=[_metric("revenue", 169200.0, "currency")],
        comparison=_comparison(),
    )
    presentation = build_dashboard_presentation(
        [comparison_widget, revenue_kpi],
        title="Sales performance",
        dataset_name="Sales data",
        generated_at=GENERATED_AT,
    )
    card = next(card for card in presentation.kpis if card.metric == "revenue")
    assert card.comparison is not None
    assert card.comparison.label_a == format_range(_range("2026-01-01", "2026-01-31"))
    assert card.comparison.label_b == format_range(_range("2026-02-01", "2026-02-28"))
