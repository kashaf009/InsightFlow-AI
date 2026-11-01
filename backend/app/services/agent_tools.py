"""Closed registry and owner-scoped execution for the Phase 7 agent tools.

Every handler delegates to an existing deterministic service. None of them
reimplement a KPI formula, a cleaning rule, a dashboard rule, or a report
layout. The registry is closed: an unknown name and ``apply_cleaning`` are
rejected before any work happens.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import UUID

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from ..core.errors import (
    AgentApplyForbiddenError,
    AgentBudgetExceededError,
    AgentInvalidOutputError,
    AgentNeedsInputError,
    AgentTimeoutError,
    AgentToolFailedError,
    AgentToolInvalidInputError,
    AgentToolUnknownError,
    AnalysisResultNotFoundError,
    AppError,
    DashboardNotFoundError,
    DashboardResultInvalidError,
    DatasetNotFoundError,
    DatasetNotReadyError,
    DatasetVersionNotFoundError,
    MetricsUnavailableError,
)
from ..db.models import AnalysisResult, Dataset, DatasetVersion
from ..db.repositories.analytics import AnalyticsRepository
from ..db.repositories.cleaning import CleaningRepository
from ..db.repositories.dashboards import DashboardRepository
from ..db.repositories.datasets import DatasetRepository
from ..db.repositories.profiles import ProfileRepository
from ..db.repositories.runs import RunRepository
from ..schemas.agent import (
    MAX_CLEANING_OPERATIONS,
    MAX_RESULT_IDS,
    MAX_TOOL_CALLS,
    NON_CALLABLE_ACTIONS,
    TOOL_NAMES,
    CalculateKpiCall,
    CalculateKpiToolResult,
    CleaningPreviewToolPayload,
    ComparePeriodsCall,
    ComparePeriodsToolResult,
    CreateDashboardSpecCall,
    CreateDashboardSpecToolResult,
    DashboardSpecToolPayload,
    DashboardSpecValidationToolPayload,
    GenerateReportCall,
    GenerateReportToolResult,
    GetSchemaCall,
    GetSchemaToolResult,
    GroupMetricCall,
    GroupMetricToolResult,
    PlanStep,
    PreviewCleaningCall,
    PreviewCleaningToolResult,
    ProfileDatasetCall,
    ProfileDatasetToolResult,
    ProfileToolPayload,
    ReportToolPayload,
    SchemaColumn,
    SchemaToolPayload,
    ToolCall,
    ToolName,
    ToolResult,
    ValidateDashboardSpecCall,
    ValidateDashboardSpecToolResult,
    ValidateDatasetCall,
    ValidateDatasetToolResult,
    ValidationToolPayload,
)
from ..schemas.analytics import (
    ComparisonRequest,
    MetricName,
    MetricQueryRequest,
    MetricsQueryResponse,
)
from ..schemas.cleaning import CleaningChangeSample, CleaningPreviewSummary
from ..schemas.dashboards import (
    DashboardSpec,
    DashboardSpecValidation,
    DashboardWidget,
    TableSource,
    WidgetType,
)
from ..schemas.mapping import CanonicalField, ConfirmedMapping
from ..schemas.profiles import DatasetProfile
from ..schemas.validation import DatasetValidationResponse
from ..services.analytics import build_metrics_response, normalize_table
from ..services.cleaning import CleaningRuleError, clean_table
from ..services.dashboards import validate_dashboard_spec
from ..services.mapping import mapping_from_json
from ..services.reports import build_owned_report
from ..services.storage import StorageAdapter
from ..services.validation import build_validation

_CANONICAL_FIELDS: tuple[CanonicalField, ...] = (
    "date",
    "revenue",
    "quantity",
    "unit_price",
    "order_id",
    "product",
    "category",
    "region",
)

_METRIC_LABELS: dict[MetricName, str] = {
    "revenue": "Revenue",
    "units_sold": "Units sold",
    "order_count": "Order count",
    "average_order_value": "Average order value",
}

_AGENT_ERRORS = (
    AgentApplyForbiddenError,
    AgentBudgetExceededError,
    AgentInvalidOutputError,
    AgentNeedsInputError,
    AgentTimeoutError,
    AgentToolInvalidInputError,
    AgentToolUnknownError,
)


@dataclass(frozen=True)
class ToolContext:
    """Everything one tool call may use, already scoped to one owner and dataset."""

    session: Session
    owner_id: UUID
    project_id: UUID
    dataset_id: UUID
    request_id: str
    storage: StorageAdapter
    remaining_tool_calls: int = MAX_TOOL_CALLS
    now: datetime = field(default_factory=lambda: datetime.now(UTC))


ToolHandler = Callable[[ToolContext, Any], ToolResult]

_TOOL_MODELS: dict[str, type[BaseModel]] = {
    "get_schema": GetSchemaCall,
    "profile_dataset": ProfileDatasetCall,
    "validate_dataset": ValidateDatasetCall,
    "preview_cleaning": PreviewCleaningCall,
    "calculate_kpi": CalculateKpiCall,
    "compare_periods": ComparePeriodsCall,
    "group_metric": GroupMetricCall,
    "create_dashboard_spec": CreateDashboardSpecCall,
    "validate_dashboard_spec": ValidateDashboardSpecCall,
    "generate_report": GenerateReportCall,
}

_TOOL_CALL_ADAPTER: TypeAdapter[ToolCall] = TypeAdapter(ToolCall)


def registered_tool_names() -> tuple[ToolName, ...]:
    """Return the closed list of agent-callable tool names."""

    return TOOL_NAMES


def parse_tool_call(tool: str, arguments: Mapping[str, Any]) -> ToolCall:
    """Validate one raw tool name and argument object against its schema."""

    if tool in NON_CALLABLE_ACTIONS:
        raise AgentApplyForbiddenError()
    if tool not in _TOOL_MODELS:
        raise AgentToolUnknownError()
    try:
        return _TOOL_CALL_ADAPTER.validate_python({"tool": tool, **arguments})
    except ValidationError as exc:
        raise AgentToolInvalidInputError(
            "The analysis plan supplied invalid tool arguments.",
            details={"fields": safe_validation_fields(exc)},
        ) from None


def parse_plan_step(step: Mapping[str, Any]) -> PlanStep:
    """Validate one raw plan step, including its discriminated tool call."""

    try:
        return PlanStep.model_validate(step)
    except ValidationError as exc:
        raise AgentToolInvalidInputError(
            "The analysis plan supplied an invalid step.",
            details={"fields": safe_validation_fields(exc)},
        ) from None


def execute_tool_call(context: ToolContext, call: ToolCall) -> ToolResult:
    """Execute one validated call through the closed registry.

    Ownership failures and unknown/forbidden tools propagate as their standard
    application errors so the route can return the usual envelope. Other
    expected failures become a safe ``AGENT_TOOL_FAILED`` error with no payload,
    and an unexpected exception never leaks a message or a stack trace.
    """

    if call.tool in NON_CALLABLE_ACTIONS:
        raise AgentApplyForbiddenError()
    handler = _HANDLERS.get(call.tool)
    if handler is None:
        raise AgentToolUnknownError()
    if context.remaining_tool_calls < 1:
        raise AgentBudgetExceededError("The analysis reached its tool-call budget.")
    call_dataset_id = getattr(call, "dataset_id", None)
    if call_dataset_id is not None and call_dataset_id != context.dataset_id:
        raise AgentToolInvalidInputError(
            "The tool call targeted a different dataset than this analysis."
        )
    try:
        return handler(context, call)
    except _AGENT_ERRORS:
        raise
    except AppError as exc:
        if exc.status_code == 404:
            raise
        raise AgentToolFailedError(exc.message) from None
    except Exception:
        raise AgentToolFailedError() from None


def safe_validation_fields(exc: ValidationError) -> list[dict[str, str]]:
    """Keep only location and error type; never echo untrusted input values."""

    fields: list[dict[str, str]] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error.get("loc", ()))
        fields.append(
            {
                "field": location or "arguments",
                "reason": str(error.get("type", "invalid")),
            }
        )
    return fields[:20]


def _resolve_dataset(
    context: ToolContext,
    version_id: UUID | None,
) -> tuple[Dataset, DatasetVersion]:
    """Resolve an owned dataset version or raise the standard 404 envelope."""

    if version_id is not None:
        resolved = DatasetRepository.get_dataset_version_for_owner(
            context.session,
            dataset_id=context.dataset_id,
            dataset_version_id=version_id,
            owner_id=context.owner_id,
        )
        if resolved is None:
            raise DatasetVersionNotFoundError()
    else:
        resolved = DatasetRepository.get_latest_version_for_owner(
            context.session,
            dataset_id=context.dataset_id,
            owner_id=context.owner_id,
        )
        if resolved is None:
            raise DatasetNotFoundError()
    dataset, version = resolved
    if dataset.project_id != context.project_id:
        raise DatasetNotFoundError()
    return dataset, version


def _read_table(context: ToolContext, version: DatasetVersion) -> pa.Table:
    if not version.parquet_storage_path:
        raise DatasetNotReadyError()
    try:
        content = context.storage.get(version.parquet_storage_path)
        return pq.read_table(BytesIO(content))
    except Exception:
        raise MetricsUnavailableError() from None


def _read_schema(context: ToolContext, version: DatasetVersion) -> pa.Schema:
    if not version.parquet_storage_path:
        raise DatasetNotReadyError()
    try:
        content = context.storage.get(version.parquet_storage_path)
        return pq.read_schema(BytesIO(content))
    except Exception:
        raise MetricsUnavailableError() from None


def _arrow_type_name(data_type: pa.DataType) -> str:
    if pa.types.is_boolean(data_type):
        return "boolean"
    if pa.types.is_integer(data_type):
        return "integer"
    if pa.types.is_floating(data_type) or pa.types.is_decimal(data_type):
        return "number"
    if pa.types.is_date(data_type) or pa.types.is_timestamp(data_type):
        return "date"
    return "string"


def _mapped_columns(mapping: ConfirmedMapping) -> dict[str, CanonicalField]:
    mapped: dict[str, CanonicalField] = {}
    for canonical in _CANONICAL_FIELDS:
        column = getattr(mapping, canonical)
        if isinstance(column, str) and column:
            mapped[column] = canonical
    return mapped


def _metric_limitations(response: MetricsQueryResponse) -> list[str]:
    if any(not metric.available for metric in response.metrics):
        return ["A metric is unavailable; its stored reason is shown instead of a value."]
    return []


def _metric_summary(response: MetricsQueryResponse) -> str:
    metric = response.metrics[0].metric
    return (
        f"Persisted {_METRIC_LABELS[metric].lower()} result "
        f"for dataset version {response.dataset_version}."
    )


def _run_metric_query(
    context: ToolContext,
    dataset: Dataset,
    version: DatasetVersion,
    request: MetricQueryRequest,
) -> tuple[MetricsQueryResponse, AnalysisResult]:
    table = _read_table(context, version)
    mapping, _schema_version, _confirmed_at = mapping_from_json(dataset.column_mapping)
    normalized = normalize_table(table, mapping)
    response = build_metrics_response(
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        dataset_version=version.version,
        version_kind=version.kind,
        table=normalized,
        request=request,
    )
    persisted = AnalyticsRepository.persist_query(
        context.session,
        dataset=dataset,
        version=version,
        payload=response.model_dump(mode="json"),
        metrics=list(request.metrics),
    )
    return (
        response.model_copy(
            update={"result_id": persisted.id, "computed_at": persisted.created_at}
        ),
        persisted,
    )


def schema_snapshot(context: ToolContext, version_id: UUID | None = None) -> SchemaToolPayload:
    """Return the bounded schema/mapping snapshot used by prompts and tools."""

    dataset, version = _resolve_dataset(context, version_id)
    schema = _read_schema(context, version)
    mapping, _schema_version, _confirmed_at = mapping_from_json(dataset.column_mapping)
    mapped = _mapped_columns(mapping)
    columns = [
        SchemaColumn(
            name=field.name,
            inferred_type=_arrow_type_name(field.type),
            mapped_field=mapped.get(field.name),
        )
        for field in schema
    ][:200]
    return SchemaToolPayload(
        dataset_id=dataset.id,
        version_id=version.id,
        version=version.version,
        version_kind=version.kind,
        row_count=version.row_count,
        mapping=mapping,
        columns=columns,
    )


def _get_schema(context: ToolContext, call: GetSchemaCall) -> GetSchemaToolResult:
    payload = schema_snapshot(context, call.version_id)
    return GetSchemaToolResult(
        tool="get_schema",
        status="ok",
        summary=f"Read {len(payload.columns)} columns from dataset version {payload.version}.",
        payload=payload,
    )


def _profile_dataset(context: ToolContext, call: ProfileDatasetCall) -> ProfileDatasetToolResult:
    dataset, version = _resolve_dataset(context, call.version_id)
    run = ProfileRepository.get_latest_run(context.session, dataset.id, context.owner_id)
    if run is None:
        raise AgentToolFailedError("No stored quality profile is available for this dataset.")
    if run.dataset_version_id is not None and run.dataset_version_id != version.id:
        raise AgentToolFailedError("The stored quality profile covers a different dataset version.")
    result = ProfileRepository.get_result_for_run(
        context.session,
        dataset_id=dataset.id,
        run_id=run.id,
        owner_id=context.owner_id,
    )
    if result is None:
        raise AgentToolFailedError("The stored quality profile could not be read for this dataset.")
    try:
        profile = DatasetProfile.model_validate(result.payload_json)
    except ValidationError:
        raise AgentToolFailedError("The stored quality profile is not readable.") from None
    payload = ProfileToolPayload(
        dataset_id=dataset.id,
        version_id=version.id,
        version=version.version,
        profile=profile,
    )
    return ProfileDatasetToolResult(
        tool="profile_dataset",
        status="ok",
        summary=f"Read the stored quality profile for dataset version {version.version}.",
        payload=payload,
        result_ids=[result.id],
    )


def _validate_dataset(context: ToolContext, call: ValidateDatasetCall) -> ValidateDatasetToolResult:
    dataset, version = _resolve_dataset(context, call.version_id)
    mapping, _schema_version, confirmed_at = mapping_from_json(dataset.column_mapping)
    column_types = _read_column_types(context, version)
    validation: DatasetValidationResponse = build_validation(
        dataset_id=dataset.id,
        version_id=version.id,
        version=version.version,
        version_kind=version.kind,
        row_count=version.row_count,
        mapping=mapping,
        mapping_confirmed=isinstance(confirmed_at, str) and bool(confirmed_at),
        column_types=column_types,
    )
    return ValidateDatasetToolResult(
        tool="validate_dataset",
        status="ok",
        summary=f"Checked dataset version {version.version} against the confirmed mapping.",
        payload=ValidationToolPayload(validation=validation),
    )


def _read_column_types(
    context: ToolContext, version: DatasetVersion
) -> dict[str, pa.DataType] | None:
    if not version.parquet_storage_path:
        return None
    try:
        schema = _read_schema(context, version)
    except AppError:
        return None
    return {field.name: field.type for field in schema}


def _preview_cleaning(context: ToolContext, call: PreviewCleaningCall) -> PreviewCleaningToolResult:
    dataset, version = _resolve_dataset(context, call.source_version_id)
    if not version.parquet_storage_path:
        raise DatasetNotReadyError()
    if len(call.plan.operations) > MAX_CLEANING_OPERATIONS:
        raise AgentToolInvalidInputError(
            f"At most {MAX_CLEANING_OPERATIONS} cleaning operations are allowed."
        )
    table = _read_table(context, version)
    try:
        result = clean_table(table, call.plan, allow_key_column_fill=True)
    except CleaningRuleError as exc:
        raise AgentToolInvalidInputError(exc.code) from None

    run = RunRepository.create_queued(
        context.session,
        dataset.project_id,
        context.owner_id,
        run_type="cleaning",
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        request_text="agent cleaning preview",
        plan_json={
            "plan": call.plan.model_dump(mode="json"),
            "source_version_id": str(version.id),
        },
    )
    if run is None:
        raise DatasetNotFoundError()
    RunRepository.mark_running(context.session, run.id, context.owner_id)
    preview = CleaningRepository.add_preview(
        context.session,
        dataset_id=dataset.id,
        run_id=run.id,
        payload={
            "summary": result.summary.model_dump(mode="json"),
            "requires_approval": result.requires_approval,
        },
    )
    RunRepository.mark_succeeded(
        context.session,
        run.id,
        context.owner_id,
        summary={
            "row_count": result.summary.row_count_after,
            "column_count": len(result.summary.column_names_after),
            "format": "cleaning_preview",
            "kind": "cleaning_preview",
        },
    )
    context.session.commit()
    context.session.refresh(preview)

    summary: CleaningPreviewSummary = result.summary
    labels: list[str] = []
    samples: list[CleaningChangeSample] = []
    for operation in summary.operations:
        for label in operation.anomaly_labels:
            if label not in labels and len(labels) < 20:
                labels.append(label)
        for sample in operation.samples:
            if len(samples) < 10:
                samples.append(sample)
    affected = max(
        (operation.affected_row_percent for operation in summary.operations),
        default=0.0,
    )
    payload = CleaningPreviewToolPayload(
        preview_id=preview.id,
        run_id=run.id,
        dataset_id=dataset.id,
        source_version_id=version.id,
        source_version=version.version,
        requires_approval=result.requires_approval,
        operation_count=len(summary.operations),
        row_count_before=summary.row_count_before,
        row_count_after=summary.row_count_after,
        affected_row_percent=affected,
        anomaly_labels=labels,
        samples=samples,
        created_at=run.created_at,
    )
    return PreviewCleaningToolResult(
        tool="preview_cleaning",
        status="ok",
        summary="Created a cleaning preview; it was not applied.",
        payload=payload,
        result_ids=[preview.id],
    )


def _calculate_kpi(context: ToolContext, call: CalculateKpiCall) -> CalculateKpiToolResult:
    dataset, version = _resolve_dataset(context, call.version_id)
    request = MetricQueryRequest(
        metrics=[call.metric],
        version_id=version.id,
        date_range=call.date_range,
        filters=call.filters,
        returns_policy=call.returns_policy,
    )
    response, persisted = _run_metric_query(context, dataset, version, request)
    return CalculateKpiToolResult(
        tool="calculate_kpi",
        status="ok",
        summary=_metric_summary(response),
        result=response,
        result_ids=[persisted.id],
        limitations=_metric_limitations(response),
    )


def _compare_periods(context: ToolContext, call: ComparePeriodsCall) -> ComparePeriodsToolResult:
    dataset, version = _resolve_dataset(context, call.version_id)
    request = MetricQueryRequest(
        metrics=[call.metric],
        version_id=version.id,
        filters=call.filters,
        group_by=call.dimension,
        compare=ComparisonRequest(
            period_a=call.period_a,
            period_b=call.period_b,
            allow_overlap=call.allow_overlap,
        ),
        returns_policy=call.returns_policy,
    )
    response, persisted = _run_metric_query(context, dataset, version, request)
    return ComparePeriodsToolResult(
        tool="compare_periods",
        status="ok",
        summary=_metric_summary(response),
        result=response,
        result_ids=[persisted.id],
        limitations=_metric_limitations(response),
    )


def _group_metric(context: ToolContext, call: GroupMetricCall) -> GroupMetricToolResult:
    dataset, version = _resolve_dataset(context, call.version_id)
    request = MetricQueryRequest(
        metrics=[call.metric],
        version_id=version.id,
        date_range=call.date_range,
        filters=call.filters,
        group_by=call.dimension,
        returns_policy=call.returns_policy,
    )
    response, persisted = _run_metric_query(context, dataset, version, request)
    return GroupMetricToolResult(
        tool="group_metric",
        status="ok",
        summary=_metric_summary(response),
        result=response,
        result_ids=[persisted.id],
        limitations=_metric_limitations(response),
    )


def _parse_metrics_result(result: AnalysisResult) -> MetricsQueryResponse:
    try:
        payload = MetricsQueryResponse.model_validate(result.payload_json)
    except ValidationError:
        raise DashboardResultInvalidError() from None
    if payload.dataset_id != result.dataset_id:
        raise DashboardResultInvalidError()
    return payload


def _owned_metrics_results(context: ToolContext, result_ids: list[UUID]) -> list[AnalysisResult]:
    results = DashboardRepository.get_metrics_results_for_owner(
        context.session,
        result_ids=result_ids,
        owner_id=context.owner_id,
    )
    ordered: list[AnalysisResult] = []
    for result_id in result_ids:
        result = results.get(result_id)
        if result is None or result.dataset_id != context.dataset_id:
            raise AnalysisResultNotFoundError()
        ordered.append(result)
    return ordered


def _draft_widget(
    payload: MetricsQueryResponse,
    result_id: UUID,
    index: int,
    preferred: list[WidgetType],
) -> DashboardWidget:
    metric = payload.metrics[0].metric
    has_series = any(item.metric == metric for item in payload.series or [])
    has_groups = any(item.metric == metric for item in payload.groups or [])
    has_comparison = payload.comparison is not None and any(
        item.metric == metric for item in payload.comparison.metrics
    )

    kind: WidgetType | None = None
    for candidate in preferred:
        if candidate == "line" and has_series:
            kind = "line"
            break
        if candidate == "bar" and has_groups:
            kind = "bar"
            break
        if candidate == "table" and (has_groups or has_series or has_comparison):
            kind = "table"
            break
        if candidate == "kpi":
            kind = "kpi"
            break
    if kind is None:
        if has_series:
            kind = "line"
        elif has_groups:
            kind = "bar"
        elif has_comparison:
            kind = "table"
        else:
            kind = "kpi"

    label = _METRIC_LABELS[metric]
    dimension = next(
        (item.dimension for item in payload.groups or [] if item.metric == metric),
        None,
    )
    if kind == "line":
        title = f"{label} trend"
    elif kind == "bar":
        title = f"{label} by {dimension}" if dimension is not None else f"{label} by group"
    elif kind == "table":
        title = f"{label} comparison" if has_comparison else f"{label} detail"
    else:
        title = label

    table_source: TableSource | None = None
    if kind == "table":
        if has_groups:
            table_source = "groups"
        elif has_series:
            table_source = "series"
        else:
            table_source = "comparison"

    return DashboardWidget(
        id=f"{kind}-{metric}-{index + 1}",
        type=kind,
        title=title,
        result_id=result_id,
        metric=metric,
        table_source=table_source,
    )


def _create_dashboard_spec(
    context: ToolContext, call: CreateDashboardSpecCall
) -> CreateDashboardSpecToolResult:
    results = _owned_metrics_results(context, call.analysis_result_ids)
    preferred = (
        list(call.layout_preferences.preferred_widget_types)
        if call.layout_preferences is not None
        else []
    )
    widgets: list[DashboardWidget] = []
    for index, result in enumerate(results):
        payload = _parse_metrics_result(result)
        widgets.append(_draft_widget(payload, result.id, index, preferred))
    spec = DashboardSpec(widgets=widgets)
    validation = validate_dashboard_spec(
        context.session,
        dataset_id=context.dataset_id,
        owner_id=context.owner_id,
        spec=spec,
    )
    title = call.layout_preferences.title if call.layout_preferences is not None else None
    summary = (
        f"Drafted '{title}' with {len(validation.spec.widgets)} widgets."
        if title
        else f"Drafted a dashboard spec with {len(validation.spec.widgets)} widgets."
    )
    return CreateDashboardSpecToolResult(
        tool="create_dashboard_spec",
        status="ok",
        summary=summary,
        payload=DashboardSpecToolPayload(
            spec=validation.spec,
            widget_count=len(validation.spec.widgets),
        ),
        result_ids=list(call.analysis_result_ids),
    )


def _validate_dashboard_spec(
    context: ToolContext, call: ValidateDashboardSpecCall
) -> ValidateDashboardSpecToolResult:
    validation: DashboardSpecValidation = validate_dashboard_spec(
        context.session,
        dataset_id=context.dataset_id,
        owner_id=context.owner_id,
        spec=call.spec,
    )
    result_ids: list[UUID] = []
    for widget in validation.spec.widgets:
        if widget.result_id not in result_ids and len(result_ids) < MAX_RESULT_IDS:
            result_ids.append(widget.result_id)
    return ValidateDashboardSpecToolResult(
        tool="validate_dashboard_spec",
        status="ok",
        summary=f"Validated {len(validation.widgets)} dashboard widgets.",
        payload=DashboardSpecValidationToolPayload(validation=validation),
        result_ids=result_ids,
    )


def _generate_report(context: ToolContext, call: GenerateReportCall) -> GenerateReportToolResult:
    row = DashboardRepository.get_for_owner(
        context.session,
        dashboard_id=call.dashboard_id,
        owner_id=context.owner_id,
    )
    if row is None:
        raise DashboardNotFoundError()
    dashboard, dataset = row
    if dataset.id != context.dataset_id or dashboard.project_id != context.project_id:
        raise DashboardNotFoundError()
    if call.analysis_result_ids:
        _owned_metrics_results(context, call.analysis_result_ids)
    try:
        spec = DashboardSpec.model_validate(dashboard.spec_json)
    except ValidationError:
        raise AgentToolFailedError("The saved dashboard specification is not readable.") from None

    report = build_owned_report(
        context.session,
        dashboard_id=dashboard.id,
        owner_id=context.owner_id,
        generated_at=context.now,
    )
    result_ids: list[UUID] = []
    for widget in spec.widgets:
        if widget.result_id not in result_ids and len(result_ids) < MAX_RESULT_IDS:
            result_ids.append(widget.result_id)
    return GenerateReportToolResult(
        tool="generate_report",
        status="ok",
        summary=f"Composed a persisted-data report for '{dashboard.title}'.",
        payload=ReportToolPayload(report=report),
        result_ids=result_ids,
    )


_HANDLERS: dict[str, ToolHandler] = {
    "get_schema": _get_schema,
    "profile_dataset": _profile_dataset,
    "validate_dataset": _validate_dataset,
    "preview_cleaning": _preview_cleaning,
    "calculate_kpi": _calculate_kpi,
    "compare_periods": _compare_periods,
    "group_metric": _group_metric,
    "create_dashboard_spec": _create_dashboard_spec,
    "validate_dashboard_spec": _validate_dashboard_spec,
    "generate_report": _generate_report,
}


__all__ = [
    "ToolContext",
    "ToolHandler",
    "execute_tool_call",
    "parse_plan_step",
    "parse_tool_call",
    "registered_tool_names",
]
