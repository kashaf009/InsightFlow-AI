"""Deterministic KPI service tests with hand-calculated fixture answers."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from io import StringIO

import pyarrow as pa
from app.schemas.analytics import SUPPORTED_METRICS
from app.schemas.mapping import ConfirmedMapping
from app.services.analytics import NormalizedTable, evaluate_kpis, normalize_table, rows_in_range

from phase5_fixtures import (
    PHASE5_ALL_NEGATIVE_CSV,
    PHASE5_EXPECTED,
    PHASE5_EXPECTED_ALL_NEGATIVE,
    PHASE5_EXPECTED_MONTHLY_REVENUE,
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
