from __future__ import annotations

import json

import pyarrow as pa
import pytest
from app.schemas.cleaning import (
    CleaningPlan,
    MissingValuesOperation,
    ParseDatesOperation,
    ParseNumbersOperation,
)
from app.services.cleaning import CleaningRuleError, clean_table
from pydantic import ValidationError


def make_plan(**values: object) -> CleaningPlan:
    return CleaningPlan.model_validate(values)


def test_trim_and_normalize_are_ordered_and_report_changed_cells() -> None:
    table = pa.Table.from_pylist(
        [
            {" Order ID ": " A-1 ", "Net Sales ($)": " 12.50 "},
            {" Order ID ": "B-2", "Net Sales ($)": "13.00"},
        ]
    )
    result = clean_table(
        table,
        make_plan(
            operations=[
                {"operation": "trim_whitespace"},
                {"operation": "normalize_column_names"},
            ]
        ),
    )

    assert result.table.column_names == ["order_id", "net_sales"]
    assert result.table.to_pylist() == [
        {"order_id": "A-1", "net_sales": "12.50"},
        {"order_id": "B-2", "net_sales": "13.00"},
    ]
    assert result.summary.operations[0].affected_cells == 2
    assert result.summary.operations[0].affected_rows == 1
    assert result.summary.operations[1].details == {
        "renamed_columns": {" Order ID ": "order_id", "Net Sales ($)": "net_sales"}
    }


def test_preview_includes_bounded_before_after_samples() -> None:
    table = pa.Table.from_pylist(
        [
            {"name": f" item {index} ", "when": "2026-01-02", "amount": "1,234.50"}
            for index in range(7)
        ]
    )
    result = clean_table(
        table,
        make_plan(
            operations=[
                {"operation": "trim_whitespace", "columns": ["name"]},
                {"operation": "parse_dates", "column": "when", "format": "%Y-%m-%d"},
                {
                    "operation": "parse_numbers",
                    "column": "amount",
                    "thousands_separator": ",",
                },
            ]
        ),
    )

    trim, parse_dates, parse_numbers = result.summary.operations
    assert len(trim.samples) == 5
    assert trim.samples[0].model_dump() == {
        "source_row_number": 1,
        "column": "name",
        "before": " item 0 ",
        "after": "item 0",
    }
    assert parse_dates.samples[0].model_dump() == {
        "source_row_number": 1,
        "column": "when",
        "before": "2026-01-02",
        "after": "2026-01-02",
    }
    assert parse_numbers.samples[0].model_dump() == {
        "source_row_number": 1,
        "column": "amount",
        "before": "1,234.50",
        "after": 1234.5,
    }


def test_column_rename_samples_have_no_source_row() -> None:
    table = pa.Table.from_pylist([{"Net Sales ($)": "12.50"}])
    result = clean_table(
        table,
        make_plan(operations=[{"operation": "normalize_column_names"}]),
    )

    assert result.summary.operations[0].samples[0].model_dump() == {
        "source_row_number": None,
        "column": "Net Sales ($)",
        "before": "Net Sales ($)",
        "after": "net_sales",
    }


def test_explicit_date_and_number_parsing_quarantines_only_failed_rows() -> None:
    table = pa.Table.from_pylist(
        [
            {"when": "2026-01-02", "amount": "1,234.50"},
            {"when": "not-a-date", "amount": "20.00"},
            {"when": "2026-01-04", "amount": "not-a-number"},
        ]
    )
    result = clean_table(
        table,
        make_plan(
            operations=[
                {
                    "operation": "parse_dates",
                    "column": "when",
                    "format": "%Y-%m-%d",
                },
                {
                    "operation": "parse_numbers",
                    "column": "amount",
                    "thousands_separator": ",",
                },
            ]
        ),
    )

    assert result.table.num_rows == 1
    assert result.table.to_pylist()[0]["when"].isoformat() == "2026-01-02"
    assert result.table.to_pylist()[0]["amount"] == pytest.approx(1234.5)
    assert result.summary.quarantined_row_count == 2
    assert [(row.source_row_number, row.reason) for row in result.summary.quarantined_rows] == [
        (2, "date_parse_failed"),
        (3, "number_parse_failed"),
    ]
    assert result.summary.operations[0].requires_approval is True
    assert result.summary.operations[1].requires_approval is True


