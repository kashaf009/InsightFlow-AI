"""Pure, deterministic cleaning transformations for Parquet tables.

This module deliberately stops at an in-memory preview boundary. It does not
write storage, mutate a dataset version, persist an approval, or delete an
outlier. Later API/run slices can use :func:`clean_table` to build a preview
and decide whether an explicit user approval is required.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, cast

import pyarrow as pa

from ..schemas.cleaning import (
    CleaningChangeSample,
    CleaningOperation,
    CleaningOperationSummary,
    CleaningPlan,
    CleaningPreviewSummary,
    FlagDuplicatesOperation,
    FlagOutliersOperation,
    MissingValuesOperation,
    NormalizeColumnNamesOperation,
    ParseDatesOperation,
    ParseNumbersOperation,
    QuarantinedRow,
    TrimWhitespaceOperation,
)

_NUMBER_PATTERN = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_MAX_DETAIL_ROW_NUMBERS = 100
_MAX_CHANGE_SAMPLES = 5

_OperationOutcome = tuple[
    set[int],
    int,
    list[QuarantinedRow],
    list[str],
    dict[str, Any],
    list[CleaningChangeSample],
]


class CleaningRuleError(ValueError):
    """A deterministic cleaning rule cannot be safely applied."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass
class _Row:
    source_row_number: int
    values: dict[str, Any]


@dataclass
class _State:
    column_names: list[str]
    rows: list[_Row]
    type_hints: dict[str, pa.DataType]


@dataclass(frozen=True)
class CleaningResult:
    """The transformed table plus its inspectable, JSON-safe preview summary."""

    table: pa.Table
    summary: CleaningPreviewSummary

    @property
    def requires_approval(self) -> bool:
        """Return whether any operation crosses the later apply gate."""

        return any(operation.requires_approval for operation in self.summary.operations)


def clean_table(
    table: pa.Table,
    plan: CleaningPlan,
    *,
    allow_key_column_fill: bool = False,
) -> CleaningResult:
    """Apply an ordered cleaning plan to an in-memory Arrow table.

    The input table is never mutated. Parse failures use the operation's
    explicit ``leave`` or ``quarantine`` policy, while missing-value filling in
    a declared key column is blocked unless a later approved apply path opts in
    through ``allow_key_column_fill``.
    """

    if not isinstance(table, pa.Table):
        raise TypeError("clean_table expects a pyarrow.Table")

    original_names = list(table.column_names)
    state = _State(
        column_names=original_names.copy(),
        rows=[_Row(index, dict(values)) for index, values in enumerate(table.to_pylist(), start=1)],
        type_hints={name: column.type for name, column in zip(table.column_names, table.columns)},
    )
    all_quarantined: list[QuarantinedRow] = []
    operation_summaries: list[CleaningOperationSummary] = []

    for operation in plan.operations:
        rows_before = len(state.rows)
        cells_before = rows_before * len(state.column_names)
        changed_rows, changed_cells, quarantined, labels, details, samples = _apply_operation(
            state,
            operation,
            key_columns=set(plan.key_columns),
            allow_key_column_fill=allow_key_column_fill,
        )
        all_quarantined.extend(quarantined)
        affected_rows = len(changed_rows | {row.source_row_number for row in quarantined})
        affected_cells = changed_cells
        row_percent = _percentage(affected_rows, rows_before)
        cell_percent = _percentage(affected_cells, cells_before)
        key_column_fill = isinstance(operation, MissingValuesOperation) and (
            operation.policy == "fill_constant"
            and any(column in plan.key_columns for column in operation.columns)
        )
        requires_approval = operation.operation not in {"flag_duplicates", "flag_outliers"} and (
            key_column_fill or bool(quarantined) or row_percent > 5 or cell_percent > 5
        )
        operation_summaries.append(
            CleaningOperationSummary(
                operation=operation.operation,
                parameters=_json_safe(cast(dict[str, Any], operation.model_dump(mode="python"))),
                rows_before=rows_before,
                rows_after=len(state.rows),
                affected_rows=affected_rows,
                affected_cells=affected_cells,
                affected_row_percent=row_percent,
                affected_cell_percent=cell_percent,
                quarantined_rows=len(quarantined),
                requires_approval=requires_approval,
                anomaly_labels=sorted(set(labels)),
                details=_json_safe(details),
                samples=samples,
            )
        )

    result_table = _build_table(state)
    summary = CleaningPreviewSummary(
        cleaning_version=plan.cleaning_version,
        row_count_before=table.num_rows,
        row_count_after=result_table.num_rows,
        column_names_before=original_names,
        column_names_after=state.column_names.copy(),
        operations=operation_summaries,
        quarantined_row_count=len(all_quarantined),
        quarantined_rows=all_quarantined,
    )
    return CleaningResult(table=result_table, summary=summary)


