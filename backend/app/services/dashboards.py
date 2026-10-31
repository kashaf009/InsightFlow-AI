"""Deterministic validation of dashboard specifications."""

from __future__ import annotations

from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..core.errors import (
    AnalysisResultNotFoundError,
    DashboardResultDatasetMismatchError,
    DashboardResultInvalidError,
    InvalidDashboardSpecError,
)
from ..db.models import AnalysisResult
from ..db.repositories.dashboards import DashboardRepository
from ..schemas.analytics import MetricsQueryResponse
from ..schemas.dashboards import (
    DashboardSpec,
    DashboardSpecValidation,
    DashboardWidget,
    DashboardWidgetView,
    WidgetResolution,
)


def _data_error(
    widget: DashboardWidget,
    code: str,
    message: str,
    next_step: str,
) -> InvalidDashboardSpecError:
    return InvalidDashboardSpecError(
        code,
        message,
        next_step,
        details={"widget_ids": [widget.id], "metric": widget.metric},
    )


def _parse_result(result: AnalysisResult) -> MetricsQueryResponse:
    try:
        payload = MetricsQueryResponse.model_validate(result.payload_json)
    except ValidationError:
        raise DashboardResultInvalidError() from None
    if payload.dataset_id != result.dataset_id:
        raise DashboardResultInvalidError()
    return payload


def _resolve_dashboard_spec(
    session: Session,
    *,
    dataset_id: UUID,
    owner_id: UUID,
    spec: DashboardSpec,
) -> tuple[DashboardSpecValidation, dict[UUID, MetricsQueryResponse]]:
    """Validate a spec and retain the parsed payloads for view rendering."""

    widget_ids = {widget.result_id for widget in spec.widgets}
    results = DashboardRepository.get_metrics_results_for_owner(
        session,
        result_ids=widget_ids,
        owner_id=owner_id,
    )
    if any(result_id not in results for result_id in widget_ids):
        raise AnalysisResultNotFoundError()

    seen_widget_ids: set[str] = set()
    parsed_results: dict[UUID, MetricsQueryResponse] = {}
    resolutions: list[WidgetResolution] = []

    for widget in spec.widgets:
        if widget.id in seen_widget_ids:
            raise InvalidDashboardSpecError(
                "DASHBOARD_WIDGET_ID_DUPLICATE",
                "The dashboard contains duplicate widget IDs.",
                "Give every widget a unique ID, then save the dashboard again.",
                details={"widget_id": widget.id},
            )
        seen_widget_ids.add(widget.id)

        result = results[widget.result_id]
        if result.dataset_id != dataset_id:
            raise DashboardResultDatasetMismatchError()

        payload = parsed_results.get(widget.result_id)
        if payload is None:
            payload = _parse_result(result)
            parsed_results[widget.result_id] = payload

        metric = next(
            (item for item in payload.metrics if item.metric == widget.metric),
            None,
        )
        if metric is None:
            raise _data_error(
                widget,
                "DASHBOARD_METRIC_NOT_FOUND",
                "A widget metric is not available in the selected result.",
                "Rebuild the widget from a metric query that includes this metric.",
            )

        has_groups = any(group.metric == widget.metric for group in payload.groups or [])
        has_series = any(series.metric == widget.metric for series in payload.series or [])
        has_comparison = payload.comparison is not None and any(
            item.metric == widget.metric for item in payload.comparison.metrics
        )

        if widget.type == "line" and not has_series:
            raise _data_error(
                widget,
                "DASHBOARD_SERIES_NOT_FOUND",
                "A line widget has no time series in the selected result.",
                "Create the widget from a metric query with a granularity.",
            )
        if widget.type == "bar" and not has_groups:
            raise _data_error(
                widget,
                "DASHBOARD_GROUPS_NOT_FOUND",
                "A bar widget has no grouped values in the selected result.",
                "Create the widget from a metric query with a group-by dimension.",
            )
        if widget.type == "table":
            if widget.table_source == "groups" and not has_groups:
                raise _data_error(
                    widget,
                    "DASHBOARD_GROUPS_NOT_FOUND",
                    "A table widget has no grouped values in the selected result.",
                    "Create the widget from a metric query with a group-by dimension.",
                )
            if widget.table_source == "series" and not has_series:
                raise _data_error(
                    widget,
                    "DASHBOARD_SERIES_NOT_FOUND",
                    "A table widget has no time series in the selected result.",
                    "Create the widget from a metric query with a granularity.",
                )
            if widget.table_source == "comparison" and not has_comparison:
                raise _data_error(
                    widget,
                    "DASHBOARD_COMPARISON_NOT_FOUND",
                    "A table widget has no comparison for this metric.",
                    "Create the widget from a metric query with a comparison period.",
                )

        resolutions.append(
            WidgetResolution(
                widget_id=widget.id,
                widget_type=widget.type,
                title=widget.title,
                result_id=result.id,
                metric=widget.metric,
                unit=metric.unit,
                available=metric.available,
                reason_code=metric.reason_code,
                reason=metric.reason,
                dataset_version_id=payload.dataset_version_id,
                dataset_version=payload.dataset_version,
                metric_version=payload.metric_version,
                anchor_date=payload.anchor_date,
                computed_at=payload.computed_at or result.created_at,
                has_groups=has_groups,
                has_series=has_series,
                has_comparison=has_comparison,
            )
        )

    return DashboardSpecValidation(spec=spec, widgets=resolutions), parsed_results


