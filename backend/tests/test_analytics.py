"""Deterministic KPI service tests with hand-calculated fixture answers."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from io import StringIO
from time import perf_counter
from uuid import UUID

import pyarrow as pa
import pytest
from app.core.errors import InvalidPeriodsError, MetricQueryTooLargeError
from app.schemas.analytics import (
    SUPPORTED_METRICS,
    AbsoluteDateRange,
    ComparisonRequest,
    MetricFilter,
    MetricQueryRequest,
    RelativeDateRange,
)
from app.schemas.mapping import ConfirmedMapping
from app.services.analytics import (
    NormalizedTable,
    build_groups,
    build_metrics_response,
    build_series,
    evaluate_kpis,
    normalize_table,
    resolve_comparison,
    resolve_range,
    rows_in_range,
)

from phase5_fixtures import (
    PHASE5_ALL_NEGATIVE_CSV,
    PHASE5_EXPECTED,
    PHASE5_EXPECTED_ALL_NEGATIVE,
    PHASE5_EXPECTED_CATEGORY_REVENUE,
    PHASE5_EXPECTED_COMPARISON,
    PHASE5_EXPECTED_GROUP_SHIFT,
    PHASE5_EXPECTED_MONTHLY_REVENUE,
    PHASE5_GROUP_SHIFT_CSV,
    PHASE5_GROUP_SHIFT_MAPPING,
    PHASE5_LEAP_DAY_CSV,
    PHASE5_MAPPING,
    PHASE5_MISSING_FIELDS_CSV,
    PHASE5_MIXED_CURRENCY_CSV,
    PHASE5_SALES_CSV,
    PHASE5_SINGLE_CURRENCY_CSV,
)


def table_from_csv(content: bytes) -> pa.Table:
    parsed = list(csv.DictReader(StringIO(content.decode("utf-8"))))
    columns = {
        name: [row[name] if row[name].strip() else None for row in parsed] for name in parsed[0]
    }
    return pa.table(columns)


def normalized(content: bytes, mapping: dict[str, str | None] | None = None) -> NormalizedTable:
    return normalize_table(
        table_from_csv(content),
        ConfirmedMapping(**(mapping or PHASE5_MAPPING)),
    )


def values_by_metric(table: NormalizedTable) -> dict[str, float | None]:
    evaluation = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    return {result.metric: result.value for result in evaluation.metrics}


def decimal_value(value: float | None) -> Decimal:
    assert value is not None
    return Decimal(str(value))


def test_full_fixture_matches_hand_calculated_kpis() -> None:
    table = normalized(PHASE5_SALES_CSV)
    evaluation = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    values = {result.metric: result.value for result in evaluation.metrics}

    assert decimal_value(values["revenue"]) == PHASE5_EXPECTED["revenue"]
    assert decimal_value(values["units_sold"]) == PHASE5_EXPECTED["units_sold"]
    assert decimal_value(values["order_count"]) == Decimal(PHASE5_EXPECTED["order_count"])
    assert decimal_value(values["average_order_value"]) == PHASE5_EXPECTED["average_order_value"]
    assert all(result.available for result in evaluation.metrics)
    assert evaluation.missing_fields == []
    assert len(table.rows) == 12
    assert table.first_date == date.fromisoformat(PHASE5_EXPECTED["first_date"])
    assert table.anchor_date == date.fromisoformat(PHASE5_EXPECTED["anchor_date"])
    assert table.currency_status == "unspecified"
    assert table.currency_tokens == ()

    warning_counts = {warning.code: warning.count for warning in evaluation.warnings}
    assert warning_counts["NEGATIVE_REVENUE_INCLUDED"] == 1
    assert warning_counts["NEGATIVE_QUANTITY_INCLUDED"] == 1
    assert warning_counts["ZERO_REVENUE_ROWS"] == 1
    assert warning_counts["MISSING_REVENUE_VALUES"] == 1
    assert warning_counts["UNPARSEABLE_REVENUE_VALUES"] == 1
    assert warning_counts["MISSING_QUANTITY_VALUES"] == 1
    assert warning_counts["MISSING_UNIT_PRICE_VALUES"] == 1


def test_range_selection_uses_inclusive_dates() -> None:
    table = normalized(PHASE5_SALES_CSV)
    january = rows_in_range(table.rows, date(2026, 1, 1), date(2026, 1, 31))
    evaluation = evaluate_kpis(
        table,
        january,
        ["revenue", "units_sold", "order_count"],
        "net",
    )
    values = {result.metric: result.value for result in evaluation.metrics}

    assert decimal_value(values["revenue"]) == PHASE5_EXPECTED_MONTHLY_REVENUE["2026-01"]
    assert decimal_value(values["units_sold"]) == Decimal("5")
    assert decimal_value(values["order_count"]) == Decimal("2")


def test_all_negative_fixture_net_and_exclude_policies() -> None:
    table = normalized(PHASE5_ALL_NEGATIVE_CSV)
    expected = PHASE5_EXPECTED_ALL_NEGATIVE

    net = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    net_values = {result.metric: result.value for result in net.metrics}
    assert decimal_value(net_values["revenue"]) == expected["net_revenue"]
    assert decimal_value(net_values["units_sold"]) == expected["net_units"]
    assert decimal_value(net_values["order_count"]) == Decimal(expected["order_count"])
    assert decimal_value(net_values["average_order_value"]) == expected["average_order_value"]
    net_warnings = {warning.code: warning.count for warning in net.warnings}
    assert net_warnings["NEGATIVE_REVENUE_INCLUDED"] == 2
    assert net_warnings["NEGATIVE_QUANTITY_INCLUDED"] == 2

    excluded = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "exclude")
    excluded_values = {result.metric: result.value for result in excluded.metrics}
    assert decimal_value(excluded_values["revenue"]) == expected["excluded_revenue"]
    assert decimal_value(excluded_values["units_sold"]) == expected["excluded_units"]
    assert decimal_value(excluded_values["order_count"]) == Decimal(
        expected["excluded_order_count"]
    )
    average_order_value = next(
        result for result in excluded.metrics if result.metric == "average_order_value"
    )
    assert average_order_value.available is False
    assert average_order_value.reason_code == "ZERO_ORDERS"
    excluded_warnings = {warning.code: warning.count for warning in excluded.warnings}
    assert excluded_warnings["NEGATIVE_ROWS_EXCLUDED"] == expected["excluded_rows"]


def test_mixed_currency_blocks_only_revenue_and_aov() -> None:
    table = normalized(PHASE5_MIXED_CURRENCY_CSV)
    evaluation = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    by_metric = {result.metric: result for result in evaluation.metrics}

    assert table.currency_status == "mixed"
    assert table.currency_tokens == ("$", "€")
    assert by_metric["revenue"].available is False
    assert by_metric["revenue"].reason_code == "MIXED_CURRENCY"
    assert by_metric["average_order_value"].available is False
    assert by_metric["average_order_value"].reason_code == "MIXED_CURRENCY"
    assert decimal_value(by_metric["units_sold"].value) == Decimal("3")
    assert decimal_value(by_metric["order_count"].value) == Decimal("2")
    warning_codes = {warning.code for warning in evaluation.warnings}
    assert "MIXED_CURRENCY" in warning_codes
    assert evaluation.missing_fields == []


def test_single_currency_is_reported_without_blocking() -> None:
    table = normalized(PHASE5_SINGLE_CURRENCY_CSV)
    evaluation = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    values = {result.metric: result.value for result in evaluation.metrics}

    assert table.currency_status == "single"
    assert table.currency_tokens == ("$",)
    assert decimal_value(values["revenue"]) == Decimal("30")
    assert decimal_value(values["average_order_value"]) == Decimal("15")
    assert any("One currency token was detected: $" in line for line in evaluation.assumptions)


def test_missing_fields_are_unavailable_not_zero() -> None:
    mapping = {
        "date": "order_date",
        "quantity": "quantity",
        "order_id": "order_id",
    }
    table = normalized(PHASE5_MISSING_FIELDS_CSV, mapping)
    evaluation = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    by_metric = {result.metric: result for result in evaluation.metrics}

    assert by_metric["revenue"].available is False
    assert by_metric["revenue"].reason_code == "MISSING_FIELDS"
    assert by_metric["average_order_value"].available is False
    assert by_metric["average_order_value"].reason_code == "MISSING_FIELDS"
    assert decimal_value(by_metric["units_sold"].value) == Decimal("3")
    assert decimal_value(by_metric["order_count"].value) == Decimal("2")
    assert evaluation.missing_fields == ["revenue", "unit_price"]


def test_native_excel_types_and_text_parsing_rules() -> None:
    native = pa.table(
        {
            "order_date": pa.array([date(2026, 1, 5), date(2026, 1, 6)], type=pa.date32()),
            "revenue": pa.array([1234.56, -25.0], type=pa.float64()),
            "quantity": pa.array([2, -1], type=pa.int64()),
            "unit_price": pa.array([617.28, 25.0], type=pa.float64()),
            "order_id": ["N-1", "N-2"],
        }
    )
    table = normalize_table(native, ConfirmedMapping(**PHASE5_MAPPING))
    values = values_by_metric(table)
    assert decimal_value(values["revenue"]) == Decimal("1209.56")
    assert decimal_value(values["units_sold"]) == Decimal("1")
    assert decimal_value(values["average_order_value"]) == Decimal("604.78")

    text = table_from_csv(
        b"order_id,order_date,revenue,quantity,unit_price\n"
        b'T-1,2026-01-05T10:00:00Z,"$1,234.56",1,1234.56\n'
        b"T-2,2026-01-06,(25.00),-1,25.00\n"
    )
    text_table = normalize_table(text, ConfirmedMapping(**PHASE5_MAPPING))
    text_values = values_by_metric(text_table)
    assert text_table.currency_status == "single"
    assert text_table.currency_tokens == ("$",)
    assert text_table.anchor_date == date(2026, 1, 6)
    assert decimal_value(text_values["revenue"]) == Decimal("1209.56")
    assert decimal_value(text_values["average_order_value"]) == Decimal("604.78")


def test_identical_input_produces_identical_results() -> None:
    table = normalized(PHASE5_SALES_CSV)
    first = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    second = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")

    assert first == second
    assert [result.model_dump() for result in first.metrics] == [
        result.model_dump() for result in second.metrics
    ]


def test_resolve_ranges_anchor_to_dataset_maximum() -> None:
    table = normalized(PHASE5_SALES_CSV)

    full = resolve_range(None, table)
    assert (full.kind, full.start, full.end) == (
        "full",
        date(2026, 1, 5),
        date(2026, 5, 25),
    )

    absolute = resolve_range(
        AbsoluteDateRange(start=date(2026, 2, 1), end=date(2026, 2, 28)),
        table,
    )
    assert (absolute.start, absolute.end) == (date(2026, 2, 1), date(2026, 2, 28))

    six_months = resolve_range(
        RelativeDateRange(unit="month", count=6),
        table,
    )
    assert (six_months.start, six_months.end) == (
        date(2025, 12, 1),
        date(2026, 5, 25),
    )

    previous_six_months = resolve_range(
        RelativeDateRange(unit="month", count=6, offset=6),
        table,
    )
    assert (previous_six_months.start, previous_six_months.end) == (
        date(2025, 6, 1),
        date(2025, 11, 25),
    )

    two_weeks = resolve_range(RelativeDateRange(unit="week", count=2), table)
    assert (two_weeks.start, two_weeks.end) == (date(2026, 5, 18), date(2026, 5, 25))

    year = resolve_range(RelativeDateRange(unit="year", count=1), table)
    assert (year.start, year.end) == (date(2026, 1, 1), date(2026, 5, 25))


def test_comparison_rejects_overlap_and_reversed_periods() -> None:
    table = normalized(PHASE5_SALES_CSV)
    overlapping = ComparisonRequest(
        period_a=AbsoluteDateRange(start=date(2026, 1, 1), end=date(2026, 3, 31)),
        period_b=AbsoluteDateRange(start=date(2026, 3, 1), end=date(2026, 4, 30)),
    )
    with pytest.raises(InvalidPeriodsError):
        resolve_comparison(overlapping, table)

    reversed_periods = ComparisonRequest(
        period_a=AbsoluteDateRange(start=date(2026, 4, 1), end=date(2026, 4, 30)),
        period_b=AbsoluteDateRange(start=date(2026, 1, 1), end=date(2026, 1, 31)),
    )
    with pytest.raises(InvalidPeriodsError):
        resolve_comparison(reversed_periods, table)

    allowed = resolve_comparison(overlapping.model_copy(update={"allow_overlap": True}), table)
    assert allowed[0].start == date(2026, 1, 1)


def test_groups_match_hand_calculated_category_totals() -> None:
    table = normalized(PHASE5_SALES_CSV)
    blocks = build_groups(
        table,
        table.rows,
        ["revenue", "units_sold", "order_count"],
        "category",
        "net",
    )
    by_metric = {block.metric: block for block in blocks}

    revenue_items = {item.value: item.metric_value for item in by_metric["revenue"].items}
    assert decimal_value(revenue_items["Hardware"]) == PHASE5_EXPECTED_CATEGORY_REVENUE["Hardware"]
    assert decimal_value(revenue_items["Software"]) == PHASE5_EXPECTED_CATEGORY_REVENUE["Software"]

    unit_items = {item.value: item.metric_value for item in by_metric["units_sold"].items}
    assert decimal_value(unit_items["Hardware"]) == Decimal("11")
    assert decimal_value(unit_items["Software"]) == Decimal("6")

    order_items = {item.value: item.metric_value for item in by_metric["order_count"].items}
    assert decimal_value(order_items["Hardware"]) == Decimal("7")
    assert decimal_value(order_items["Software"]) == Decimal("4")


def test_groups_fold_the_remainder_into_other() -> None:
    categories = [f"Category {index:02d}" for index in range(1, 26)]
    table = pa.table(
        {
            "order_id": [f"B-{index}" for index in range(1, 26)],
            "order_date": ["2026-01-01"] * 25,
            "revenue": [str(index) for index in range(1, 26)],
            "quantity": ["1"] * 25,
            "unit_price": [str(index) for index in range(1, 26)],
            "product": categories,
            "category": categories,
            "region": ["North"] * 25,
        }
    )
    normalized_table = normalize_table(table, ConfirmedMapping(**PHASE5_MAPPING))
    blocks = build_groups(
        normalized_table,
        normalized_table.rows,
        ["revenue"],
        "category",
        "net",
    )
    block = blocks[0]

    assert block.other_group_count == 5
    assert len(block.items) == 21
    assert block.items[0].value == "Category 25"
    assert block.items[-1].value == "__other__"
    assert block.items[-1].metric_value == 15.0


def test_monthly_series_matches_hand_calculated_values() -> None:
    table = normalized(PHASE5_SALES_CSV)
    series = build_series(
        table,
        table.rows,
        ["revenue", "units_sold", "average_order_value"],
        "month",
        date(2026, 1, 1),
        date(2026, 5, 31),
        "net",
    )
    by_metric = {block.metric: block for block in series}
    revenue_buckets = by_metric["revenue"].buckets

    assert [bucket.start.isoformat() for bucket in revenue_buckets] == [
        "2026-01-01",
        "2026-02-01",
        "2026-03-01",
        "2026-04-01",
        "2026-05-01",
    ]
    assert [decimal_value(bucket.value) for bucket in revenue_buckets] == list(
        PHASE5_EXPECTED_MONTHLY_REVENUE.values()
    )
    assert revenue_buckets[0].end == date(2026, 1, 31)
    assert revenue_buckets[-1].end == date(2026, 5, 31)
    assert decimal_value(by_metric["units_sold"].buckets[1].value) == Decimal("3")


def test_daily_series_fills_empty_days() -> None:
    table = normalized(PHASE5_SALES_CSV)
    series = build_series(
        table,
        table.rows,
        ["revenue", "average_order_value"],
        "day",
        date(2026, 1, 1),
        date(2026, 1, 7),
        "net",
    )
    by_metric = {block.metric: block for block in series}
    revenue_buckets = by_metric["revenue"].buckets
    average_buckets = by_metric["average_order_value"].buckets

    assert len(revenue_buckets) == 7
    assert decimal_value(revenue_buckets[4].value) == Decimal("240")
    assert decimal_value(revenue_buckets[5].value) == Decimal("0")
    assert decimal_value(average_buckets[4].value) == Decimal("240")
    assert average_buckets[5].value is None


def test_series_rejects_more_than_the_bucket_limit() -> None:
    table = normalized(PHASE5_SALES_CSV)
    with pytest.raises(MetricQueryTooLargeError):
        build_series(
            table,
            table.rows,
            ["revenue"],
            "day",
            date(2024, 1, 1),
            date(2025, 12, 31),
            "net",
        )


def metrics_request(**overrides: object) -> MetricQueryRequest:
    payload: dict[str, object] = {
        "metrics": list(SUPPORTED_METRICS),
        "returns_policy": "net",
    }
    payload.update(overrides)
    return MetricQueryRequest(**payload)


def response_for(table: NormalizedTable, request: MetricQueryRequest):
    return build_metrics_response(
        dataset_id=UUID(int=1),
        dataset_version_id=UUID(int=2),
        dataset_version=1,
        version_kind="raw",
        table=table,
        request=request,
    )


def test_comparison_matches_hand_calculated_contribution() -> None:
    table = normalized(PHASE5_SALES_CSV)
    response = response_for(
        table,
        metrics_request(
            compare=ComparisonRequest(
                period_a=AbsoluteDateRange(start=date(2026, 1, 1), end=date(2026, 3, 31)),
                period_b=AbsoluteDateRange(start=date(2026, 4, 1), end=date(2026, 5, 31)),
            ),
            group_by="category",
            contribution_metric="revenue",
        ),
    )
    assert response.comparison is not None
    comparison = response.comparison
    revenue = next(metric for metric in comparison.metrics if metric.metric == "revenue")
    assert decimal_value(revenue.period_a) == PHASE5_EXPECTED_COMPARISON["period_a_revenue"]
    assert decimal_value(revenue.period_b) == PHASE5_EXPECTED_COMPARISON["period_b_revenue"]
    assert decimal_value(revenue.delta) == PHASE5_EXPECTED_COMPARISON["delta"]
    assert decimal_value(revenue.change_percent) == PHASE5_EXPECTED_COMPARISON["change_percent"]

    contribution = comparison.contribution
    assert contribution is not None
    assert contribution.suppressed is False
    assert contribution.threshold == 4.905
    items = {item.value: item for item in contribution.items}
    hardware = PHASE5_EXPECTED_COMPARISON["groups"]["Hardware"]
    software = PHASE5_EXPECTED_COMPARISON["groups"]["Software"]
    assert decimal_value(items["Hardware"].delta) == hardware["delta"]
    assert decimal_value(items["Hardware"].contribution_percent) == hardware["contribution_percent"]
    assert items["Hardware"].status == "existing"
    assert decimal_value(items["Software"].contribution_percent) == software["contribution_percent"]
    assert items["Software"].status == "new"

    top_level = {result.metric: result.value for result in response.metrics}
    assert decimal_value(top_level["revenue"]) == Decimal("375")
    assert decimal_value(top_level["units_sold"]) == Decimal("7")
    assert decimal_value(top_level["order_count"]) == Decimal("5")
    assert decimal_value(top_level["average_order_value"]) == Decimal("75")
    assert response.date_range is not None
    assert response.date_range.start == date(2026, 4, 1)


def test_comparison_lists_new_and_vanished_groups() -> None:
    table = normalized(PHASE5_GROUP_SHIFT_CSV, PHASE5_GROUP_SHIFT_MAPPING)
    response = response_for(
        table,
        metrics_request(
            metrics=["revenue"],
            compare=ComparisonRequest(
                period_a=AbsoluteDateRange(start=date(2026, 1, 1), end=date(2026, 1, 31)),
                period_b=AbsoluteDateRange(start=date(2026, 2, 1), end=date(2026, 2, 28)),
            ),
            group_by="category",
            contribution_metric="revenue",
        ),
    )
    comparison = response.comparison
    assert comparison is not None and comparison.contribution is not None
    items = {item.value: item for item in comparison.contribution.items}

    expected = PHASE5_EXPECTED_GROUP_SHIFT["groups"]
    for group, values in expected.items():
        assert items[group].status == values["status"]
        assert decimal_value(items[group].delta) == values["delta"]
        assert decimal_value(items[group].contribution_percent) == values["contribution_percent"]
    assert items["Gamma"].change_percent is None
    assert items["Gamma"].change_reason == "ZERO_BASELINE"


def test_zero_baseline_reports_undefined_change() -> None:
    table = normalized(PHASE5_SALES_CSV)
    response = response_for(
        table,
        metrics_request(
            metrics=["revenue"],
            compare=ComparisonRequest(
                period_a=AbsoluteDateRange(start=date(2026, 3, 1), end=date(2026, 3, 31)),
                period_b=AbsoluteDateRange(start=date(2026, 4, 1), end=date(2026, 4, 30)),
            ),
            group_by="category",
            contribution_metric="revenue",
        ),
    )
    comparison = response.comparison
    assert comparison is not None
    revenue = comparison.metrics[0]
    assert revenue.period_a == 0.0
    assert revenue.period_b == 240.0
    assert revenue.change_percent is None
    assert revenue.change_reason == "ZERO_BASELINE"

    contribution = comparison.contribution
    assert contribution is not None
    assert contribution.suppressed is False
    items = {item.value: item for item in contribution.items}
    assert items["Hardware"].status == "new"
    assert items["Hardware"].change_percent is None
    assert decimal_value(items["Hardware"].contribution_percent) == Decimal("62.5")
    assert decimal_value(items["Software"].contribution_percent) == Decimal("37.5")


def test_zero_total_delta_suppresses_contribution() -> None:
    table = pa.table(
        {
            "order_id": ["Z-1", "Z-2"],
            "order_date": ["2026-01-10", "2026-02-10"],
            "revenue": ["100.00", "100.00"],
            "quantity": ["1", "1"],
            "unit_price": ["100.00", "100.00"],
            "product": ["Alpha", "Beta"],
            "category": ["Alpha", "Beta"],
            "region": ["North", "North"],
        }
    )
    normalized_table = normalize_table(table, ConfirmedMapping(**PHASE5_MAPPING))
    response = response_for(
        normalized_table,
        metrics_request(
            metrics=["revenue"],
            compare=ComparisonRequest(
                period_a=AbsoluteDateRange(start=date(2026, 1, 1), end=date(2026, 1, 31)),
                period_b=AbsoluteDateRange(start=date(2026, 2, 1), end=date(2026, 2, 28)),
            ),
            group_by="category",
            contribution_metric="revenue",
        ),
    )
    contribution = response.comparison.contribution
    assert contribution is not None
    assert contribution.suppressed is True
    assert contribution.total_delta == 0.0
    assert all(item.contribution_percent is None for item in contribution.items)
    items = {item.value: item for item in contribution.items}
    assert items["Alpha"].status == "vanished"
    assert items["Beta"].status == "new"
    assert items["Alpha"].delta == -100.0
    assert items["Beta"].delta == 100.0


def test_filters_apply_to_metrics_and_groups() -> None:
    table = normalized(PHASE5_SALES_CSV)
    response = response_for(
        table,
        metrics_request(filters=[MetricFilter(field="category", values=["Hardware"])]),
    )
    values = {result.metric: result.value for result in response.metrics}
    assert decimal_value(values["revenue"]) == PHASE5_EXPECTED_CATEGORY_REVENUE["Hardware"]
    assert decimal_value(values["units_sold"]) == Decimal("11")
    assert decimal_value(values["order_count"]) == Decimal("7")
    assert response.filters[0].field == "category"


def test_empty_period_returns_zero_additive_metrics() -> None:
    table = normalized(PHASE5_SALES_CSV)
    rows = rows_in_range(table.rows, date(2025, 1, 1), date(2025, 1, 31))
    evaluation = evaluate_kpis(table, rows, list(SUPPORTED_METRICS), "net")
    by_metric = {result.metric: result for result in evaluation.metrics}

    assert decimal_value(by_metric["revenue"].value) == Decimal("0")
    assert decimal_value(by_metric["units_sold"].value) == Decimal("0")
    assert decimal_value(by_metric["order_count"].value) == Decimal("0")
    assert by_metric["average_order_value"].available is False
    assert by_metric["average_order_value"].reason_code == "ZERO_ORDERS"


def test_all_unparseable_revenue_values_are_unavailable() -> None:
    table = normalized(
        b"order_id,order_date,revenue,quantity,unit_price\n"
        b"X-1,2026-01-01,abc,1,10.00\n"
        b"X-2,2026-01-02,def,2,10.00\n"
    )
    evaluation = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    by_metric = {result.metric: result for result in evaluation.metrics}

    assert by_metric["revenue"].available is False
    assert by_metric["revenue"].reason_code == "INVALID_VALUES"
    assert by_metric["average_order_value"].reason_code == "INVALID_VALUES"
    assert decimal_value(by_metric["units_sold"].value) == Decimal("3")
    assert decimal_value(by_metric["order_count"].value) == Decimal("2")


def test_empty_order_ids_are_excluded_from_order_count() -> None:
    table = normalized(
        b"order_id,order_date,revenue,quantity,unit_price\n"
        b",2026-01-01,10.00,1,10.00\n"
        b",2026-01-02,20.00,2,10.00\n"
    )
    evaluation = evaluate_kpis(table, table.rows, list(SUPPORTED_METRICS), "net")
    by_metric = {result.metric: result for result in evaluation.metrics}

    assert decimal_value(by_metric["revenue"].value) == Decimal("30")
    assert decimal_value(by_metric["order_count"].value) == Decimal("0")
    assert by_metric["average_order_value"].reason_code == "ZERO_ORDERS"
    warning_counts = {warning.code: warning.count for warning in evaluation.warnings}
    assert warning_counts["MISSING_ORDER_ID_VALUES"] == 2


def test_leap_day_single_rows_are_handled() -> None:
    table = normalized(PHASE5_LEAP_DAY_CSV)
    evaluation = evaluate_kpis(table, table.rows, ["revenue"], "net")
    assert decimal_value(evaluation.metrics[0].value) == Decimal("30")

    series = build_series(
        table,
        table.rows,
        ["revenue"],
        "day",
        date(2024, 2, 29),
        date(2024, 3, 1),
        "net",
    )
    buckets = series[0].buckets
    assert [bucket.start for bucket in buckets] == [
        date(2024, 2, 29),
        date(2024, 3, 1),
    ]
    assert [decimal_value(bucket.value) for bucket in buckets] == [
        Decimal("10"),
        Decimal("20"),
    ]


def test_series_accepts_exactly_the_bucket_limit() -> None:
    table = normalized(PHASE5_SALES_CSV)
    series = build_series(
        table,
        table.rows,
        ["revenue"],
        "day",
        date(2024, 1, 1),
        date(2025, 5, 14),
        "net",
    )
    assert len(series[0].buckets) == 500


def test_undated_dataset_supports_full_metrics_but_not_series() -> None:
    mapping = {field: value for field, value in PHASE5_MAPPING.items() if field != "date"}
    table = normalized(
        b"order_id,revenue,quantity,unit_price\nU-1,10.00,1,10.00\nU-2,20.00,2,10.00\n",
        mapping,
    )
    response = response_for(table, metrics_request())
    values = {result.metric: result.value for result in response.metrics}

    assert response.anchor_date is None
    assert response.date_range is not None
    assert response.date_range.kind == "full"
    assert response.date_range.start is None
    assert response.date_range.end is None
    assert decimal_value(values["revenue"]) == Decimal("30")
    assert decimal_value(values["order_count"]) == Decimal("2")

    with pytest.raises(InvalidPeriodsError):
        response_for(table, metrics_request(granularity="month"))


def test_unparseable_dates_are_warned_and_excluded() -> None:
    table = normalized(
        b"order_id,order_date,revenue,quantity,unit_price\n"
        b"D-1,2026-01-01,10.00,1,10.00\n"
        b"D-2,not-a-date,20.00,2,20.00\n"
    )
    response = response_for(table, metrics_request(metrics=["revenue"]))
    values = {result.metric: result.value for result in response.metrics}

    assert decimal_value(values["revenue"]) == Decimal("10")
    warning_counts = {warning.code: warning.count for warning in response.warnings}
    assert warning_counts["UNPARSEABLE_DATE_VALUES"] == 1
    assert any("without a valid date" in line for line in response.assumptions)


def test_bounded_row_count_completes_within_a_sane_time() -> None:
    generated = [
        {
            "order_id": f"P-{index}",
            "order_date": f"2026-{index % 12 + 1:02d}-15",
            "revenue": str(index % 100 + 1),
            "quantity": "1",
            "unit_price": str(index % 100 + 1),
            "product": f"Product {index % 10}",
            "category": f"Category {index % 5}",
            "region": f"Region {index % 3}",
        }
        for index in range(10_000)
    ]
    table = pa.table({key: [row[key] for row in generated] for key in generated[0]})
    normalized_table = normalize_table(table, ConfirmedMapping(**PHASE5_MAPPING))

    started = perf_counter()
    response = response_for(
        normalized_table,
        metrics_request(group_by="category", granularity="month"),
    )
    elapsed = perf_counter() - started

    assert response.row_count == 10_000
    assert len(response.metrics) == 4
    assert response.groups is not None and len(response.groups) == 4
    assert response.series is not None and len(response.series) == 4
    assert elapsed < 10