def _apply_operation(
    state: _State,
    operation: CleaningOperation,
    *,
    key_columns: set[str],
    allow_key_column_fill: bool,
) -> _OperationOutcome:
    if isinstance(operation, TrimWhitespaceOperation):
        return _trim_whitespace(state, operation)
    if isinstance(operation, NormalizeColumnNamesOperation):
        return _normalize_column_names(state, operation)
    if isinstance(operation, ParseDatesOperation):
        return _parse_dates(state, operation)
    if isinstance(operation, ParseNumbersOperation):
        return _parse_numbers(state, operation)
    if isinstance(operation, FlagDuplicatesOperation):
        return _flag_duplicates(state, operation)
    if isinstance(operation, FlagOutliersOperation):
        return _flag_outliers(state, operation)
    if isinstance(operation, MissingValuesOperation):
        return _missing_values(
            state,
            operation,
            key_columns=key_columns,
            allow_key_column_fill=allow_key_column_fill,
        )
    raise CleaningRuleError(
        "UNSUPPORTED_CLEANING_OPERATION", "The cleaning operation is not supported."
    )


def _trim_whitespace(state: _State, operation: TrimWhitespaceOperation) -> _OperationOutcome:
    columns = _selected_columns(state, operation.columns)
    changed_rows: set[int] = set()
    changed_cells = 0
    samples: list[CleaningChangeSample] = []
    for row in state.rows:
        for column in columns:
            value = row.values[column]
            if isinstance(value, str) and value.strip() != value:
                row.values[column] = value.strip()
                changed_rows.add(row.source_row_number)
                changed_cells += 1
                _add_sample(
                    samples,
                    source_row_number=row.source_row_number,
                    column=column,
                    before=value,
                    after=value.strip(),
                )
    return changed_rows, changed_cells, [], [], {"columns": columns}, samples


def _normalize_column_names(
    state: _State, operation: NormalizeColumnNamesOperation
) -> _OperationOutcome:
    del operation
    normalized = [
        _normalize_column_name(name, position)
        for position, name in enumerate(state.column_names, 1)
    ]
    if len(set(normalized)) != len(normalized):
        raise CleaningRuleError(
            "COLUMN_NAME_COLLISION",
            "Column-name normalization would create duplicate names.",
            {"normalized_names": normalized},
        )
    renamed = {old: new for old, new in zip(state.column_names, normalized) if old != new}
    samples: list[CleaningChangeSample] = []
    if renamed:
        for row in state.rows:
            row.values = {new: row.values[old] for old, new in zip(state.column_names, normalized)}
        state.type_hints = {
            new: state.type_hints[old] for old, new in zip(state.column_names, normalized)
        }
        state.column_names = normalized
        for old, new in renamed.items():
            _add_sample(samples, source_row_number=None, column=old, before=old, after=new)
    return set(), 0, [], [], {"renamed_columns": renamed}, samples


