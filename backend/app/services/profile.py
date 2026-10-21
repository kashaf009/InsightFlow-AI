"""Deterministic quality profiling for immutable Parquet dataset artifacts.

The profiler intentionally infers types conservatively. CSV materialization
keeps values as text so the profiler is responsible for identifying numeric and
date-like columns without rewriting any source values. Every observation is
reported as a detected anomaly; the service never labels a value as a business
error or recommends an automatic cleaning action.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any, cast

import pyarrow as pa
import pyarrow.parquet as pq

from ..schemas.profiles import (
    AnomalyKind,
    CategoricalSummary,
    CategoricalValue,
    DatasetProfile,
    InferredType,
    NumericSummary,
    ProfileAnomaly,
    ProfileColumn,
)

_MAX_TOP_VALUES = 5
_MAX_ANOMALIES = 50
_MAX_COLUMN_ANOMALIES = 10
_NUMBER_PATTERN = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
)


def profile_parquet(content: bytes) -> DatasetProfile:
    """Profile one Parquet byte payload without modifying the source bytes."""

    table = pq.read_table(BytesIO(content))
    return profile_table(table)


def profile_table(table: pa.Table) -> DatasetProfile:
    """Return a stable profile for an in-memory Arrow table."""

    row_count = table.num_rows
    column_count = table.num_columns
    columns: list[ProfileColumn] = []
    anomalies: list[ProfileAnomaly] = []
    missing_value_count = 0
    duplicate_row_count = _duplicate_row_count(table)

    for position, (name, column) in enumerate(zip(table.column_names, table.columns), start=1):
        values = column.to_pylist()
        result = _profile_column(name, position, values, row_count)
        columns.append(result)
        missing_value_count += result.missing_count
        anomalies.extend(result.anomalies)

    total_cells = row_count * column_count
    missing_value_percent = _percentage(missing_value_count, total_cells)
    return DatasetProfile(
        row_count=row_count,
        column_count=column_count,
        missing_value_count=missing_value_count,
        missing_value_percent=missing_value_percent,
        duplicate_row_count=duplicate_row_count,
        columns=columns,
        anomalies=anomalies[:_MAX_ANOMALIES],
    )


def _profile_column(
    name: str,
    position: int,
    values: list[Any],
    row_count: int,
) -> ProfileColumn:
    missing_count = sum(_is_missing(value) for value in values)
    non_missing = [value for value in values if not _is_missing(value)]
    inferred_type, parsed_values, conversion_anomaly = _infer_type(non_missing)
    distinct_count = len({_stable_value(value) for value in non_missing})
    anomalies: list[ProfileAnomaly] = []

    if not non_missing and row_count > 0:
        anomalies.append(
            ProfileAnomaly(
                column=name,
                kind="empty_column",
                count=row_count,
                message="No non-empty values were detected in this column.",
            )
        )

    if conversion_anomaly is not None:
        anomalies.append(
            ProfileAnomaly(
                column=name,
                kind=conversion_anomaly[0],
                count=conversion_anomaly[1],
                message=conversion_anomaly[2],
            )
        )

    numeric_summary: NumericSummary | None = None
    categorical_summary: CategoricalSummary | None = None
    if inferred_type in {"integer", "number"} and parsed_values:
        numeric_values = [float(value) for value in parsed_values]
        numeric_summary = _numeric_summary(numeric_values)
        negative_count = sum(value < 0 for value in numeric_values)
        if negative_count:
            anomalies.append(
                ProfileAnomaly(
                    column=name,
                    kind="negative_values",
                    count=negative_count,
                    message="Negative numeric values were detected; review their meaning.",
                )
            )
        outlier_count = _iqr_outlier_count(numeric_values)
        if outlier_count:
            anomalies.append(
                ProfileAnomaly(
                    column=name,
                    kind="outlier_values",
                    count=outlier_count,
                    message="Values outside the interquartile range were detected for review.",
                )
            )
    elif inferred_type in {"boolean", "string"}:
        categorical_summary = _categorical_summary(non_missing)

    return ProfileColumn(
        name=name,
        position=position,
        inferred_type=inferred_type,
        non_null_count=len(non_missing),
        missing_count=missing_count,
        missing_percent=_percentage(missing_count, row_count),
        distinct_count=distinct_count,
        numeric_summary=numeric_summary,
        categorical_summary=categorical_summary,
        anomalies=anomalies[:_MAX_COLUMN_ANOMALIES],
    )


def _infer_type(
    values: list[Any],
) -> tuple[InferredType, list[Any], tuple[AnomalyKind, int, str] | None]:
    if not values:
        return "empty", [], None

    if all(isinstance(value, bool) for value in values):
        return "boolean", values, None

    if all(isinstance(value, int) and not isinstance(value, bool) for value in values):
        return "integer", values, None

    if all(_is_number(value) for value in values):
        parsed = [value for value in (_number_value(item) for item in values) if value is not None]
        if all(float(item).is_integer() for item in parsed):
            return cast(InferredType, "integer"), parsed, None
        return cast(InferredType, "number"), parsed, None

    numeric_values = [_number_value(value) for value in values]
    numeric_count = sum(value is not None for value in numeric_values)
    if numeric_count == len(values):
        parsed = [value for value in numeric_values if value is not None]
        if all(float(item).is_integer() for item in parsed):
            return "integer", parsed, None
        return "number", parsed, None

    date_values = [_date_value(value) for value in values]
    date_count = sum(value is not None for value in date_values)
    if date_count == len(values):
        return "date", [value for value in date_values if value is not None], None

    if numeric_count >= max(1, math.ceil(len(values) / 2)) and numeric_count < len(values):
        return (
            cast(InferredType, "string"),
            [],
            (
                cast(AnomalyKind, "number_conversion_failure"),
                len(values) - numeric_count,
                "Some values resemble numbers but could not be converted consistently.",
            ),
        )

    if date_count >= max(1, math.ceil(len(values) / 2)) and date_count < len(values):
        return (
            cast(InferredType, "string"),
            [],
            (
                cast(AnomalyKind, "date_conversion_failure"),
                len(values) - date_count,
                "Some values resemble dates but could not be converted consistently.",
            ),
        )

    return cast(InferredType, "string"), [], None


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, float):
        return math.isnan(value) or math.isinf(value)
    return False


def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float, Decimal)):
        return math.isfinite(float(value))
    if not isinstance(value, str):
        return False
    return bool(_NUMBER_PATTERN.fullmatch(value.strip()))


def _number_value(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str) and _NUMBER_PATTERN.fullmatch(value.strip()):
        try:
            number = float(Decimal(value.strip()))
        except (InvalidOperation, ValueError, OverflowError):
            return None
        return number if math.isfinite(number) else None
    return None


def _date_value(value: Any) -> date | datetime | None:
    if isinstance(value, (date, datetime)):
        return value
    if not isinstance(value, str):
        return None

    candidate = value.strip()
    if not candidate:
        return None
    try:
        return datetime.fromisoformat(candidate.replace("Z", "+00:00"))
    except ValueError:
        pass
    for date_format in _DATE_FORMATS:
        try:
            return datetime.strptime(candidate, date_format)
        except ValueError:
            continue
    return None


def _stable_value(value: Any) -> tuple[str, str]:
    """Create a hashable, type-aware representation for distinct counts."""

    if isinstance(value, (date, datetime)):
        return (type(value).__name__, value.isoformat())
    return (type(value).__name__, str(value).strip() if isinstance(value, str) else repr(value))


def _percentage(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100, 4)


def _numeric_summary(values: list[float]) -> NumericSummary:
    ordered = sorted(values)
    return NumericSummary(
        minimum=_finite(ordered[0]),
        maximum=_finite(ordered[-1]),
        mean=_finite(sum(ordered) / len(ordered)),
        median=_finite(_percentile(ordered, 50)),
        p25=_finite(_percentile(ordered, 25)),
        p75=_finite(_percentile(ordered, 75)),
    )


def _percentile(ordered: list[float], percentile: float) -> float:
    if len(ordered) == 1:
        return ordered[0]
    index = (len(ordered) - 1) * (percentile / 100)
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    fraction = index - lower
    return ordered[lower] + ((ordered[upper] - ordered[lower]) * fraction)


def _finite(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("profile statistics must be finite")
    return round(value, 6)


def _categorical_summary(values: list[Any]) -> CategoricalSummary:
    normalized = [_display_value(value) for value in values]
    counts = Counter(normalized)
    top_values = [
        CategoricalValue(value=value, count=count)
        for value, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[
            :_MAX_TOP_VALUES
        ]
    ]
    return CategoricalSummary(distinct_count=len(counts), top_values=top_values)


def _display_value(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return str(_finite(value))
    return str(value).strip() if isinstance(value, str) else str(value)


def _iqr_outlier_count(values: list[float]) -> int:
    if len(values) < 4:
        return 0
    first_quartile = _percentile(sorted(values), 25)
    third_quartile = _percentile(sorted(values), 75)
    spread = third_quartile - first_quartile
    if spread == 0:
        return 0
    lower = first_quartile - (1.5 * spread)
    upper = third_quartile + (1.5 * spread)
    return sum(value < lower or value > upper for value in values)


def _duplicate_row_count(table: pa.Table) -> int:
    if table.num_rows < 2 or table.num_columns == 0:
        return 0
    seen: set[tuple[tuple[str, str], ...]] = set()
    duplicates = 0
    for row in table.to_pylist():
        key = tuple(_stable_value(row[name]) for name in table.column_names)
        if key in seen:
            duplicates += 1
        else:
            seen.add(key)
    return duplicates