def validate_dashboard_spec(
    session: Session,
    *,
    dataset_id: UUID,
    owner_id: UUID,
    spec: DashboardSpec,
) -> DashboardSpecValidation:
    """Resolve every widget against owned, persisted metrics results."""

    validation, _payloads = _resolve_dashboard_spec(
        session,
        dataset_id=dataset_id,
        owner_id=owner_id,
        spec=spec,
    )
    return validation


def _widget_data(
    widget: DashboardWidget,
    resolution: WidgetResolution,
    payload: MetricsQueryResponse,
) -> DashboardWidgetView:
    metric = next(item for item in payload.metrics if item.metric == widget.metric)
    metrics = None
    groups = None
    series = None
    comparison = None

    if widget.type == "kpi":
        metrics = [metric]
    elif widget.type == "line":
        series = next(item for item in payload.series or [] if item.metric == widget.metric)
    elif widget.type == "bar":
        groups = next(item for item in payload.groups or [] if item.metric == widget.metric)
    elif widget.table_source == "metrics":
        metrics = list(payload.metrics)
    elif widget.table_source == "groups":
        groups = next(item for item in payload.groups or [] if item.metric == widget.metric)
    elif widget.table_source == "series":
        series = next(item for item in payload.series or [] if item.metric == widget.metric)
    elif widget.table_source == "comparison":
        comparison = payload.comparison

    return DashboardWidgetView(
        **resolution.model_dump(),
        table_source=widget.table_source,
        version_kind=payload.version_kind,
        row_count=payload.row_count,
        date_range=payload.date_range,
        filters=payload.filters,
        returns_policy=payload.returns_policy,
        warnings=payload.warnings,
        assumptions=payload.assumptions,
        metrics=metrics,
        groups=groups,
        series=series,
        comparison=comparison,
    )


def resolve_dashboard_widgets(
    session: Session,
    *,
    dataset_id: UUID,
    owner_id: UUID,
    spec: DashboardSpec,
) -> tuple[DashboardSpecValidation, list[DashboardWidgetView]]:
    """Return validation plus persisted widget data for a dashboard response."""

    validation, payloads = _resolve_dashboard_spec(
        session,
        dataset_id=dataset_id,
        owner_id=owner_id,
        spec=spec,
    )
    views = [
        _widget_data(widget, resolution, payloads[widget.result_id])
        for widget, resolution in zip(spec.widgets, validation.widgets, strict=True)
    ]
    return validation, views


_METRIC_UNITS = {
    "revenue": "currency",
    "average_order_value": "currency_per_order",
    "units_sold": "units",
    "order_count": "orders",
}


def unavailable_dashboard_widgets(spec: DashboardSpec) -> list[DashboardWidgetView]:
    """Render a saved dashboard when its persisted result rows are gone.

    A dashboard created through the API can only reference owned results, so a
    missing row means the underlying analysis result was deleted. The saved
    layout remains readable and every widget states that its data is unavailable.
    """

    return [
        DashboardWidgetView(
            widget_id=widget.id,
            widget_type=widget.type,
            title=widget.title,
            result_id=widget.result_id,
            metric=widget.metric,
            unit=_METRIC_UNITS[widget.metric],
            available=False,
            reason_code="ANALYSIS_RESULT_NOT_FOUND",
            reason="The saved analysis result is no longer available.",
            dataset_version_id=None,
            dataset_version=None,
            metric_version=None,
            anchor_date=None,
            computed_at=None,
            has_groups=False,
            has_series=False,
            has_comparison=False,
            table_source=widget.table_source,
            version_kind=None,
            row_count=0,
            date_range=None,
            filters=[],
            returns_policy="net",
            warnings=[],
            assumptions=[],
        )
        for widget in spec.widgets
    ]