def _parse_dates(state: _State, operation: ParseDatesOperation) -> _OperationOutcome:
    _selected_columns(state, [operation.column])
    changed_rows: set[int] = set()
    quarantined: list[QuarantinedRow] = []
    remaining: list[_Row] = []
    changed_cells = 0
    failures = 0
    samples: list[CleaningChangeSample] = []
    for row in state.rows:
        value = row.values[operation.column]
        if _is_missing(value) or isinstance(value, (date, datetime)):
            remaining.append(row)
            continue
        parsed = _parse_date(value, operation.format)
        if parsed is None:
            failures += 1
            if operation.errors == "quarantine":
                quarantined.append(_quarantine(row, operation.operation, "date_parse_failed"))
                changed_cells += 1
                continue
            remaining.append(row)
            continue
        row.values[operation.column] = parsed
        state.type_hints[operation.column] = pa.timestamp("us")
        changed_rows.add(row.source_row_number)
        changed_cells += 1
        _add_sample(
            samples,
            source_row_number=row.source_row_number,
            column=operation.column,
            before=value,
            after=parsed,
        )
        remaining.append(row)
    state.rows = remaining
    labels = ["date_parse_failures_detected"] if failures else []
    return (
        changed_rows,
        changed_cells,
        quarantined,
        labels,
        {"column": operation.column, "parse_failure_count": failures},
        samples,
    )


def _parse_numbers(state: _State, operation: ParseNumbersOperation) -> _OperationOutcome:
    _selected_columns(state, [operation.column])
    changed_rows: set[int] = set()
    quarantined: list[QuarantinedRow] = []
    remaining: list[_Row] = []
    changed_cells = 0
    failures = 0
    samples: list[CleaningChangeSample] = []
    for row in state.rows:
        value = row.values[operation.column]
        if _is_missing(value):
            remaining.append(row)
            continue
        if _is_native_number(value):
            remaining.append(row)
            continue
        parsed = _parse_number(
            value,
            decimal_separator=operation.decimal_separator,
            thousands_separator=operation.thousands_separator,
        )
        if parsed is None:
            failures += 1
            if operation.errors == "quarantine":
                quarantined.append(_quarantine(row, operation.operation, "number_parse_failed"))
                changed_cells += 1
                continue
            remaining.append(row)
            continue
        row.values[operation.column] = parsed
        state.type_hints[operation.column] = pa.float64()
        changed_rows.add(row.source_row_number)
        changed_cells += 1
        _add_sample(
            samples,
            source_row_number=row.source_row_number,
            column=operation.column,
            before=value,
            after=parsed,
        )
        remaining.append(row)
    state.rows = remaining
    labels = ["number_parse_failures_detected"] if failures else []
    return (
        changed_rows,
        changed_cells,
        quarantined,
        labels,
        {"column": operation.column, "parse_failure_count": failures},
        samples,
    )


def _flag_duplicates(state: _State, operation: FlagDuplicatesOperation) -> _OperationOutcome:
    columns = _selected_columns(state, operation.columns)
    seen: set[tuple[tuple[str, str], ...]] = set()
    duplicate_row_numbers: list[int] = []
    duplicate_group_keys: set[tuple[tuple[str, str], ...]] = set()
    for row in state.rows:
        key = tuple(_stable_value(row.values[column]) for column in columns)
        if key in seen:
            duplicate_row_numbers.append(row.source_row_number)
            duplicate_group_keys.add(key)
        else:
            seen.add(key)
    labels = ["duplicate_rows_detected"] if duplicate_row_numbers else []
    return (
        set(duplicate_row_numbers),
        0,
        [],
        labels,
        {
            "columns": columns,
            "duplicate_row_count": len(duplicate_row_numbers),
            "duplicate_group_count": len(duplicate_group_keys),
            "duplicate_row_numbers": duplicate_row_numbers[:_MAX_DETAIL_ROW_NUMBERS],
        },
        [],
    )


