"""Unit tests for the evidence-gated insight derivation."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from app.schemas.analytics import (
    ComparisonMetric,
    ComparisonResult,
    GroupItem,
    MetricGroups,
    MetricResult,
    MetricSeries,
    ResolvedRange,
    TimeBucket,
)
from app.schemas.profiles import DatasetProfile, ProfileAnomaly
from app.services.analytics_snapshot import AnalyticsSnapshot
from app.services.insights import derive_insights

RESULT = UUID("f1111111-1111-4111-8111-111111111111")
PROFILE_RESULT = UUID("f9999999-9999-4999-8999-999999999999")


def _range(start: str, end: str) -> ResolvedRange:
    return ResolvedRange(
        kind="absolute",
        start=date.fromisoformat(start),
        end=date.fromisoformat(end),
    )


def _metric(metric: str, value: float, unit: str = "currency") -> MetricResult:
    return MetricResult(
        metric=metric,  # type: ignore[arg-type]
        value=value,
        unit=unit,  # type: ignore[arg-type]
        available=True,
    )


def _snapshot(**overrides: Any) -> AnalyticsSnapshot:
    values: dict[str, Any] = {
        "dataset_name": "Electronic sales",
        "row_count": 40,
        "filters": [],
        "returns_policy": "net",
        "date_ranges": ["01 Oct 2026 – 20 Oct 2026"],
        "anchor_date": date(2026, 10, 20),
        "dataset_versions": [1],
        "metric_versions": ["1.0"],
        "computed_at": datetime(2026, 10, 20, 9, 0, tzinfo=UTC),
        "currency": "₹",
        "metrics": {"revenue": _metric("revenue", 1_402_452.95)},
        "comparisons": {},
        "comparison": None,
        "groups": [],
        "series": [],
        "warnings": [],
        "assumptions": [],
        "result_ids": [RESULT],
    }
    values.update(overrides)
    return AnalyticsSnapshot(**values)


def _categories(values: list[float]) -> MetricGroups:
    return MetricGroups(
        metric="revenue",
        dimension="category",
        items=[
            GroupItem(value=f"Category {index}", metric_value=value)
            for index, value in enumerate(values)
        ],
    )


def test_spread_dimension_reports_the_leader_without_calling_it_concentrated() -> None:
    group = _categories([100.0 - index * 4 for index in range(19)])

    insights = derive_insights(_snapshot(groups=[group]))

    spread = next(insight for insight in insights if insight.kind == "spread")
    assert spread.id == "spread-category"
    assert spread.headline == ("Category 0 leads category revenue at 8.2% across 19 values")
    assert "top three hold" in spread.evidence
    assert all(insight.kind != "concentration" for insight in insights)


def test_concentrated_dimension_does_not_also_get_a_spread_insight() -> None:
    group = _categories([900.0, 30.0, 25.0, 25.0, 20.0])

    insights = derive_insights(_snapshot(groups=[group]))
    kinds = {insight.kind for insight in insights}

    assert "concentration" in kinds
    assert "spread" not in kinds


def test_top_three_dimension_does_not_also_get_a_spread_insight() -> None:
    group = _categories([400.0, 200.0, 150.0, 150.0, 100.0])

    insights = derive_insights(_snapshot(groups=[group]))
    kinds = {insight.kind for insight in insights}

    assert "ranking_spread" in kinds
    assert "spread" not in kinds


def test_folded_product_tail_is_included_in_share_denominators() -> None:
    group = MetricGroups(
        metric="revenue",
        dimension="product",
        other_group_count=10,
        items=[
            GroupItem(value="Hero", metric_value=70.0),
            GroupItem(value="Second", metric_value=10.0),
            GroupItem(value="Third", metric_value=10.0),
            GroupItem(value="Fourth", metric_value=5.0),
            GroupItem(value="Fifth", metric_value=5.0),
            GroupItem(value="__other__", metric_value=1000.0),
        ],
    )

    insights = derive_insights(_snapshot(groups=[group]))
    kinds = {insight.kind for insight in insights}

    assert "concentration" not in kinds
    assert "ranking_spread" not in kinds
    spread = next(insight for insight in insights if insight.kind == "spread")
    assert "at 6.4% across 5 values" in spread.headline


def test_long_tail_products_are_described_from_the_folded_other_bucket() -> None:
    group = MetricGroups(
        metric="revenue",
        dimension="product",
        other_group_count=20,
        items=[
            GroupItem(value="Pavilion 14", metric_value=300.0),
            GroupItem(value="OLED 55 inch", metric_value=250.0),
            GroupItem(value="MacBook Air M2", metric_value=150.0),
            GroupItem(value="__other__", metric_value=300.0),
        ],
    )

    insights = derive_insights(_snapshot(groups=[group]))

    long_tail = next(insight for insight in insights if insight.kind == "long_tail")
    assert long_tail.id == "long-tail-product"
    assert long_tail.headline == "20 long-tail products hold 30.0% of revenue"
    assert "₹300.00 of ₹1,000.00" in long_tail.evidence


def test_clean_profile_with_anomalies_skips_data_quality_but_reports_outliers() -> None:
    profile = DatasetProfile(
        row_count=40,
        column_count=12,
        missing_value_count=0,
        missing_value_percent=0.0,
        duplicate_row_count=0,
        anomalies=[
            ProfileAnomaly(
                column="unit_price_inr",
                kind="outlier_values",
                count=1,
                message="Values outside the interquartile range were detected for review.",
            ),
            ProfileAnomaly(
                column="quantity",
                kind="outlier_values",
                count=2,
                message="Values outside the interquartile range were detected for review.",
            ),
        ],
        columns=[],
    )

    insights = derive_insights(_snapshot(profile=profile, profile_result_id=PROFILE_RESULT))
    kinds = {insight.kind for insight in insights}

    assert "data_quality" not in kinds
    anomaly = next(insight for insight in insights if insight.kind == "data_anomaly")
    assert anomaly.headline == "3 outlier values are flagged for review"
    assert "unit_price_inr (1 outlier value)" in anomaly.evidence
    assert PROFILE_RESULT in anomaly.result_ids


def test_single_anomaly_reads_in_the_singular() -> None:
    profile = DatasetProfile(
        row_count=40,
        column_count=12,
        missing_value_count=0,
        missing_value_percent=0.0,
        duplicate_row_count=0,
        anomalies=[
            ProfileAnomaly(
                column="quantity",
                kind="negative_values",
                count=1,
                message="Negative values were detected for review.",
            )
        ],
        columns=[],
    )

    insights = derive_insights(_snapshot(profile=profile, profile_result_id=PROFILE_RESULT))
    anomaly = next(insight for insight in insights if insight.kind == "data_anomaly")
    assert anomaly.headline == "1 negative value is flagged for review"


def test_zero_baseline_comparison_is_explained_as_a_coverage_gap() -> None:
    period_a = _range("2026-09-01", "2026-09-20")
    period_b = _range("2026-10-01", "2026-10-20")
    comparison = ComparisonMetric(
        metric="revenue",
        unit="currency",
        period_a=0.0,
        period_b=1_402_452.95,
        delta=None,
        change_percent=None,
    )
    block = ComparisonResult(period_a=period_a, period_b=period_b, metrics=[comparison])

    insights = derive_insights(_snapshot(comparisons={"revenue": comparison}, comparison=block))
    coverage = next(insight for insight in insights if insight.kind == "coverage")

    assert coverage.id == "coverage-gap"
    assert coverage.headline == ("No prior-period revenue exists, so no change is shown")
    assert "₹0.00" in coverage.evidence
    assert "₹1,402,452.95" in coverage.evidence
    assert all(insight.kind != "period_change" for insight in insights)


def test_single_bucket_series_is_explained_as_a_coverage_gap() -> None:
    series = MetricSeries(
        metric="revenue",
        granularity="month",
        buckets=[
            TimeBucket(
                start=date(2026, 10, 1),
                end=date(2026, 10, 20),
                value=1_402_452.95,
            )
        ],
    )

    insights = derive_insights(_snapshot(series=[series]))
    coverage = next(insight for insight in insights if insight.kind == "coverage")

    assert coverage.headline == "Revenue covers a single month, so no trend is available"
    assert "A trend needs at least three buckets" in coverage.evidence
    assert all(insight.kind != "trend_peak" for insight in insights)


def test_coverage_is_absent_when_the_comparison_has_a_real_baseline() -> None:
    period_a = _range("2026-01-01", "2026-01-31")
    period_b = _range("2026-02-01", "2026-02-28")
    comparison = ComparisonMetric(
        metric="revenue",
        unit="currency",
        period_a=80_000.0,
        period_b=94_800.0,
        delta=14_800.0,
        change_percent=18.5,
    )
    block = ComparisonResult(period_a=period_a, period_b=period_b, metrics=[comparison])

    insights = derive_insights(_snapshot(comparisons={"revenue": comparison}, comparison=block))

    assert all(insight.kind != "coverage" for insight in insights)
    assert any(insight.kind == "period_change" for insight in insights)


def test_insight_headlines_stay_within_the_presentation_word_budget() -> None:
    profile = DatasetProfile(
        row_count=40,
        column_count=12,
        missing_value_count=0,
        missing_value_percent=0.0,
        duplicate_row_count=0,
        anomalies=[
            ProfileAnomaly(
                column="quantity",
                kind="outlier_values",
                count=2,
                message="Values outside the interquartile range were detected for review.",
            )
        ],
        columns=[],
    )
    group = _categories([100.0 - index * 4 for index in range(19)])

    insights = derive_insights(
        _snapshot(groups=[group], profile=profile, profile_result_id=PROFILE_RESULT)
    )

    assert insights
    for insight in insights:
        assert len(insight.headline.split()) <= 22
        assert insight.evidence
        assert insight.explanation
