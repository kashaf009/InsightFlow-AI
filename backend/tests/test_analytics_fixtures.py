"""Independent checks for the hand-calculated Phase 5 fixtures.

These tests deliberately avoid the analytics service. They parse the fixture CSVs
with the standard library and plain ``Decimal`` arithmetic, then compare the result
with the expected constants. A wrong hand calculation fails here before it can be
baked into the KPI implementation.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from io import StringIO

from phase5_fixtures import (
    PHASE5_ALL_NEGATIVE_CSV,
    PHASE5_EXPECTED,
    PHASE5_EXPECTED_ALL_NEGATIVE,
    PHASE5_EXPECTED_CATEGORY_REVENUE,
    PHASE5_EXPECTED_COMPARISON,
    PHASE5_EXPECTED_GROUP_SHIFT,
    PHASE5_EXPECTED_MONTHLY_REVENUE,
    PHASE5_GROUP_SHIFT_CSV,
    PHASE5_SALES_CSV,
)

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def rows(content: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(StringIO(content.decode("utf-8"))))


def number(value: str) -> Decimal | None:
    stripped = value.strip()
    if not stripped:
        return None
    try:
        return Decimal(stripped.replace(",", ""))
    except ArithmeticError:
        return None


def test_sales_fixture_totals_are_independently_reproducible() -> None:
    parsed = rows(PHASE5_SALES_CSV)
    revenues = [number(row["revenue"]) for row in parsed]
    quantities = [number(row["quantity"]) for row in parsed]

    revenue = sum((value for value in revenues if value is not None), Decimal("0"))
    units = sum((value for value in quantities if value is not None), Decimal("0"))
    orders = {row["order_id"] for row in parsed if row["order_id"].strip()}
    average_order_value = money(revenue / len(orders))

    assert len(parsed) == PHASE5_EXPECTED["row_count"]
    assert money(revenue) == PHASE5_EXPECTED["revenue"]
    assert money(units) == PHASE5_EXPECTED["units_sold"]
    assert len(orders) == PHASE5_EXPECTED["order_count"]
    assert average_order_value == PHASE5_EXPECTED["average_order_value"]

    assert (
        sum(1 for value in revenues if value is not None and value < 0)
        == (PHASE5_EXPECTED["negative_revenue_rows"])
    )
    assert (
        sum(1 for value in quantities if value is not None and value < 0)
        == (PHASE5_EXPECTED["negative_quantity_rows"])
    )
    assert sum(1 for value in revenues if value == 0) == PHASE5_EXPECTED["zero_revenue_rows"]
    assert (
        sum(1 for row in parsed if not row["revenue"].strip())
        == (PHASE5_EXPECTED["missing_revenue_values"])
    )
    assert (
        sum(1 for row in parsed if row["revenue"].strip() and number(row["revenue"]) is None)
        == PHASE5_EXPECTED["unparseable_revenue_values"]
    )
    assert (
        sum(1 for row in parsed if not row["quantity"].strip())
        == (PHASE5_EXPECTED["missing_quantity_values"])
    )
    assert (
        sum(1 for row in parsed if not row["order_id"].strip())
        == (PHASE5_EXPECTED["missing_order_id_values"])
    )
    assert min(row["order_date"] for row in parsed) == PHASE5_EXPECTED["first_date"]
    assert max(row["order_date"] for row in parsed) == PHASE5_EXPECTED["anchor_date"]


def test_sales_fixture_month_and_category_sums() -> None:
    parsed = rows(PHASE5_SALES_CSV)
    by_month: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for row in parsed:
        value = number(row["revenue"])
        if value is None:
            continue
        by_month[row["order_date"][:7]] += value
        by_category[row["category"]] += value

    assert {key: money(value) for key, value in by_month.items()} == (
        PHASE5_EXPECTED_MONTHLY_REVENUE
    )
    assert {key: money(value) for key, value in by_category.items()} == (
        PHASE5_EXPECTED_CATEGORY_REVENUE
    )


def test_sales_fixture_comparison_and_contribution() -> None:
    parsed = rows(PHASE5_SALES_CSV)
    expected = PHASE5_EXPECTED_COMPARISON
    period_a = {"start": "2026-01-01", "end": "2026-03-31"}
    period_b = {"start": "2026-04-01", "end": "2026-05-31"}

    def in_period(row: dict[str, str], period: dict[str, str]) -> bool:
        return period["start"] <= row["order_date"] <= period["end"]

    def total(period: dict[str, str]) -> Decimal:
        return sum(
            (
                value
                for row in parsed
                if in_period(row, period) and (value := number(row["revenue"])) is not None
            ),
            Decimal("0"),
        )

    total_a = total(period_a)
    total_b = total(period_b)
    delta = total_b - total_a

    assert money(total_a) == expected["period_a_revenue"]
    assert money(total_b) == expected["period_b_revenue"]
    assert money(delta) == expected["delta"]
    assert money(delta / total_a * 100) == expected["change_percent"]

    for category, group_expected in expected["groups"].items():
        value_a = sum(
            (
                value
                for row in parsed
                if row["category"] == category
                and in_period(row, period_a)
                and (value := number(row["revenue"])) is not None
            ),
            Decimal("0"),
        )
        value_b = sum(
            (
                value
                for row in parsed
                if row["category"] == category
                and in_period(row, period_b)
                and (value := number(row["revenue"])) is not None
            ),
            Decimal("0"),
        )
        group_delta = value_b - value_a
        assert money(value_a) == group_expected["period_a"]
        assert money(value_b) == group_expected["period_b"]
        assert money(group_delta) == group_expected["delta"]
        assert money(group_delta / delta * 100) == group_expected["contribution_percent"]
        status = "new" if value_a == 0 else "vanished" if value_b == 0 else "existing"
        assert status == group_expected["status"]


def test_group_shift_fixture_comparison() -> None:
    parsed = rows(PHASE5_GROUP_SHIFT_CSV)
    expected = PHASE5_EXPECTED_GROUP_SHIFT

    def total(month: str) -> Decimal:
        return sum(
            (
                value
                for row in parsed
                if row["order_date"].startswith(month)
                and (value := number(row["revenue"])) is not None
            ),
            Decimal("0"),
        )

    total_a = total("2026-01")
    total_b = total("2026-02")
    delta = total_b - total_a
    assert money(total_a) == expected["period_a_revenue"]
    assert money(total_b) == expected["period_b_revenue"]
    assert money(delta) == expected["delta"]
    assert money(delta / total_a * 100) == expected["change_percent"]

    for category, group_expected in expected["groups"].items():
        value_a = sum(
            (
                value
                for row in parsed
                if row["category"] == category
                and row["order_date"].startswith("2026-01")
                and (value := number(row["revenue"])) is not None
            ),
            Decimal("0"),
        )
        value_b = sum(
            (
                value
                for row in parsed
                if row["category"] == category
                and row["order_date"].startswith("2026-02")
                and (value := number(row["revenue"])) is not None
            ),
            Decimal("0"),
        )
        group_delta = value_b - value_a
        assert money(group_delta) == group_expected["delta"]
        assert money(group_delta / delta * 100) == group_expected["contribution_percent"]
        status = "new" if value_a == 0 else "vanished" if value_b == 0 else "existing"
        assert status == group_expected["status"]


def test_all_negative_fixture_supports_both_returns_policies() -> None:
    parsed = rows(PHASE5_ALL_NEGATIVE_CSV)
    expected = PHASE5_EXPECTED_ALL_NEGATIVE
    revenues = [number(row["revenue"]) for row in parsed]
    quantities = [number(row["quantity"]) for row in parsed]
    assert all(value is not None and value < 0 for value in revenues)
    assert all(value is not None and value < 0 for value in quantities)

    net_revenue = sum((value for value in revenues if value is not None), Decimal("0"))
    net_units = sum((value for value in quantities if value is not None), Decimal("0"))
    orders = {row["order_id"] for row in parsed}
    assert money(net_revenue) == expected["net_revenue"]
    assert money(net_units) == expected["net_units"]
    assert len(orders) == expected["order_count"]
    assert money(net_revenue / len(orders)) == expected["average_order_value"]

    assert expected["excluded_revenue"] == Decimal("0.00")
    assert expected["excluded_units"] == Decimal("0.00")
    assert expected["excluded_order_count"] == 0
    assert expected["excluded_rows"] == len(parsed)