def _flag_outliers(state: _State, operation: FlagOutliersOperation) -> _OperationOutcome:
    columns = _selected_columns(state, operation.columns)
    outlier_rows: set[int] = set()
    by_column: dict[str, dict[str, Any]] = {}
    for column in columns:
        numeric = [
            (row.source_row_number, float(row.values[column]))
            for row in state.rows
            if _is_native_number(row.values[column])
        ]
        if len(numeric) < 4:
            continue
        values = sorted(value for _row_number, value in numeric)
        first_quartile = _percentile(values, 25)
        third_quartile = _percentile(values, 75)
        spread = third_quartile - first_quartile
        if spread == 0:
            continue
        lower = first_quartile - operation.multiplier * spread
        upper = third_quartile + operation.multiplier * spread
        rows = [row_number for row_number, value in numeric if value < lower or value > upper]
        outlier_rows.update(rows)
        if rows:
            by_column[column] = {
                "count": len(rows),
                "row_numbers": rows[:_MAX_DETAIL_ROW_NUMBERS],
                "lower_bound": _finite(lower),
                "upper_bound": _finite(upper),
            }
    labels = ["outlier_values_detected"] if by_column else []
    return (
        outlier_rows,
        0,
        [],
        labels,
        {"columns": columns, "outliers_by_column": by_column, "rows_preserved": True},
        [],
    )


def _missing_values(
    state: _State,
    operation: MissingValuesOperation,
    *,
    key_columns: set[str],
    allow_key_column_fill: bool,
) -> _OperationOutcome:
    columns = _selected_columns(state, operation.columns)
    missing_counts = {
        column: sum(_is_missing(row.values[column]) for row in state.rows) for column in columns
    }
    missing_rows = [
        row for row in state.rows if any(_is_missing(row.values[column]) for column in columns)
    ]
    if operation.policy == "leave":
        return (
            set(),
            0,
            [],
            ["missing_values_detected"] if missing_rows else [],
            {"columns": columns, "missing_counts": missing_counts, "policy": operation.policy},
            [],
        )

    if operation.policy == "quarantine":
        quarantined = [
            _quarantine(row, operation.operation, "missing_value") for row in missing_rows
        ]
        state.rows = [row for row in state.rows if row not in missing_rows]
        return (
            {row.source_row_number for row in missing_rows},
            sum(missing_counts.values()),
            quarantined,
            ["missing_values_detected"] if missing_rows else [],
            {
                "columns": columns,
                "missing_counts": missing_counts,
                "policy": operation.policy,
                "quarantined_cells": sum(missing_counts.values()),
            },
            [],
        )

    if any(column in key_columns for column in columns) and not allow_key_column_fill:
        raise CleaningRuleError(
            "KEY_COLUMN_FILL_REQUIRES_APPROVAL",
            "Filling a key column requires an explicit approved cleaning rule.",
            {"columns": [column for column in columns if column in key_columns]},
        )
    if operation.fill_value is None:
        raise CleaningRuleError(
            "MISSING_FILL_VALUE",
            "A fill_constant operation must provide a fill value.",
        )
    for column in columns:
        if missing_counts[column] == 0:
            continue
        _ensure_fill_compatible(state, column, operation.fill_value)
    changed_rows: set[int] = set()
    changed_cells = 0
    samples: list[CleaningChangeSample] = []
    for row in state.rows:
        for column in columns:
            if _is_missing(row.values[column]):
                before = row.values[column]
                row.values[column] = operation.fill_value
                changed_rows.add(row.source_row_number)
                changed_cells += 1
                _add_sample(
                    samples,
                    source_row_number=row.source_row_number,
                    column=column,
                    before=before,
                    after=operation.fill_value,
                )
    return (
        changed_rows,
        changed_cells,
        [],
        ["missing_values_filled"] if changed_cells else [],
        {
            "columns": columns,
            "missing_counts": missing_counts,
            "policy": operation.policy,
            "fill_value": _json_safe(operation.fill_value),
        },
        samples,
    )


def _selected_columns(state: _State, columns: list[str] | None) -> list[str]:
    selected = state.column_names if columns is None else columns
    if len(selected) != len(set(selected)):
        raise CleaningRuleError(
            "DUPLICATE_CLEANING_COLUMNS",
            "A cleaning operation cannot name the same source column twice.",
            {"columns": selected},
        )
    missing = [column for column in selected if column not in state.column_names]
    if missing:
        raise CleaningRuleError(
            "CLEANING_COLUMN_NOT_FOUND",
            "The cleaning rule references a column that is not present.",
            {"columns": missing},
        )
    return selected.copy()


