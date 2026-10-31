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


def validate_dashboard_spec(
    session: Session,
    *,
    dataset_id: UUID,
    owner_id: UUID,
    spec: DashboardSpec,
) -> DashboardSpecValidation:
    """Resolve every widget against owned, persisted metrics results."""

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

    return DashboardSpecValidation(spec=spec, widgets=resolutions)
