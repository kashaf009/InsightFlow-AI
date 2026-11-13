"""Deterministic analysis used by the chat orchestrator.

Every number comes from the existing analytics engine. The model is never asked
to compute a KPI, choose a date range, or invent a chart. This module only
selects bounded metric queries, records observations, and drafts a dashboard
specification from the persisted result IDs.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import UUID

import pyarrow as pa
import pyarrow.parquet as pq

from ..db.models import Dataset, DatasetVersion, Run, RunStatus, RunType
from ..db.repositories.analytics import AnalyticsRepository
from ..db.repositories.datasets import DatasetRepository
from ..schemas.analytics import (
    ComparisonRequest,
    MetricQueryRequest,
    MetricsQueryResponse,
    RelativeDateRange,
)
from ..schemas.dashboards import DashboardSpec, DashboardWidget
from ..schemas.mapping import ConfirmedMapping
from ..schemas.profiles import DatasetProfile
from ..services.analytics import build_metrics_response, normalize_table
from ..services.formatting import resolve_currency
from ..services.mapping import (
    MappingCandidate,
    mapping_to_json,
    suggest_mapping,
)
from ..services.validation import build_validation

_METRIC_LABELS = {
    "revenue": "Revenue",
    "units_sold": "Units sold",
    "order_count": "Orders",
    "average_order_value": "Average order value",
}
_METRIC_UNITS = {
    "revenue": "currency",
    "units_sold": "units",
    "order_count": "orders",
    "average_order_value": "currency_per_order",
}
_DIMENSION_LABELS = {"category": "category", "product": "product", "region": "region"}
_NUMERIC_FIELDS = ("revenue", "quantity", "unit_price")
_STOP_WORDS = frozenset(
    "a an and are as at be by for from has have in is it its of on or that the to was "
    "were will with this these those we you your our they their he she not no can "
    "into than then there which who what when where why how all any each other".split()
)


@dataclass
class AnalysisOutcome:
    """Safe output of the analysis stage, persisted by the orchestrator."""

    mapping: ConfirmedMapping | None
    validation_status: str
    validation_checks: list[dict[str, Any]]
    result_ids: list[UUID]
    summary: dict[str, Any]
    dashboard_spec: DashboardSpec | None = None
    dashboard_title: str = "Analysis dashboard"
    analysis_run_id: UUID | None = None
    notes: list[str] = field(default_factory=list)


def auto_mapping(profile: DatasetProfile) -> ConfirmedMapping:
    """Confirm high/medium alias suggestions and fill gaps from inferred types."""

    columns = [
        MappingCandidate(name=column.name, inferred_type=column.inferred_type)
        for column in profile.columns
    ]
    values: dict[str, str | None] = {
        "date": None,
        "revenue": None,
        "quantity": None,
        "unit_price": None,
        "order_id": None,
        "product": None,
        "category": None,
        "region": None,
    }
    for suggestion in suggest_mapping(columns):
        if suggestion.confidence in {"high", "medium"} and suggestion.suggested_column:
            values[suggestion.field] = suggestion.suggested_column

    used = {value for value in values.values() if value}
    numeric_columns = [
        column.name for column in profile.columns if column.inferred_type in {"integer", "number"}
    ]
    date_columns = [column.name for column in profile.columns if column.inferred_type == "date"]

    if values["date"] is None and date_columns:
        values["date"] = date_columns[0]
    if values["revenue"] is None and not (values["quantity"] and values["unit_price"]):
        for candidate in numeric_columns:
            if candidate not in used:
                values["revenue"] = candidate
                used.add(candidate)
                break
    return ConfirmedMapping(**values)


def _format_value(value: float | None, unit: str, currency: str | None = None) -> str:
    if value is None:
        return "unavailable"
    if unit == "currency":
        return _money(value, currency)
    if unit == "currency_per_order":
        return f"{_money(value, currency)} per order"
    if unit == "units":
        return f"{value:,.0f} units"
    if unit == "orders":
        return f"{value:,.0f} orders"
    return f"{value:,.2f}"


def _money(value: float, currency: str | None) -> str:
    token = currency or ""
    return f"-{token}{abs(value):,.2f}" if value < 0 else f"{token}{value:,.2f}"


def _currency_from(
    responses: dict[str, tuple[UUID, MetricsQueryResponse]],
) -> str | None:
    for _result_id, payload in responses.values():
        currency = resolve_currency(payload.assumptions)
        if currency is not None:
            return currency
    return None


def _queries(mapping: ConfirmedMapping) -> list[tuple[str, MetricQueryRequest]]:
    queries: list[tuple[str, MetricQueryRequest]] = [
        (
            "kpis",
            MetricQueryRequest(
                metrics=["revenue", "units_sold", "order_count", "average_order_value"]
            ),
        ),
    ]
    if mapping.date is not None:
        queries.append(
            (
                "trend",
                MetricQueryRequest(
                    metrics=["revenue", "units_sold", "order_count"],
                    granularity="month",
                ),
            )
        )
        # Ask for every supported metric, plus a grouped contribution block for
        # revenue, so KPI deltas, the contributor insights and the waterfall all
        # have a persisted foundation. The analytics engine is untouched.
        dimension = next(
            (
                candidate
                for candidate in ("category", "region", "product")
                if getattr(mapping, candidate) is not None
            ),
            None,
        )
        queries.append(
            (
                "comparison",
                MetricQueryRequest(
                    metrics=[
                        "revenue",
                        "units_sold",
                        "order_count",
                        "average_order_value",
                    ],
                    compare=ComparisonRequest(
                        period_a=RelativeDateRange(unit="month", count=1, offset=1),
                        period_b=RelativeDateRange(unit="month", count=1, offset=0),
                    ),
                    group_by=dimension,
                    contribution_metric="revenue" if dimension is not None else None,
                ),
            )
        )
    for dimension in ("category", "product", "region"):
        if getattr(mapping, dimension) is not None:
            queries.append(
                (
                    dimension,
                    MetricQueryRequest(
                        metrics=["revenue", "units_sold", "order_count"],
                        group_by=dimension,
                    ),
                )
            )
    return queries


def _dashboard_widgets(
    responses: dict[str, tuple[UUID, MetricsQueryResponse]],
    mapping: ConfirmedMapping,
) -> DashboardSpec | None:
    widgets: list[DashboardWidget] = []

    kpi_entry = responses.get("kpis")
    if kpi_entry is not None:
        result_id, payload = kpi_entry
        for metric in ("revenue", "units_sold", "order_count", "average_order_value"):
            if any(item.metric == metric for item in payload.metrics):
                widgets.append(
                    DashboardWidget(
                        id=f"kpi-{metric.replace('_', '-')}",
                        type="kpi",
                        title=_METRIC_LABELS[metric],
                        result_id=result_id,
                        metric=metric,  # type: ignore[arg-type]
                    )
                )

    trend_entry = responses.get("trend")
    if trend_entry is not None:
        result_id, payload = trend_entry
        if any(item.metric == "revenue" for item in payload.series or []):
            widgets.append(
                DashboardWidget(
                    id="line-revenue-trend",
                    type="line",
                    title="Revenue trend",
                    result_id=result_id,
                    metric="revenue",
                )
            )
        if any(item.metric == "units_sold" for item in payload.series or []):
            widgets.append(
                DashboardWidget(
                    id="line-units-trend",
                    type="line",
                    title="Units sold trend",
                    result_id=result_id,
                    metric="units_sold",
                )
            )

    for dimension in ("category", "region", "product"):
        entry = responses.get(dimension)
        if entry is None:
            continue
        result_id, payload = entry
        if any(item.metric == "revenue" for item in payload.groups or []):
            widgets.append(
                DashboardWidget(
                    id=f"bar-revenue-{dimension}",
                    type="bar",
                    title=f"Revenue by {_DIMENSION_LABELS[dimension]}",
                    result_id=result_id,
                    metric="revenue",
                )
            )
        if dimension == "product" and any(
            item.metric == "revenue" for item in payload.groups or []
        ):
            widgets.append(
                DashboardWidget(
                    id="table-product-revenue",
                    type="table",
                    title="Product revenue detail",
                    result_id=result_id,
                    metric="revenue",
                    table_source="groups",
                )
            )

    comparison_entry = responses.get("comparison")
    if comparison_entry is not None:
        result_id, payload = comparison_entry
        if payload.comparison is not None and any(
            item.metric == "revenue" for item in payload.comparison.metrics
        ):
            widgets.append(
                DashboardWidget(
                    id="table-revenue-comparison",
                    type="table",
                    title="Revenue period comparison",
                    result_id=result_id,
                    metric="revenue",
                    table_source="comparison",
                )
            )

    if not widgets:
        return None
    return DashboardSpec(spec_version=1, widgets=widgets[:12])


def _observations(responses: dict[str, tuple[UUID, MetricsQueryResponse]]) -> list[str]:
    observations: list[str] = []
    currency = _currency_from(responses)
    kpi_entry = responses.get("kpis")
    if kpi_entry is not None:
        _result_id, payload = kpi_entry
        for metric in payload.metrics:
            if metric.available and metric.value is not None:
                observations.append(
                    f"Total {_METRIC_LABELS[metric.metric].lower()}: "
                    f"{_format_value(metric.value, metric.unit, currency)}."
                )
    for dimension in ("category", "product", "region"):
        entry = responses.get(dimension)
        if entry is None:
            continue
        _result_id, payload = entry
        for group in payload.groups or []:
            ranked = [item for item in group.items if item.metric_value is not None]
            if not ranked:
                continue
            top = ranked[0]
            observations.append(
                f"Top {dimension} by revenue: {top.value} "
                f"({_format_value(top.metric_value, 'currency', currency)})."
            )
            break
    comparison_entry = responses.get("comparison")
    if comparison_entry is not None:
        _result_id, payload = comparison_entry
        for metric in payload.comparison.metrics if payload.comparison else []:
            if metric.change_percent is None or metric.metric != "revenue":
                continue
            direction = "increased" if metric.change_percent >= 0 else "decreased"
            observations.append(
                f"Revenue {direction} by {abs(metric.change_percent):.1f}% "
                "in the latest period compared with the previous period."
            )
            break
    return observations


def run_tabular_analysis(
    session,
    *,
    dataset: Dataset,
    version: DatasetVersion,
    owner_id: UUID,
    profile: DatasetProfile,
    parquet_bytes: bytes,
    dataset_name: str,
) -> AnalysisOutcome:
    """Persist mapping, validation, metric results, and a dashboard draft."""

    mapping = auto_mapping(profile)
    DatasetRepository.set_column_mapping(
        session,
        dataset_id=dataset.id,
        owner_id=owner_id,
        column_mapping=mapping_to_json(mapping, datetime.now(UTC).isoformat()),
    )

    table = pq.read_table(BytesIO(parquet_bytes))
    column_types = dict(zip(table.column_names, table.schema.types, strict=True))
    validation = build_validation(
        dataset_id=dataset.id,
        version_id=version.id,
        version=version.version,
        version_kind=version.kind,
        row_count=version.row_count or profile.row_count,
        mapping=mapping,
        mapping_confirmed=True,
        column_types=column_types,
    )

    normalized = normalize_table(table, mapping)
    responses: dict[str, tuple[UUID, MetricsQueryResponse]] = {}
    for label, request in _queries(mapping):
        try:
            with session.begin_nested():
                response = build_metrics_response(
                    dataset_id=dataset.id,
                    dataset_version_id=version.id,
                    dataset_version=version.version,
                    version_kind=version.kind,
                    table=normalized,
                    request=request,
                )
                persisted = AnalyticsRepository.persist_query(
                    session,
                    dataset=dataset,
                    version=version,
                    payload=response.model_dump(mode="json"),
                    metrics=list(request.metrics),
                    commit=False,
                )
            responses[label] = (
                persisted.id,
                response.model_copy(update={"result_id": persisted.id}),
            )
        except Exception:
            continue

    observations = _observations(responses)
    dashboard_spec = _dashboard_widgets(responses, mapping)
    kpis = []
    kpi_entry = responses.get("kpis")
    if kpi_entry is not None:
        _result_id, payload = kpi_entry
        kpis = [
            {
                "metric": item.metric,
                "label": _METRIC_LABELS[item.metric],
                "value": item.value,
                "unit": item.unit,
                "available": item.available,
                "reason": item.reason,
            }
            for item in payload.metrics
        ]

    summary = {
        "kind": "tabular",
        "dataset_name": dataset_name,
        "row_count": profile.row_count,
        "column_count": profile.column_count,
        "missing_value_count": profile.missing_value_count,
        "duplicate_row_count": profile.duplicate_row_count,
        "observations": observations,
        "kpis": kpis,
        "result_ids": [str(result_id) for result_id, _payload in responses.values()],
        "headline": observations[0] if observations else "The dataset was analyzed.",
    }

    analysis_run = Run(
        project_id=dataset.project_id,
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        run_type=RunType.ANALYSIS.value,
        status=RunStatus.SUCCEEDED.value,
        request_text="autonomous chat analysis",
        summary_json=summary,
    )
    session.add(analysis_run)
    session.commit()
    session.refresh(analysis_run)

    return AnalysisOutcome(
        mapping=mapping,
        validation_status=validation.status,
        validation_checks=[check.model_dump(mode="json") for check in validation.checks],
        result_ids=[result_id for result_id, _payload in responses.values()],
        summary=summary,
        dashboard_spec=dashboard_spec,
        dashboard_title=f"{dataset_name} overview",
        analysis_run_id=analysis_run.id,
    )


def run_document_analysis(
    session,
    *,
    dataset: Dataset,
    version: DatasetVersion,
    text: str,
    dataset_name: str,
) -> AnalysisOutcome:
    """Summarize extracted document text without pretending it is a revenue table."""

    words = re.findall(r"[A-Za-z][A-Za-z'-]{2,}", text.lower())
    meaningful = [word for word in words if word not in _STOP_WORDS]
    counts = Counter(meaningful).most_common(8)
    lines = text.splitlines()
    observations = [
        f"The document contains {len(words):,} words across {len(lines):,} lines.",
        "Top terms: " + ", ".join(f"{word} ({count})" for word, count in counts) + "."
        if counts
        else "No recurring terms were detected.",
        "This document does not contain a revenue table, so KPI metrics were not computed.",
    ]
    summary = {
        "kind": "document",
        "dataset_name": dataset_name,
        "row_count": len(lines),
        "column_count": 2,
        "word_count": len(words),
        "line_count": len(lines),
        "top_terms": [{"term": word, "count": count} for word, count in counts],
        "observations": observations,
        "kpis": [],
        "result_ids": [],
        "headline": observations[0],
    }
    analysis_run = Run(
        project_id=dataset.project_id,
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        run_type=RunType.ANALYSIS.value,
        status=RunStatus.SUCCEEDED.value,
        request_text="autonomous document analysis",
        summary_json=summary,
    )
    session.add(analysis_run)
    session.commit()
    session.refresh(analysis_run)
    return AnalysisOutcome(
        mapping=None,
        validation_status="ready",
        validation_checks=[],
        result_ids=[],
        summary=summary,
        dashboard_spec=None,
        dashboard_title=f"{dataset_name} summary",
        analysis_run_id=analysis_run.id,
        notes=["Dashboards require a tabular dataset."],
    )


def profile_from_bytes(parquet_bytes: bytes) -> DatasetProfile:
    from .profile import profile_parquet

    return profile_parquet(parquet_bytes)


def table_from_bytes(parquet_bytes: bytes) -> pa.Table:
    return pq.read_table(BytesIO(parquet_bytes))
