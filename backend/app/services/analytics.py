"""Deterministic sales KPI calculations over immutable dataset artifacts.

The service implements ``docs/KPI_DEFINITIONS.md`` version 1.0. It parses source
values into calendar dates and ``Decimal`` numbers once, keeps every metric
calculation deterministic, and reports missing or unparseable data instead of
inventing values. It never mutates the source table.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal, cast

import pyarrow as pa

from ..schemas.analytics import (
    SUPPORTED_METRICS,
    MetricName,
    MetricResult,
    MetricUnit,
    MetricWarning,
    ReturnsPolicy,
)
from ..schemas.mapping import ConfirmedMapping

METRIC_VERSION = "1.0"

CANONICAL_FIELDS: tuple[str, ...] = (
    "date",
    "revenue",
    "quantity",
    "unit_price",
    "order_id",
    "product",
    "category",
    "region",
)
DIMENSION_FIELDS: tuple[str, ...] = ("category", "product", "region")

_METRIC_UNITS: dict[MetricName, MetricUnit] = {
    "revenue": "currency",
    "units_sold": "units",
    "order_count": "orders",
    "average_order_value": "currency_per_order",
}
_METRIC_LABELS: dict[MetricName, str] = {
    "revenue": "Revenue",
    "units_sold": "Units sold",
    "order_count": "Order count",
    "average_order_value": "Average order value",
}

_CENT = Decimal("0.01")
_NUMBER_PATTERN = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_GROUPED_NUMBER_PATTERN = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
_ACCOUNTING_NEGATIVE_PATTERN = re.compile(r"^\((.+)\)$")
_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y")
_CURRENCY_SYMBOLS = ("R$", "US$", "$", "€", "£", "¥", "₹", "₩", "₦", "₽")

CellStatus = Literal["ok", "missing", "unparseable"]
RevenueBasis = Literal["revenue", "quantity_price"]


@dataclass(frozen=True)
class NormalizedRow:
    """One source row after deterministic coercion; values are never rewritten."""

    date: date | None
    date_status: CellStatus
    revenue: Decimal | None
    revenue_status: CellStatus
    quantity: Decimal | None
    quantity_status: CellStatus
    unit_price: Decimal | None
    unit_price_status: CellStatus
    order_id: str | None
    order_status: CellStatus
    dimensions: dict[str, str | None]


@dataclass
class NormalizedTable:
    """A parsed immutable version plus its confirmed field availability."""

    rows: list[NormalizedRow]
    mapping: ConfirmedMapping
    fields: dict[str, bool]
    first_date: date | None
    anchor_date: date | None
    currency_tokens: tuple[str, ...]
    currency_status: Literal["unspecified", "single", "mixed"]


@dataclass(frozen=True)
class KpiEvaluation:
    """Metric values plus the evidence needed to interpret them."""

    metrics: list[MetricResult]
    warnings: list[MetricWarning]
    assumptions: list[str]
    missing_fields: list[str]


def normalize_table(table: pa.Table, mapping: ConfirmedMapping) -> NormalizedTable:
    """Coerce a Parquet table into deterministic rows without changing the table."""

    columns: dict[str, list[Any]] = {
        name: column.to_pylist() for name, column in zip(table.column_names, table.columns)
    }
    fields = {
        field: bool(getattr(mapping, field)) and getattr(mapping, field) in columns
        for field in CANONICAL_FIELDS
    }
    rows: list[NormalizedRow] = []
    currency_tokens: set[str] = set()

    def cell(field: str, index: int) -> Any:
        column_name = getattr(mapping, field)
        if not fields[field] or not column_name:
            return None
        return columns[column_name][index]

    for index in range(table.num_rows):
        parsed_date, date_status = (
            _parse_date_cell(cell("date", index)) if fields["date"] else (None, "missing")
        )
        revenue, revenue_status, revenue_token = (
            _parse_number_cell(cell("revenue", index))
            if fields["revenue"]
            else (None, "missing", None)
        )
        quantity, quantity_status, _quantity_token = (
            _parse_number_cell(cell("quantity", index))
            if fields["quantity"]
            else (None, "missing", None)
        )
        unit_price, unit_price_status, price_token = (
            _parse_number_cell(cell("unit_price", index))
            if fields["unit_price"]
            else (None, "missing", None)
        )
        order_id, order_status = (
            _parse_text_cell(cell("order_id", index)) if fields["order_id"] else (None, "missing")
        )
        dimensions = {
            field: (_parse_text_cell(cell(field, index))[0] if fields[field] else None)
            for field in DIMENSION_FIELDS
        }
        if revenue_token is not None:
            currency_tokens.add(revenue_token)
        elif price_token is not None:
            currency_tokens.add(price_token)
        rows.append(
            NormalizedRow(
                date=parsed_date,
                date_status=date_status,
                revenue=revenue,
                revenue_status=revenue_status,
                quantity=quantity,
                quantity_status=quantity_status,
                unit_price=unit_price,
                unit_price_status=unit_price_status,
                order_id=order_id,
                order_status=order_status,
                dimensions=dimensions,
            )
        )

    valid_dates = [row.date for row in rows if row.date is not None]
    tokens = tuple(sorted(currency_tokens))
    return NormalizedTable(
        rows=rows,
        mapping=mapping,
        fields=fields,
        first_date=min(valid_dates) if valid_dates else None,
        anchor_date=max(valid_dates) if valid_dates else None,
        currency_tokens=tokens,
        currency_status=(
            "unspecified" if not tokens else "single" if len(tokens) == 1 else "mixed"
        ),
    )


def rows_in_range(
    rows: list[NormalizedRow],
    start: date | None,
    end: date | None,
) -> list[NormalizedRow]:
    """Return rows with a parsed date inside the inclusive range."""

    return [
        row
        for row in rows
        if row.date is not None
        and (start is None or row.date >= start)
        and (end is None or row.date <= end)
    ]


def evaluate_kpis(
    table: NormalizedTable,
    rows: list[NormalizedRow],
    metrics: list[MetricName],
    returns_policy: ReturnsPolicy,
) -> KpiEvaluation:
    """Compute the requested KPIs for an already-selected set of rows."""

    applied_rows, excluded_count = _apply_returns_policy(table, rows, returns_policy)
    basis = _revenue_basis(table)
    revenue_values = _revenue_values(basis, applied_rows)
    quantity_values = [row.quantity for row in applied_rows if row.quantity is not None]
    order_ids = {row.order_id for row in applied_rows if row.order_id is not None}

    revenue_reason = _revenue_unavailable_reason(table, basis, applied_rows, revenue_values)
    quantity_reason = _quantity_unavailable_reason(table, applied_rows, quantity_values)
    order_reason = (
        None
        if table.fields["order_id"]
        else ("MISSING_FIELDS", "Order count requires a mapped order ID column.")
    )

    revenue_value = _money(sum(revenue_values, Decimal("0"))) if revenue_reason is None else None
    units_value = _money(sum(quantity_values, Decimal("0"))) if quantity_reason is None else None
    order_value = len(order_ids) if order_reason is None else None

    results: list[MetricResult] = []
    for metric in metrics:
        results.append(
            _metric_result(
                metric,
                revenue_value=revenue_value,
                units_value=units_value,
                order_value=order_value,
                revenue_reason=revenue_reason,
                quantity_reason=quantity_reason,
                order_reason=order_reason,
            )
        )

    return KpiEvaluation(
        metrics=results,
        warnings=_build_warnings(
            table,
            rows,
            returns_policy,
            excluded_count,
        ),
        assumptions=_build_assumptions(table, basis, returns_policy, metrics, excluded_count),
        missing_fields=_missing_fields(table, metrics, basis),
    )


def _metric_result(
    metric: MetricName,
    *,
    revenue_value: Decimal | None,
    units_value: Decimal | None,
    order_value: int | None,
    revenue_reason: tuple[str, str] | None,
    quantity_reason: tuple[str, str] | None,
    order_reason: tuple[str, str] | None,
) -> MetricResult:
    unit = _METRIC_UNITS[metric]
    reason: tuple[str, str] | None = None
    value: Decimal | int | None = None

    if metric == "revenue":
        value = revenue_value
        reason = revenue_reason
    elif metric == "units_sold":
        value = units_value
        reason = quantity_reason
    elif metric == "order_count":
        value = order_value
        reason = order_reason
    else:
        if revenue_reason is not None:
            reason = revenue_reason
        elif order_reason is not None:
            reason = order_reason
        elif order_value == 0:
            reason = (
                "ZERO_ORDERS",
                "Average order value is undefined because the period has no orders.",
            )
        else:
            assert revenue_value is not None and order_value is not None
            value = _money(revenue_value / Decimal(order_value))

    if reason is not None:
        return MetricResult(
            metric=metric,
            value=None,
            unit=unit,
            available=False,
            reason_code=cast(Any, reason[0]),
            reason=reason[1],
        )
    if isinstance(value, Decimal):
        numeric: float | None = float(value)
    elif isinstance(value, int):
        numeric = float(value)
    else:
        numeric = None
    return MetricResult(
        metric=metric,
        value=numeric,
        unit=unit,
        available=numeric is not None,
        reason_code=None,
        reason=None,
    )


def _revenue_basis(table: NormalizedTable) -> RevenueBasis | None:
    if table.fields["revenue"]:
        return "revenue"
    if table.fields["quantity"] and table.fields["unit_price"]:
        return "quantity_price"
    return None


def _revenue_values(
    basis: RevenueBasis | None,
    rows: list[NormalizedRow],
) -> list[Decimal]:
    if basis == "revenue":
        return [row.revenue for row in rows if row.revenue is not None]
    if basis == "quantity_price":
        return [
            row.quantity * row.unit_price
            for row in rows
            if row.quantity is not None and row.unit_price is not None
        ]
    return []


def _revenue_unavailable_reason(
    table: NormalizedTable,
    basis: RevenueBasis | None,
    rows: list[NormalizedRow],
    values: list[Decimal],
) -> tuple[str, str] | None:
    if basis is None:
        return (
            "MISSING_FIELDS",
            "Revenue requires a mapped revenue column, or both quantity and unit price.",
        )
    if table.currency_status == "mixed":
        return (
            "MIXED_CURRENCY",
            "Revenue is unavailable because the revenue values use more than one currency.",
        )
    if rows and not values:
        return (
            "INVALID_VALUES",
            "No usable revenue values were found in the selected rows.",
        )
    return None


def _quantity_unavailable_reason(
    table: NormalizedTable,
    rows: list[NormalizedRow],
    values: list[Decimal | None],
) -> tuple[str, str] | None:
    if not table.fields["quantity"]:
        return ("MISSING_FIELDS", "Units sold requires a mapped quantity column.")
    if rows and not values:
        return (
            "INVALID_VALUES",
            "No usable quantity values were found in the selected rows.",
        )
    return None


def _apply_returns_policy(
    table: NormalizedTable,
    rows: list[NormalizedRow],
    returns_policy: ReturnsPolicy,
) -> tuple[list[NormalizedRow], int]:
    if returns_policy != "exclude":
        return list(rows), 0
    basis = _revenue_basis(table)
    if basis == "revenue":
        applied = [row for row in rows if row.revenue is None or row.revenue >= 0]
    elif basis == "quantity_price":
        applied = [row for row in rows if row.quantity is None or row.quantity >= 0]
    else:
        applied = list(rows)
    return applied, len(rows) - len(applied)


def _build_warnings(
    table: NormalizedTable,
    rows: list[NormalizedRow],
    returns_policy: ReturnsPolicy,
    excluded_count: int,
) -> list[MetricWarning]:
    warnings: list[MetricWarning] = []
    if returns_policy == "net":
        negative_revenue = sum(1 for row in rows if row.revenue is not None and row.revenue < 0)
        if negative_revenue:
            warnings.append(
                MetricWarning(
                    code="NEGATIVE_REVENUE_INCLUDED",
                    count=negative_revenue,
                    message="Negative revenue rows are included in the net totals.",
                )
            )
        negative_quantity = sum(1 for row in rows if row.quantity is not None and row.quantity < 0)
        if negative_quantity:
            warnings.append(
                MetricWarning(
                    code="NEGATIVE_QUANTITY_INCLUDED",
                    count=negative_quantity,
                    message="Negative quantity rows are included in the net totals.",
                )
            )
    elif excluded_count:
        warnings.append(
            MetricWarning(
                code="NEGATIVE_ROWS_EXCLUDED",
                count=excluded_count,
                message="Rows with negative values were excluded by the returns policy.",
            )
        )

    zero_revenue = sum(1 for row in rows if row.revenue == 0)
    if zero_revenue:
        warnings.append(
            MetricWarning(
                code="ZERO_REVENUE_ROWS",
                count=zero_revenue,
                message="Rows with zero revenue are included.",
            )
        )

    warnings.extend(
        _cell_warnings(
            rows,
            table,
            field="revenue",
            status_attr="revenue_status",
            label="revenue",
        )
    )
    warnings.extend(
        _cell_warnings(
            rows,
            table,
            field="quantity",
            status_attr="quantity_status",
            label="quantity",
        )
    )
    warnings.extend(
        _cell_warnings(
            rows,
            table,
            field="unit_price",
            status_attr="unit_price_status",
            label="unit price",
        )
    )
    warnings.extend(
        _cell_warnings(
            rows,
            table,
            field="order_id",
            status_attr="order_status",
            label="order ID",
        )
    )
    warnings.extend(
        _cell_warnings(
            rows,
            table,
            field="date",
            status_attr="date_status",
            label="date",
        )
    )
    if table.currency_status == "mixed":
        warnings.append(
            MetricWarning(
                code="MIXED_CURRENCY",
                count=len(table.currency_tokens),
                message=(
                    "More than one currency was detected; revenue and average order value "
                    "are unavailable."
                ),
            )
        )
    return warnings[:20]


def _cell_warnings(
    rows: list[NormalizedRow],
    table: NormalizedTable,
    *,
    field: str,
    status_attr: str,
    label: str,
) -> list[MetricWarning]:
    if not table.fields[field]:
        return []
    missing = sum(1 for row in rows if getattr(row, status_attr) == "missing")
    unparseable = sum(1 for row in rows if getattr(row, status_attr) == "unparseable")
    warnings: list[MetricWarning] = []
    if missing:
        warnings.append(
            MetricWarning(
                code=f"MISSING_{field.upper()}_VALUES",
                count=missing,
                message=f"Rows with an empty {label} value are excluded from the affected metric.",
            )
        )
    if unparseable:
        warnings.append(
            MetricWarning(
                code=f"UNPARSEABLE_{field.upper()}_VALUES",
                count=unparseable,
                message=(
                    f"Rows with an unparseable {label} value are excluded from the affected metric."
                ),
            )
        )
    return warnings


def _build_assumptions(
    table: NormalizedTable,
    basis: RevenueBasis | None,
    returns_policy: ReturnsPolicy,
    metrics: list[MetricName],
    excluded_count: int,
) -> list[str]:
    assumptions = [
        f"Metrics use version {METRIC_VERSION} of the documented KPI definitions.",
        (
            "Returns policy is net: negative revenue and negative quantity rows are included."
            if returns_policy == "net"
            else (
                f"Returns policy is exclude: {excluded_count} negative row(s) were "
                "removed from every metric."
            )
        ),
        (
            "Revenue is calculated from the mapped revenue column."
            if basis == "revenue"
            else (
                "Revenue is calculated from quantity multiplied by unit price because "
                "no revenue column is mapped."
                if basis == "quantity_price"
                else "Revenue is unavailable because no revenue or quantity/price "
                "fields are mapped."
            )
        ),
        "Duplicate rows are preserved; de-duplication is a cleaning operation with "
        "its own audit trail.",
        "Empty or unparseable values are excluded from the affected metric and "
        "counted in warnings.",
        "Dates are parsed in the fixed order documented in docs/KPI_DEFINITIONS.md.",
    ]
    if table.currency_status == "single":
        assumptions.append(
            f"One currency token was detected: {table.currency_tokens[0]}. "
            "No conversion is applied."
        )
    elif table.currency_status == "mixed":
        assumptions.append(
            "More than one currency token was detected; revenue totals are blocked "
            "until the currency is resolved."
        )
    else:
        assumptions.append(
            "No currency token was detected; values are treated as one unspecified currency."
        )
    if any(metric in {"order_count", "average_order_value"} for metric in metrics):
        assumptions.append(
            "Cancelled orders cannot be detected because the confirmed mapping has no status field."
        )
    return assumptions


def _missing_fields(
    table: NormalizedTable,
    metrics: list[MetricName],
    basis: RevenueBasis | None,
) -> list[str]:
    missing: set[str] = set()
    needs_revenue = any(metric in {"revenue", "average_order_value"} for metric in metrics)
    if needs_revenue and basis is None:
        missing.add("revenue")
        if not table.fields["quantity"]:
            missing.add("quantity")
        if not table.fields["unit_price"]:
            missing.add("unit_price")
    if "units_sold" in metrics and not table.fields["quantity"]:
        missing.add("quantity")
    if any(metric in {"order_count", "average_order_value"} for metric in metrics):
        if not table.fields["order_id"]:
            missing.add("order_id")
    return [field for field in CANONICAL_FIELDS if field in missing]


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _parse_number_cell(value: Any) -> tuple[Decimal | None, CellStatus, str | None]:
    if value is None:
        return None, "missing", None
    if isinstance(value, bool):
        return None, "unparseable", None
    if isinstance(value, int):
        return Decimal(value), "ok", None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None, "unparseable", None
        return value, "ok", None
    if isinstance(value, float):
        if not math.isfinite(value):
            return None, "unparseable", None
        return Decimal(str(value)), "ok", None
    text = str(value).strip()
    if not text:
        return None, "missing", None
    return _parse_number_text(text)


def _parse_number_text(text: str) -> tuple[Decimal | None, CellStatus, str | None]:
    negative = False
    accounting = _ACCOUNTING_NEGATIVE_PATTERN.match(text)
    if accounting is not None:
        negative = True
        text = accounting.group(1).strip()

    text, token = _extract_currency_token(text)
    if not text:
        return None, "unparseable", token

    if _GROUPED_NUMBER_PATTERN.match(text):
        text = text.replace(",", "")
    if not _NUMBER_PATTERN.match(text):
        return None, "unparseable", token
    try:
        parsed = Decimal(text)
    except InvalidOperation:
        return None, "unparseable", token
    if not parsed.is_finite():
        return None, "unparseable", token
    return (-parsed if negative else parsed), "ok", token


def _extract_currency_token(text: str) -> tuple[str, str | None]:
    token: str | None = None
    for symbol in _CURRENCY_SYMBOLS:
        if text.startswith(symbol):
            token = symbol
            text = text[len(symbol) :].strip()
            break
    if token is None:
        prefix = re.match(r"^([A-Z]{3})(?=[\s\d(+-])", text)
        if prefix is not None:
            token = prefix.group(1)
            text = text[3:].strip()
    if token is None:
        for symbol in _CURRENCY_SYMBOLS:
            if text.endswith(symbol):
                token = symbol
                text = text[: -len(symbol)].strip()
                break
    if token is None:
        suffix = re.match(r"^(.+?)\s*([A-Z]{3})$", text)
        if suffix is not None and (suffix.group(1)[-1].isdigit() or suffix.group(1)[-1] == ")"):
            token = suffix.group(2)
            text = suffix.group(1).strip()
    return text, token


def _parse_date_cell(value: Any) -> tuple[date | None, CellStatus]:
    if value is None:
        return None, "missing"
    if isinstance(value, datetime):
        return value.date(), "ok"
    if isinstance(value, date):
        return value, "ok"
    text = str(value).strip()
    if not text:
        return None, "missing"
    candidate = text.split("T", 1)[0] if "T" in text else text.split(" ", 1)[0]
    for date_format in _DATE_FORMATS:
        try:
            return datetime.strptime(candidate, date_format).date(), "ok"
        except ValueError:
            continue
    return None, "unparseable"


def _parse_text_cell(value: Any) -> tuple[str | None, CellStatus]:
    if value is None:
        return None, "missing"
    if isinstance(value, bool):
        return ("true" if value else "false"), "ok"
    if isinstance(value, float) and value.is_integer():
        text = str(int(value))
    else:
        text = str(value).strip()
    if not text:
        return None, "missing"
    return text, "ok"


__all__ = [
    "METRIC_VERSION",
    "SUPPORTED_METRICS",
    "KpiEvaluation",
    "NormalizedRow",
    "NormalizedTable",
    "evaluate_kpis",
    "normalize_table",
    "rows_in_range",
]