def _add_sample(
    samples: list[CleaningChangeSample],
    *,
    source_row_number: int | None,
    column: str,
    before: Any,
    after: Any,
) -> None:
    if len(samples) >= _MAX_CHANGE_SAMPLES:
        return
    samples.append(
        CleaningChangeSample(
            source_row_number=source_row_number,
            column=column,
            before=_json_safe(before),
            after=_json_safe(after),
        )
    )


def _quarantine(row: _Row, operation: str, reason: str) -> QuarantinedRow:
    return QuarantinedRow(
        source_row_number=row.source_row_number,
        operation=operation,
        reason=reason,
        values=_json_safe(row.values),
    )


def _parse_date(value: Any, format_string: str) -> date | datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.strptime(value.strip(), format_string)
    except (TypeError, ValueError):
        return None
    if any(token in format_string for token in ("%H", "%M", "%S", "%f", "%z", "%Z")):
        return parsed
    return parsed.date()


def _parse_number(
    value: Any, *, decimal_separator: str, thousands_separator: str | None
) -> float | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    decimal = re.escape(decimal_separator)
    if thousands_separator is None:
        pattern = rf"^[+-]?\d+(?:{decimal}\d+)?$"
    else:
        thousand = re.escape(thousands_separator)
        grouped = rf"[+-]?\d{{1,3}}(?:{thousand}\d{{3}})*(?:{decimal}\d+)?"
        plain = rf"[+-]?\d+(?:{decimal}\d+)?"
        pattern = rf"^(?:{grouped}|{plain})$"
    if re.fullmatch(pattern, text) is None:
        return None
    normalized = text
    if thousands_separator is not None:
        normalized = normalized.replace(thousands_separator, "")
    if decimal_separator != ".":
        normalized = normalized.replace(decimal_separator, ".")
    if _NUMBER_PATTERN.fullmatch(normalized) is None:
        return None
    try:
        number = Decimal(normalized)
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite():
        return None
    return float(number)


def _ensure_fill_compatible(state: _State, column: str, fill_value: Any) -> None:
    non_missing = [row.values[column] for row in state.rows if not _is_missing(row.values[column])]
    if not non_missing:
        return
    expected = _value_family(non_missing[0])
    if any(_value_family(value) != expected for value in non_missing):
        raise CleaningRuleError(
            "MIXED_COLUMN_FILL_REQUIRES_REVIEW",
            "The column contains mixed value types and cannot be filled safely.",
            {"column": column},
        )
    if _value_family(fill_value) != expected:
        raise CleaningRuleError(
            "MISSING_FILL_TYPE_MISMATCH",
            "The fill value does not match the existing column type.",
            {"column": column},
        )


def _value_family(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return "number"
    if isinstance(value, (date, datetime)):
        return "date"
    if isinstance(value, str):
        return "string"
    return type(value).__name__


def _build_table(state: _State) -> pa.Table:
    if state.rows:
        columns = {name: [row.values[name] for row in state.rows] for name in state.column_names}
        return pa.Table.from_pydict(columns)
    arrays = [
        pa.array([], type=state.type_hints.get(name, pa.string())) for name in state.column_names
    ]
    return pa.Table.from_arrays(arrays, names=state.column_names)


def _normalize_column_name(value: str, position: int) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip().casefold()
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")
    if not normalized:
        normalized = f"column_{position}"
    if normalized[0].isdigit():
        normalized = f"column_{normalized}"
    return normalized


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, float):
        return not math.isfinite(value)
    return False


def _is_native_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float, Decimal))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _stable_value(value: Any) -> tuple[str, str]:
    return (type(value).__name__, _json_safe(value).__repr__())


def _percentile(values: list[float], percentile: float) -> float:
    if len(values) == 1:
        return values[0]
    index = (len(values) - 1) * percentile / 100
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return values[lower]
    fraction = index - lower
    return values[lower] + (values[upper] - values[lower]) * fraction


def _finite(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("cleaning summary values must be finite")
    return round(value, 6)


def _percentage(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100, 4)


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value) if value.is_finite() else None
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)
