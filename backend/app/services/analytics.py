"""Deterministic sales KPI calculations over immutable dataset artifacts.

The service implements ``docs/KPI_DEFINITIONS.md`` version 1.0. It parses source
values into calendar dates and ``Decimal`` numbers once, keeps every metric
calculation deterministic, and reports missing or unparseable data instead of
inventing values. It never mutates the source table.
"""

from __future__ import annotations

import calendar
import math
import re
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal, cast

import pyarrow as pa

from ..core.errors import InvalidPeriodsError, MetricQueryTooLargeError
from ..schemas.analytics import (
    SUPPORTED_METRICS,
    AbsoluteDateRange,
    ComparisonGroupItem,
    ComparisonMetric,
    ComparisonRequest,
    ComparisonResult,
    ContributionBlock,
    DimensionName,
    Granularity,
    GroupItem,
    MetricFilter,
    MetricGroups,
    MetricName,
    MetricQueryRequest,
    MetricResult,
    MetricSeries,
    MetricsQueryResponse,
    MetricUnit,
    MetricWarning,
    RelativeDateRange,
    ResolvedRange,
    ReturnsPolicy,
    TimeBucket,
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
_MAX_GROUPS = 20
_MAX_BUCKETS = 500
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


def resolve_range(
    date_range: AbsoluteDateRange | RelativeDateRange | None,
    table: NormalizedTable,
) -> ResolvedRange:
    """Resolve an absolute, relative or full range to inclusive dates."""

    if date_range is None:
        return ResolvedRange(kind="full", start=table.first_date, end=table.anchor_date)
    if isinstance(date_range, AbsoluteDateRange):
        return ResolvedRange(kind="absolute", start=date_range.start, end=date_range.end)
    if table.anchor_date is None:
        raise InvalidPeriodsError("Relative ranges require at least one valid dataset date.")
    start, end = _relative_bounds(
        table.anchor_date,
        date_range.unit,
        date_range.count,
        date_range.offset,
    )
    return ResolvedRange(
        kind="relative",
        start=start,
        end=end,
        unit=date_range.unit,
        count=date_range.count,
        offset=date_range.offset,
    )


def resolve_comparison(
    compare: ComparisonRequest,
    table: NormalizedTable,
) -> tuple[ResolvedRange, ResolvedRange]:
    """Resolve and validate two comparison periods."""

    period_a = resolve_range(compare.period_a, table)
    period_b = resolve_range(compare.period_b, table)
    if period_a.start > period_b.start:
        raise InvalidPeriodsError("Period A must start on or before period B.")
    overlaps = period_a.start <= period_b.end and period_b.start <= period_a.end
    if not compare.allow_overlap and overlaps:
        raise InvalidPeriodsError("The comparison periods overlap.")
    return period_a, period_b


def apply_filters(
    rows: list[NormalizedRow],
    filters: list[MetricFilter],
) -> list[NormalizedRow]:
    """Apply exact-match filters on mapped dimensions."""

    selected = rows
    for metric_filter in filters:
        allowed = set(metric_filter.values)
        selected = [row for row in selected if row.dimensions.get(metric_filter.field) in allowed]
    return selected


def build_groups(
    table: NormalizedTable,
    rows: list[NormalizedRow],
    metrics: list[MetricName],
    dimension: DimensionName,
    returns_policy: ReturnsPolicy,
) -> list[MetricGroups]:
    """Return bounded grouping for each requested metric."""

    applied_rows, _excluded = _apply_returns_policy(table, rows, returns_policy)
    accumulators = _group_accumulators(table, applied_rows, dimension)
    blocks: list[MetricGroups] = []
    for metric in metrics:
        availability = evaluate_kpis(table, rows, [metric], returns_policy).metrics[0]
        if not availability.available:
            blocks.append(MetricGroups(metric=metric, dimension=dimension, items=[]))
            continue
        blocks.append(
            MetricGroups(
                metric=metric,
                dimension=dimension,
                items=_bounded_group_items(accumulators, metric),
                other_group_count=max(len(accumulators) - _MAX_GROUPS, 0),
            )
        )
    return blocks


def build_series(
    table: NormalizedTable,
    rows: list[NormalizedRow],
    metrics: list[MetricName],
    granularity: Granularity,
    start: date,
    end: date,
    returns_policy: ReturnsPolicy,
) -> list[MetricSeries]:
    """Return bounded, gap-free time series for each requested metric."""

    boundaries = _bucket_boundaries(start, end, granularity)
    if len(boundaries) > _MAX_BUCKETS:
        raise MetricQueryTooLargeError(
            f"The requested range produces {len(boundaries)} buckets; the limit is {_MAX_BUCKETS}."
        )
    applied_rows, _excluded = _apply_returns_policy(table, rows, returns_policy)
    buckets: dict[int, _Accumulator] = {}
    for row in applied_rows:
        if row.date is None:
            continue
        index = bisect_right(boundaries, row.date) - 1
        if index < 0:
            continue
        buckets.setdefault(index, _Accumulator()).add(table, row)

    series: list[MetricSeries] = []
    for metric in metrics:
        availability = evaluate_kpis(table, rows, [metric], returns_policy).metrics[0]
        if not availability.available:
            series.append(MetricSeries(metric=metric, granularity=granularity, buckets=[]))
            continue
        items: list[TimeBucket] = []
        for index, bucket_start in enumerate(boundaries):
            bucket_end = (
                boundaries[index + 1] - timedelta(days=1) if index + 1 < len(boundaries) else end
            )
            accumulator = buckets.get(index)
            value = (
                accumulator.value(metric)
                if accumulator is not None
                else _empty_metric_value(metric)
            )
            items.append(
                TimeBucket(
                    start=bucket_start,
                    end=bucket_end,
                    value=_float_or_none(value),
                )
            )
        series.append(MetricSeries(metric=metric, granularity=granularity, buckets=items))
    return series


def compare_periods(
    table: NormalizedTable,
    rows_a: list[NormalizedRow],
    rows_b: list[NormalizedRow],
    metrics: list[MetricName],
    group_by: DimensionName | None,
    contribution_metric: MetricName | None,
    returns_policy: ReturnsPolicy,
    range_a: ResolvedRange,
    range_b: ResolvedRange,
) -> ComparisonResult:
    """Compare two periods and optionally attribute the total delta by group."""

    evaluation_a = {
        result.metric: result
        for result in evaluate_kpis(table, rows_a, metrics, returns_policy).metrics
    }
    evaluation_b = {
        result.metric: result
        for result in evaluate_kpis(table, rows_b, metrics, returns_policy).metrics
    }
    comparison_metrics: list[ComparisonMetric] = []
    for metric in metrics:
        result_a = evaluation_a[metric]
        result_b = evaluation_b[metric]
        delta: Decimal | None = None
        change_percent: float | None = None
        change_reason: str | None = None
        if result_a.value is None or result_b.value is None:
            change_reason = result_a.reason_code or result_b.reason_code or "UNAVAILABLE"
        else:
            value_a = Decimal(str(result_a.value))
            value_b = Decimal(str(result_b.value))
            delta = value_b - value_a
            if value_a == 0:
                change_reason = "ZERO_BASELINE"
            else:
                change_percent = _percent(delta, value_a)
        comparison_metrics.append(
            ComparisonMetric(
                metric=metric,
                unit=result_a.unit,
                period_a=result_a.value,
                period_b=result_b.value,
                delta=_float_or_none(delta),
                change_percent=change_percent,
                change_reason=change_reason,
            )
        )

    contribution: ContributionBlock | None = None
    if group_by is not None and contribution_metric is not None:
        contribution = _build_contribution(
            table,
            rows_a,
            rows_b,
            contribution_metric,
            group_by,
            returns_policy,
            evaluation_a[contribution_metric],
            evaluation_b[contribution_metric],
        )
    return ComparisonResult(
        period_a=range_a,
        period_b=range_b,
        metrics=comparison_metrics,
        contribution=contribution,
    )


def build_metrics_response(
    *,
    dataset_id: Any,
    dataset_version_id: Any,
    dataset_version: int,
    version_kind: str,
    table: NormalizedTable,
    request: MetricQueryRequest,
) -> MetricsQueryResponse:
    """Build the typed response for one bounded metric query."""

    rows_a: list[NormalizedRow] | None = None
    comparison: ComparisonResult | None = None
    if request.compare is not None:
        range_a, range_b = resolve_comparison(request.compare, table)
        main_range = range_b
        rows_main = apply_filters(
            rows_in_range(table.rows, range_b.start, range_b.end),
            request.filters,
        )
        rows_a = apply_filters(
            rows_in_range(table.rows, range_a.start, range_a.end),
            request.filters,
        )
        comparison = compare_periods(
            table,
            rows_a,
            rows_main,
            request.metrics,
            request.group_by,
            request.contribution_metric,
            request.returns_policy,
            range_a,
            range_b,
        )
    else:
        main_range = resolve_range(request.date_range, table)
        undated_full_range = main_range.kind == "full" and table.anchor_date is None
        rows_main = apply_filters(
            table.rows
            if undated_full_range
            else rows_in_range(table.rows, main_range.start, main_range.end),
            request.filters,
        )

    evaluation = evaluate_kpis(
        table,
        rows_main,
        request.metrics,
        request.returns_policy,
    )
    groups = (
        build_groups(
            table,
            rows_main,
            request.metrics,
            request.group_by,
            request.returns_policy,
        )
        if request.group_by is not None
        else None
    )
    if request.granularity is not None and (main_range.start is None or main_range.end is None):
        raise InvalidPeriodsError("Time series require at least one valid dataset date.")
    series = (
        build_series(
            table,
            rows_main,
            request.metrics,
            request.granularity,
            main_range.start,
            main_range.end,
            request.returns_policy,
        )
        if request.granularity is not None
        and main_range.start is not None
        and main_range.end is not None
        else None
    )

    assumptions = list(evaluation.assumptions)
    if table.anchor_date is None:
        assumptions.append(
            "No valid dataset date was found; metrics cover all rows and time "
            "series are unavailable."
        )
    elif _invalid_date_count(table):
        assumptions.append("Rows without a valid date are excluded from date-bounded metrics.")
    if main_range.kind == "relative":
        assumptions.append(
            f"The relative range is anchored to the dataset maximum date "
            f"{main_range.end.isoformat()}."
        )
    if comparison is not None:
        assumptions.append(
            "Top-level metrics and warnings describe period B; comparison.metrics "
            "lists both periods."
        )
    if request.filters:
        assumptions.append(
            "Filters are exact matches on mapped dimension values; rows with a "
            "missing dimension are excluded."
        )
    if groups is not None:
        assumptions.append(
            "Groups are ordered by metric value; the top 20 are shown and the "
            "remainder is folded into __other__."
        )
    if series is not None:
        assumptions.append(
            "Time-series buckets are clipped to the requested range and include empty periods."
        )

    return MetricsQueryResponse(
        dataset_id=dataset_id,
        dataset_version_id=dataset_version_id,
        dataset_version=dataset_version,
        version_kind=version_kind,
        row_count=len(table.rows),
        metric_version=METRIC_VERSION,
        anchor_date=table.anchor_date,
        date_range=main_range,
        filters=request.filters,
        returns_policy=request.returns_policy,
        metrics=evaluation.metrics,
        groups=groups,
        series=series,
        comparison=comparison,
        assumptions=assumptions[:25],
        warnings=_merge_warnings(evaluation.warnings, _dataset_date_warnings(table)),
        missing_fields=evaluation.missing_fields,
    )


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


@dataclass
class _Accumulator:
    """Per-group totals kept in Decimal form until the boundary."""

    revenue_values: list[Decimal] = field(default_factory=list)
    quantity_values: list[Decimal] = field(default_factory=list)
    order_ids: set[str] = field(default_factory=set)
    row_count: int = 0

    def add(self, table: NormalizedTable, row: NormalizedRow) -> None:
        self.row_count += 1
        basis = _revenue_basis(table)
        if basis == "revenue":
            if row.revenue is not None:
                self.revenue_values.append(row.revenue)
        elif basis == "quantity_price":
            if row.quantity is not None and row.unit_price is not None:
                self.revenue_values.append(row.quantity * row.unit_price)
        if row.quantity is not None:
            self.quantity_values.append(row.quantity)
        if row.order_id is not None:
            self.order_ids.add(row.order_id)

    def merge(self, other: _Accumulator) -> None:
        self.revenue_values.extend(other.revenue_values)
        self.quantity_values.extend(other.quantity_values)
        self.order_ids.update(other.order_ids)
        self.row_count += other.row_count

    def value(self, metric: MetricName) -> Decimal | int | None:
        if metric == "revenue":
            if not self.revenue_values:
                return None
            return _money(sum(self.revenue_values, Decimal("0")))
        if metric == "units_sold":
            if not self.quantity_values:
                return None
            return _money(sum(self.quantity_values, Decimal("0")))
        if metric == "order_count":
            return len(self.order_ids)
        if not self.revenue_values or not self.order_ids:
            return None
        revenue = sum(self.revenue_values, Decimal("0"))
        return _money(revenue / Decimal(len(self.order_ids)))


def _group_accumulators(
    table: NormalizedTable,
    rows: list[NormalizedRow],
    dimension: DimensionName,
) -> dict[str, _Accumulator]:
    accumulators: dict[str, _Accumulator] = {}
    for row in rows:
        key = row.dimensions.get(dimension) or "(missing)"
        accumulators.setdefault(key, _Accumulator()).add(table, row)
    return accumulators


def _bounded_group_items(
    accumulators: dict[str, _Accumulator],
    metric: MetricName,
) -> list[GroupItem]:
    ordered = sorted(
        accumulators.items(),
        key=lambda item: _group_sort_key(item[0], item[1].value(metric)),
    )
    selected = ordered[:_MAX_GROUPS]
    remaining = ordered[_MAX_GROUPS:]
    items = [
        GroupItem(value=name, metric_value=_float_or_none(accumulator.value(metric)))
        for name, accumulator in selected
    ]
    if remaining:
        folded = _Accumulator()
        for _name, accumulator in remaining:
            folded.merge(accumulator)
        items.append(
            GroupItem(
                value="__other__",
                metric_value=_float_or_none(folded.value(metric)),
            )
        )
    return items


def _group_sort_key(name: str, value: Decimal | int | None) -> tuple[int, float, str]:
    if value is None:
        return (1, 0.0, name)
    return (0, -float(value), name)


def _build_contribution(
    table: NormalizedTable,
    rows_a: list[NormalizedRow],
    rows_b: list[NormalizedRow],
    metric: MetricName,
    dimension: DimensionName,
    returns_policy: ReturnsPolicy,
    result_a: MetricResult,
    result_b: MetricResult,
) -> ContributionBlock | None:
    if result_a.value is None or result_b.value is None:
        return None
    total_a = Decimal(str(result_a.value))
    total_b = Decimal(str(result_b.value))
    total_delta = total_b - total_a
    threshold = max(Decimal("0.01"), abs(total_a) * Decimal("0.01"))
    suppressed = abs(total_delta) <= threshold

    applied_a, _excluded_a = _apply_returns_policy(table, rows_a, returns_policy)
    applied_b, _excluded_b = _apply_returns_policy(table, rows_b, returns_policy)
    groups_a = _group_accumulators(table, applied_a, dimension)
    groups_b = _group_accumulators(table, applied_b, dimension)
    keys = sorted(set(groups_a) | set(groups_b))

    raw: list[
        tuple[str, Decimal, Decimal, Decimal, str, float | None, str | None, float | None]
    ] = []
    for key in keys:
        value_a = _group_decimal(groups_a.get(key), metric)
        value_b = _group_decimal(groups_b.get(key), metric)
        delta = value_b - value_a
        status = (
            "new"
            if value_a == 0 and value_b != 0
            else "vanished"
            if value_b == 0 and value_a != 0
            else "existing"
        )
        change_percent = None if value_a == 0 else _percent(delta, value_a)
        change_reason = "ZERO_BASELINE" if value_a == 0 else None
        contribution = None if suppressed else _percent(delta, total_delta)
        raw.append(
            (
                key,
                value_a,
                value_b,
                delta,
                status,
                change_percent,
                change_reason,
                contribution,
            )
        )

    raw.sort(key=lambda item: (-abs(item[3]), item[0]))
    selected = raw[:_MAX_GROUPS]
    remaining = raw[_MAX_GROUPS:]
    items = [
        ComparisonGroupItem(
            value=key,
            period_a=float(value_a),
            period_b=float(value_b),
            delta=float(delta),
            change_percent=change_percent,
            change_reason=change_reason,
            contribution_percent=contribution,
            status=cast(Any, status),
        )
        for (
            key,
            value_a,
            value_b,
            delta,
            status,
            change_percent,
            change_reason,
            contribution,
        ) in selected
    ]
    if remaining:
        folded_a = sum((item[1] for item in remaining), Decimal("0"))
        folded_b = sum((item[2] for item in remaining), Decimal("0"))
        folded_delta = folded_b - folded_a
        folded_status = (
            "new"
            if folded_a == 0 and folded_b != 0
            else "vanished"
            if folded_b == 0 and folded_a != 0
            else "existing"
        )
        items.append(
            ComparisonGroupItem(
                value="__other__",
                period_a=float(folded_a),
                period_b=float(folded_b),
                delta=float(folded_delta),
                change_percent=(None if folded_a == 0 else _percent(folded_delta, folded_a)),
                change_reason="ZERO_BASELINE" if folded_a == 0 else None,
                contribution_percent=(None if suppressed else _percent(folded_delta, total_delta)),
                status=cast(Any, folded_status),
            )
        )

    return ContributionBlock(
        metric=metric,
        dimension=dimension,
        period_a_total=float(total_a),
        period_b_total=float(total_b),
        total_delta=float(total_delta),
        suppressed=suppressed,
        threshold=float(threshold),
        items=items,
        other_group_count=len(remaining),
    )


def _group_decimal(accumulator: _Accumulator | None, metric: MetricName) -> Decimal:
    if accumulator is None:
        return Decimal("0")
    value = accumulator.value(metric)
    if value is None:
        return Decimal("0")
    if isinstance(value, int):
        return Decimal(value)
    return value


def _percent(numerator: Decimal, denominator: Decimal) -> float:
    return float(_money(numerator / denominator * Decimal("100")))


def _float_or_none(value: Decimal | int | None) -> float | None:
    return None if value is None else float(value)


def _empty_metric_value(metric: MetricName) -> Decimal | int | None:
    if metric == "order_count":
        return 0
    if metric == "average_order_value":
        return None
    return Decimal("0")


def _relative_bounds(
    anchor: date,
    unit: str,
    count: int,
    offset: int,
) -> tuple[date, date]:
    if unit == "day":
        end = anchor - timedelta(days=offset)
        start = end - timedelta(days=count - 1)
    elif unit == "week":
        end = anchor - timedelta(days=7 * offset)
        week_start = end - timedelta(days=end.weekday())
        start = week_start - timedelta(days=7 * (count - 1))
    elif unit == "month":
        end = _shift_months(anchor, -offset)
        start = _shift_months(date(end.year, end.month, 1), -(count - 1))
    elif unit == "quarter":
        end = _shift_months(anchor, -3 * offset)
        quarter_start = date(end.year, ((end.month - 1) // 3) * 3 + 1, 1)
        start = _shift_months(quarter_start, -3 * (count - 1))
    else:
        end = _shift_months(anchor, -12 * offset)
        start = date(end.year - (count - 1), 1, 1)
    return start, end


def _shift_months(value: date, months: int) -> date:
    total = value.year * 12 + (value.month - 1) + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _bucket_boundaries(start: date, end: date, granularity: Granularity) -> list[date]:
    boundaries = [start]
    current = start
    while True:
        next_start = _next_bucket_start(current, granularity)
        if next_start > end:
            break
        boundaries.append(next_start)
        current = next_start
    return boundaries


def _next_bucket_start(value: date, granularity: Granularity) -> date:
    if granularity == "day":
        return value + timedelta(days=1)
    if granularity == "week":
        days_until_monday = 7 - value.weekday() if value.weekday() != 0 else 7
        return value + timedelta(days=days_until_monday)
    if value.month == 12:
        return date(value.year + 1, 1, 1)
    return date(value.year, value.month + 1, 1)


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


def _invalid_date_count(table: NormalizedTable) -> int:
    if not table.fields["date"]:
        return 0
    return sum(1 for row in table.rows if row.date_status != "ok")


def _dataset_date_warnings(table: NormalizedTable) -> list[MetricWarning]:
    if not table.fields["date"]:
        return []
    missing = sum(1 for row in table.rows if row.date_status == "missing")
    unparseable = sum(1 for row in table.rows if row.date_status == "unparseable")
    warnings: list[MetricWarning] = []
    if missing:
        warnings.append(
            MetricWarning(
                code="MISSING_DATE_VALUES",
                count=missing,
                message=("Rows with an empty date value are excluded from date-bounded metrics."),
            )
        )
    if unparseable:
        warnings.append(
            MetricWarning(
                code="UNPARSEABLE_DATE_VALUES",
                count=unparseable,
                message=(
                    "Rows with an unparseable date value are excluded from date-bounded metrics."
                ),
            )
        )
    return warnings


def _merge_warnings(
    primary: list[MetricWarning],
    extra: list[MetricWarning],
) -> list[MetricWarning]:
    merged = list(primary)
    codes = {warning.code for warning in merged}
    for warning in extra:
        if warning.code not in codes:
            merged.append(warning)
            codes.add(warning.code)
    return merged[:20]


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
    "apply_filters",
    "build_groups",
    "build_metrics_response",
    "build_series",
    "compare_periods",
    "evaluate_kpis",
    "normalize_table",
    "resolve_comparison",
    "resolve_range",
    "rows_in_range",
]