def test_missing_values_fill_is_explicit_and_key_columns_are_protected() -> None:
    table = pa.Table.from_pylist(
        [
            {"order_id": "A", "quantity": 2},
            {"order_id": "B", "quantity": None},
        ]
    )
    result = clean_table(
        table,
        make_plan(
            operations=[
                {
                    "operation": "missing_values",
                    "columns": ["quantity"],
                    "policy": "fill_constant",
                    "fill_value": 0,
                }
            ],
            key_columns=["order_id"],
        ),
    )

    assert result.table.to_pylist() == [
        {"order_id": "A", "quantity": 2},
        {"order_id": "B", "quantity": 0},
    ]
    assert result.summary.operations[0].affected_cells == 1
    assert result.summary.operations[0].requires_approval is True

    with pytest.raises(CleaningRuleError) as error:
        clean_table(
            table,
            make_plan(
                operations=[
                    {
                        "operation": "missing_values",
                        "columns": ["order_id"],
                        "policy": "fill_constant",
                        "fill_value": "unknown",
                    }
                ],
                key_columns=["order_id"],
            ),
        )
    assert error.value.code == "KEY_COLUMN_FILL_REQUIRES_APPROVAL"

    approved_preview = clean_table(
        table,
        make_plan(
            operations=[
                {
                    "operation": "missing_values",
                    "columns": ["order_id"],
                    "policy": "fill_constant",
                    "fill_value": "unknown",
                }
            ],
            key_columns=["order_id"],
        ),
        allow_key_column_fill=True,
    )
    assert approved_preview.summary.operations[0].requires_approval is True


def test_duplicates_and_outliers_are_flagged_without_row_deletion() -> None:
    table = pa.Table.from_pylist(
        [
            {"order_id": "A", "amount": 10.0},
            {"order_id": "A", "amount": 10.0},
            {"order_id": "B", "amount": 11.0},
            {"order_id": "C", "amount": 12.0},
            {"order_id": "D", "amount": 1000.0},
        ]
    )
    result = clean_table(
        table,
        make_plan(
            operations=[
                {"operation": "flag_duplicates", "columns": ["order_id", "amount"]},
                {"operation": "flag_outliers", "columns": ["amount"]},
            ]
        ),
    )

    assert result.table.to_pylist() == table.to_pylist()
    duplicate_details = result.summary.operations[0].details
    assert duplicate_details["duplicate_row_count"] == 1
    assert duplicate_details["duplicate_row_numbers"] == [2]
    outlier_details = result.summary.operations[1].details["outliers_by_column"]["amount"]
    assert outlier_details["count"] == 1
    assert outlier_details["row_numbers"] == [5]
    assert result.requires_approval is False


def test_preview_is_repeatable_json_safe_and_does_not_mutate_input() -> None:
    table = pa.Table.from_pylist(
        [{"name": "  Ada ", "value": "1,000"}, {"name": "Grace", "value": "2,000"}]
    )
    original = table.to_pylist()
    plan = make_plan(
        operations=[
            {"operation": "trim_whitespace"},
            {
                "operation": "parse_numbers",
                "column": "value",
                "thousands_separator": ",",
            },
        ]
    )

    first = clean_table(table, plan)
    second = clean_table(table, plan)

    assert table.to_pylist() == original
    assert first.table.to_pylist() == second.table.to_pylist()
    assert first.summary.model_dump(mode="json") == second.summary.model_dump(mode="json")
    json.dumps(first.summary.model_dump(mode="json"))


def test_invalid_rules_fail_before_unsafe_transformation() -> None:
    with pytest.raises(ValidationError):
        ParseDatesOperation(operation="parse_dates", column="when", format="")
    with pytest.raises(ValidationError):
        ParseNumbersOperation(
            operation="parse_numbers",
            column="amount",
            decimal_separator=",",
            thousands_separator=",",
        )
    with pytest.raises(ValidationError):
        MissingValuesOperation(
            operation="missing_values", columns=["amount"], policy="fill_constant"
        )

    table = pa.Table.from_pylist([{"amount": "1"}])
    with pytest.raises(CleaningRuleError) as error:
        clean_table(
            table,
            make_plan(
                operations=[
                    {
                        "operation": "parse_numbers",
                        "column": "missing",
                    }
                ]
            ),
        )
    assert error.value.code == "CLEANING_COLUMN_NOT_FOUND"
