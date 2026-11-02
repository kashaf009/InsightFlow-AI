"""Typed contracts for the bounded analysis agent and its registered tools.

The LLM may only choose from ``TOOL_NAMES`` and only supply arguments that fit
these strict models. Tool payloads carry persisted deterministic results, never
raw rows, storage paths, or fabricated values.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .analytics import (
    DateRange,
    DimensionName,
    MetricFilter,
    MetricName,
    MetricsQueryResponse,
    ReturnsPolicy,
)
from .cleaning import CleaningChangeSample, CleaningPlan
from .dashboards import DashboardSpec, DashboardSpecValidation, WidgetType
from .mapping import CanonicalField, ConfirmedMapping
from .profiles import DatasetProfile
from .recommendations import RecommendationSet, unavailable_recommendations
from .reports import Report
from .validation import DatasetValidationResponse

PLAN_VERSION = 1
MAX_PLAN_STEPS = 8
MAX_TOOL_CALLS = 8
MAX_RESULT_IDS = 12
MAX_CLEANING_OPERATIONS = 10
MAX_TOOL_SUMMARY_CHARS = 600
MAX_ANALYSIS_SUMMARY_CHARS = 2_000
MAX_ANALYSIS_REQUEST_CHARS = 2_000
AGENT_TIMEOUT_SECONDS = 60

ToolName = Literal[
    "get_schema",
    "profile_dataset",
    "validate_dataset",
    "preview_cleaning",
    "calculate_kpi",
    "compare_periods",
    "group_metric",
    "create_dashboard_spec",
    "validate_dashboard_spec",
    "generate_report",
]

TOOL_NAMES: tuple[ToolName, ...] = (
    "get_schema",
    "profile_dataset",
    "validate_dataset",
    "preview_cleaning",
    "calculate_kpi",
    "compare_periods",
    "group_metric",
    "create_dashboard_spec",
    "validate_dashboard_spec",
    "generate_report",
)

# Actions that must never be reachable from a plan, even by name.
NON_CALLABLE_ACTIONS: tuple[str, ...] = ("apply_cleaning",)

AgentErrorCode = Literal[
    "AGENT_TOOL_UNKNOWN",
    "AGENT_TOOL_INVALID_INPUT",
    "AGENT_PLAN_INVALID",
    "AGENT_BUDGET_EXCEEDED",
    "AGENT_TIMEOUT",
    "AGENT_LLM_INVALID_OUTPUT",
    "AGENT_NEEDS_INPUT",
    "AGENT_TOOL_FAILED",
    "AGENT_ANALYSIS_NOT_FOUND",
    "AGENT_APPLY_FORBIDDEN",
]

PlanStatus = Literal["planned", "needs_input"]
ToolStatus = Literal["ok", "needs_input", "error"]
AnswerStatus = Literal["succeeded", "needs_input", "failed"]


def is_registered_tool(name: str) -> bool:
    """Return whether a name is one of the agent-callable tools."""

    return name in TOOL_NAMES


def _clean_text(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("text must not be empty")
    return normalized


def _unique_filter_fields(filters: list[MetricFilter]) -> list[MetricFilter]:
    fields = [item.field for item in filters]
    if len(fields) != len(set(fields)):
        raise ValueError("each dimension may be filtered once")
    return filters


def _unique_ids(ids: list[UUID] | None) -> list[UUID] | None:
    if ids is None:
        return None
    if len(ids) != len(set(ids)):
        raise ValueError("result IDs must be unique")
    return ids


class AnalysisRequest(BaseModel):
    """One natural-language question about an owned dataset."""

    model_config = ConfigDict(extra="forbid")

    request_text: str = Field(min_length=1, max_length=MAX_ANALYSIS_REQUEST_CHARS)
    version_id: UUID | None = None

    @field_validator("request_text")
    @classmethod
    def _clean_request(cls, value: str) -> str:
        return _clean_text(value)


class DatasetToolInput(BaseModel):
    """Shared bounded input for read-only dataset metadata tools."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    version_id: UUID | None = None


class PreviewCleaningToolInput(BaseModel):
    """Preview-only cleaning request; applying is never part of this contract."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    plan: CleaningPlan
    source_version_id: UUID | None = None

    @model_validator(mode="after")
    def _bounded_operations(self) -> PreviewCleaningToolInput:
        if len(self.plan.operations) > MAX_CLEANING_OPERATIONS:
            raise ValueError(f"at most {MAX_CLEANING_OPERATIONS} cleaning operations are allowed")
        return self


class CalculateKpiToolInput(BaseModel):
    """One metric over one owned dataset version."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    metric: MetricName
    version_id: UUID | None = None
    date_range: DateRange | None = None
    filters: list[MetricFilter] = Field(default_factory=list, max_length=5)
    returns_policy: ReturnsPolicy = "net"

    @field_validator("filters")
    @classmethod
    def _filters_are_unique(cls, value: list[MetricFilter]) -> list[MetricFilter]:
        return _unique_filter_fields(value)


class ComparePeriodsToolInput(BaseModel):
    """Two explicit periods for one metric and optional dimension."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    metric: MetricName
    period_a: DateRange
    period_b: DateRange
    dimension: DimensionName | None = None
    version_id: UUID | None = None
    filters: list[MetricFilter] = Field(default_factory=list, max_length=5)
    allow_overlap: bool = False
    returns_policy: ReturnsPolicy = "net"

    @field_validator("filters")
    @classmethod
    def _filters_are_unique(cls, value: list[MetricFilter]) -> list[MetricFilter]:
        return _unique_filter_fields(value)


class GroupMetricToolInput(BaseModel):
    """One metric grouped by one supported dimension."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    metric: MetricName
    dimension: DimensionName
    version_id: UUID | None = None
    date_range: DateRange | None = None
    filters: list[MetricFilter] = Field(default_factory=list, max_length=5)
    returns_policy: ReturnsPolicy = "net"

    @field_validator("filters")
    @classmethod
    def _filters_are_unique(cls, value: list[MetricFilter]) -> list[MetricFilter]:
        return _unique_filter_fields(value)


class LayoutPreferences(BaseModel):
    """Bounded presentation preferences for a draft dashboard spec."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=160)
    preferred_widget_types: list[WidgetType] = Field(default_factory=list, max_length=4)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        return None if value is None else _clean_text(value)

    @field_validator("preferred_widget_types")
    @classmethod
    def _unique_widget_types(cls, value: list[WidgetType]) -> list[WidgetType]:
        if len(value) != len(set(value)):
            raise ValueError("preferred widget types must be unique")
        return value


class CreateDashboardSpecToolInput(BaseModel):
    """Draft a dashboard spec from persisted analysis results."""

    model_config = ConfigDict(extra="forbid")

    analysis_result_ids: list[UUID] = Field(min_length=1, max_length=MAX_RESULT_IDS)
    layout_preferences: LayoutPreferences | None = None

    @field_validator("analysis_result_ids")
    @classmethod
    def _result_ids_are_unique(cls, value: list[UUID]) -> list[UUID]:
        _unique_ids(value)
        return value


class ValidateDashboardSpecToolInput(BaseModel):
    """Validate an existing draft against persisted results."""

    model_config = ConfigDict(extra="forbid")

    spec: DashboardSpec


class GenerateReportToolInput(BaseModel):
    """Compose a persisted-data report for one owned dashboard."""

    model_config = ConfigDict(extra="forbid")

    dashboard_id: UUID
    analysis_result_ids: list[UUID] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_RESULT_IDS,
    )

    @field_validator("analysis_result_ids")
    @classmethod
    def _result_ids_are_unique(cls, value: list[UUID] | None) -> list[UUID] | None:
        return _unique_ids(value)


class GetSchemaCall(DatasetToolInput):
    """A plan step that reads dataset schema and mapping."""

    tool: Literal["get_schema"]


class ProfileDatasetCall(DatasetToolInput):
    """A plan step that reads the persisted dataset profile."""

    tool: Literal["profile_dataset"]


class ValidateDatasetCall(DatasetToolInput):
    """A plan step that reads persisted validation checks."""

    tool: Literal["validate_dataset"]


class PreviewCleaningCall(PreviewCleaningToolInput):
    """A plan step that creates a cleaning preview without applying it."""

    tool: Literal["preview_cleaning"]


class CalculateKpiCall(CalculateKpiToolInput):
    """A plan step that persists one metric result."""

    tool: Literal["calculate_kpi"]


class ComparePeriodsCall(ComparePeriodsToolInput):
    """A plan step that persists one period comparison."""

    tool: Literal["compare_periods"]


class GroupMetricCall(GroupMetricToolInput):
    """A plan step that persists one grouped metric result."""

    tool: Literal["group_metric"]


class CreateDashboardSpecCall(CreateDashboardSpecToolInput):
    """A plan step that drafts a dashboard spec."""

    tool: Literal["create_dashboard_spec"]


class ValidateDashboardSpecCall(ValidateDashboardSpecToolInput):
    """A plan step that validates a dashboard spec draft."""

    tool: Literal["validate_dashboard_spec"]


class GenerateReportCall(GenerateReportToolInput):
    """A plan step that composes a persisted-data report."""

    tool: Literal["generate_report"]


ToolCall = Annotated[
    GetSchemaCall
    | ProfileDatasetCall
    | ValidateDatasetCall
    | PreviewCleaningCall
    | CalculateKpiCall
    | ComparePeriodsCall
    | GroupMetricCall
    | CreateDashboardSpecCall
    | ValidateDashboardSpecCall
    | GenerateReportCall,
    Field(discriminator="tool"),
]


class PlanStep(BaseModel):
    """One numbered, justified registered tool call."""

    model_config = ConfigDict(extra="forbid")

    step_number: int = Field(ge=1, le=MAX_PLAN_STEPS)
    call: ToolCall
    rationale: str = Field(min_length=1, max_length=300)

    @field_validator("rationale")
    @classmethod
    def _clean_rationale(cls, value: str) -> str:
        return _clean_text(value)


def _call_key(call: ToolCall) -> str:
    return json.dumps(call.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))


class AnalysisPlan(BaseModel):
    """The bounded plan the orchestrator may execute."""

    model_config = ConfigDict(extra="forbid")

    plan_version: Literal[1] = PLAN_VERSION
    status: PlanStatus = "planned"
    objective: str = Field(min_length=1, max_length=500)
    steps: list[PlanStep] = Field(default_factory=list, max_length=MAX_PLAN_STEPS)
    required_inputs: list[str] = Field(default_factory=list, max_length=10)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    limitations: list[str] = Field(default_factory=list, max_length=10)
    clarifying_question: str | None = Field(default=None, min_length=1, max_length=500)

    @field_validator("objective")
    @classmethod
    def _clean_objective(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("clarifying_question")
    @classmethod
    def _clean_question(cls, value: str | None) -> str | None:
        return None if value is None else _clean_text(value)

    @model_validator(mode="after")
    def _consistent_plan(self) -> AnalysisPlan:
        numbers = [step.step_number for step in self.steps]
        if numbers != list(range(1, len(numbers) + 1)):
            raise ValueError("plan steps must be numbered 1..n in order")
        keys = [_call_key(step.call) for step in self.steps]
        if len(keys) != len(set(keys)):
            raise ValueError("plan steps must not repeat the same tool call")

        if self.status == "needs_input":
            if self.steps:
                raise ValueError("needs_input plans must not contain tool steps")
            if self.clarifying_question is None:
                raise ValueError("needs_input plans require a clarifying question")
        else:
            if not self.steps:
                raise ValueError("planned analyses require at least one tool step")
            if self.clarifying_question is not None:
                raise ValueError("planned analyses must not ask a clarifying question")
        return self


class ToolError(BaseModel):
    """A stable, user-safe tool failure or clarification reason."""

    model_config = ConfigDict(extra="forbid")

    code: AgentErrorCode
    message: str = Field(min_length=1, max_length=300)
    next_step: str = Field(min_length=1, max_length=300)

    @field_validator("message", "next_step")
    @classmethod
    def _clean_text_field(cls, value: str) -> str:
        return _clean_text(value)


class ToolResultBase(BaseModel):
    """Shared envelope for every tool result."""

    model_config = ConfigDict(extra="forbid")

    status: ToolStatus
    summary: str = Field(min_length=1, max_length=MAX_TOOL_SUMMARY_CHARS)
    result_ids: list[UUID] = Field(default_factory=list, max_length=MAX_RESULT_IDS)
    limitations: list[str] = Field(default_factory=list, max_length=10)
    error: ToolError | None = None

    @field_validator("summary")
    @classmethod
    def _clean_summary(cls, value: str) -> str:
        return _clean_text(value)

    @model_validator(mode="after")
    def _error_matches_status(self) -> ToolResultBase:
        if self.status == "ok":
            if self.error is not None:
                raise ValueError("ok tool results must not carry an error")
        else:
            if self.error is None:
                raise ValueError("non-ok tool results require an error")
            if self.status == "needs_input" and self.error.code != "AGENT_NEEDS_INPUT":
                raise ValueError("needs_input results require the AGENT_NEEDS_INPUT code")
            if self.status == "error" and self.error.code == "AGENT_NEEDS_INPUT":
                raise ValueError("error results must use a failure code")
        return self


def _check_payload(status: ToolStatus, payload: object | None, name: str) -> None:
    if status == "ok" and payload is None:
        raise ValueError(f"{name} results require a payload when status is ok")
    if status != "ok" and payload is not None:
        raise ValueError(f"{name} results must not carry a payload unless status is ok")


def _check_persisted_metrics(
    status: ToolStatus,
    result: MetricsQueryResponse | None,
    result_ids: list[UUID],
) -> None:
    if status != "ok" or result is None:
        return
    if result.result_id is None:
        raise ValueError("persisted metrics results require a result_id")
    if result.result_id not in result_ids:
        raise ValueError("result_ids must include the persisted result_id")


class SchemaColumn(BaseModel):
    """One bounded column summary safe to send to the model."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    inferred_type: str = Field(min_length=1, max_length=50)
    mapped_field: CanonicalField | None = None


class SchemaToolPayload(BaseModel):
    """Dataset schema, version metadata, and confirmed mapping."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    version_id: UUID
    version: int = Field(ge=1)
    version_kind: str = Field(min_length=1, max_length=20)
    row_count: int = Field(ge=0)
    mapping: ConfirmedMapping | None = None
    columns: list[SchemaColumn] = Field(min_length=1, max_length=200)


class ProfileToolPayload(BaseModel):
    """The persisted deterministic dataset profile."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    version_id: UUID
    version: int = Field(ge=1)
    profile: DatasetProfile


class ValidationToolPayload(BaseModel):
    """Persisted deterministic validation checks."""

    model_config = ConfigDict(extra="forbid")

    validation: DatasetValidationResponse


class CleaningPreviewToolPayload(BaseModel):
    """A bounded cleaning preview that was never applied."""

    model_config = ConfigDict(extra="forbid")

    preview_id: UUID
    run_id: UUID
    dataset_id: UUID
    source_version_id: UUID
    source_version: int = Field(ge=1)
    requires_approval: bool
    operation_count: int = Field(ge=0, le=MAX_CLEANING_OPERATIONS)
    row_count_before: int = Field(ge=0)
    row_count_after: int = Field(ge=0)
    affected_row_percent: float = Field(ge=0, le=100)
    anomaly_labels: list[str] = Field(default_factory=list, max_length=20)
    samples: list[CleaningChangeSample] = Field(default_factory=list, max_length=10)
    created_at: datetime


class DashboardSpecToolPayload(BaseModel):
    """A draft dashboard spec; it is not persisted by this tool."""

    model_config = ConfigDict(extra="forbid")

    spec: DashboardSpec
    widget_count: int = Field(ge=1, le=12)

    @model_validator(mode="after")
    def _widget_count_matches(self) -> DashboardSpecToolPayload:
        if self.widget_count != len(self.spec.widgets):
            raise ValueError("widget_count must match the spec widget count")
        return self


class DashboardSpecValidationToolPayload(BaseModel):
    """Normalized spec plus per-widget resolution summaries."""

    model_config = ConfigDict(extra="forbid")

    validation: DashboardSpecValidation


class ReportToolPayload(BaseModel):
    """The persisted-data report for one owned dashboard."""

    model_config = ConfigDict(extra="forbid")

    report: Report


class GetSchemaToolResult(ToolResultBase):
    """Result of ``get_schema``."""

    tool: Literal["get_schema"]
    payload: SchemaToolPayload | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> GetSchemaToolResult:
        _check_payload(self.status, self.payload, "get_schema")
        return self


class ProfileDatasetToolResult(ToolResultBase):
    """Result of ``profile_dataset``."""

    tool: Literal["profile_dataset"]
    payload: ProfileToolPayload | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> ProfileDatasetToolResult:
        _check_payload(self.status, self.payload, "profile_dataset")
        return self


class ValidateDatasetToolResult(ToolResultBase):
    """Result of ``validate_dataset``."""

    tool: Literal["validate_dataset"]
    payload: ValidationToolPayload | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> ValidateDatasetToolResult:
        _check_payload(self.status, self.payload, "validate_dataset")
        return self


class PreviewCleaningToolResult(ToolResultBase):
    """Result of ``preview_cleaning``."""

    tool: Literal["preview_cleaning"]
    payload: CleaningPreviewToolPayload | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> PreviewCleaningToolResult:
        _check_payload(self.status, self.payload, "preview_cleaning")
        return self


class CalculateKpiToolResult(ToolResultBase):
    """Result of ``calculate_kpi``."""

    tool: Literal["calculate_kpi"]
    result: MetricsQueryResponse | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> CalculateKpiToolResult:
        _check_payload(self.status, self.result, "calculate_kpi")
        _check_persisted_metrics(self.status, self.result, self.result_ids)
        return self


class ComparePeriodsToolResult(ToolResultBase):
    """Result of ``compare_periods``."""

    tool: Literal["compare_periods"]
    result: MetricsQueryResponse | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> ComparePeriodsToolResult:
        _check_payload(self.status, self.result, "compare_periods")
        _check_persisted_metrics(self.status, self.result, self.result_ids)
        return self


class GroupMetricToolResult(ToolResultBase):
    """Result of ``group_metric``."""

    tool: Literal["group_metric"]
    result: MetricsQueryResponse | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> GroupMetricToolResult:
        _check_payload(self.status, self.result, "group_metric")
        _check_persisted_metrics(self.status, self.result, self.result_ids)
        return self


class CreateDashboardSpecToolResult(ToolResultBase):
    """Result of ``create_dashboard_spec``."""

    tool: Literal["create_dashboard_spec"]
    payload: DashboardSpecToolPayload | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> CreateDashboardSpecToolResult:
        _check_payload(self.status, self.payload, "create_dashboard_spec")
        return self


class ValidateDashboardSpecToolResult(ToolResultBase):
    """Result of ``validate_dashboard_spec``."""

    tool: Literal["validate_dashboard_spec"]
    payload: DashboardSpecValidationToolPayload | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> ValidateDashboardSpecToolResult:
        _check_payload(self.status, self.payload, "validate_dashboard_spec")
        return self


class GenerateReportToolResult(ToolResultBase):
    """Result of ``generate_report``."""

    tool: Literal["generate_report"]
    payload: ReportToolPayload | None = None

    @model_validator(mode="after")
    def _payload_matches(self) -> GenerateReportToolResult:
        _check_payload(self.status, self.payload, "generate_report")
        return self


ToolResult = Annotated[
    GetSchemaToolResult
    | ProfileDatasetToolResult
    | ValidateDatasetToolResult
    | PreviewCleaningToolResult
    | CalculateKpiToolResult
    | ComparePeriodsToolResult
    | GroupMetricToolResult
    | CreateDashboardSpecToolResult
    | ValidateDashboardSpecToolResult
    | GenerateReportToolResult,
    Field(discriminator="tool"),
]


class AnalysisObservation(BaseModel):
    """One statement in the answer, with the persisted results behind it."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=500)
    result_ids: list[UUID] = Field(default_factory=list, max_length=MAX_RESULT_IDS)
    metric: MetricName | None = None

    @field_validator("text")
    @classmethod
    def _clean_observation(cls, value: str) -> str:
        return _clean_text(value)


class AnalysisAnswerDraft(BaseModel):
    """The model-authored part of an answer.

    Tool results are attached by the orchestrator from what actually executed,
    so the model cannot invent a result or a persisted ID.
    """

    model_config = ConfigDict(extra="forbid")

    status: AnswerStatus
    summary: str = Field(min_length=1, max_length=MAX_ANALYSIS_SUMMARY_CHARS)
    observations: list[AnalysisObservation] = Field(default_factory=list, max_length=12)
    clarifying_question: str | None = Field(default=None, min_length=1, max_length=500)
    missing_data: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("summary")
    @classmethod
    def _clean_summary(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("clarifying_question")
    @classmethod
    def _clean_question(cls, value: str | None) -> str | None:
        return None if value is None else _clean_text(value)

    @model_validator(mode="after")
    def _consistent_answer(self) -> AnalysisAnswerDraft:
        if self.status == "succeeded":
            if not self.observations:
                raise ValueError("succeeded answers require at least one observation")
            if self.clarifying_question is not None:
                raise ValueError("succeeded answers must not ask a clarifying question")
        elif self.status == "needs_input":
            if self.clarifying_question is None:
                raise ValueError("needs_input answers require a clarifying question")
            if self.observations:
                raise ValueError("needs_input answers must not report observations")
        else:
            if self.observations:
                raise ValueError("failed answers must not report observations")
            if self.clarifying_question is not None:
                raise ValueError("failed answers must not ask a clarifying question")
        return self


class AnalysisAnswer(AnalysisAnswerDraft):
    """The final structured answer returned to the workspace."""

    answer_version: Literal[1] = 1
    tool_results: list[ToolResult] = Field(default_factory=list, max_length=MAX_TOOL_CALLS)
    recommendations: RecommendationSet = Field(default_factory=unavailable_recommendations)


__all__ = [
    "AGENT_TIMEOUT_SECONDS",
    "MAX_ANALYSIS_REQUEST_CHARS",
    "MAX_ANALYSIS_SUMMARY_CHARS",
    "MAX_CLEANING_OPERATIONS",
    "MAX_PLAN_STEPS",
    "MAX_RESULT_IDS",
    "MAX_TOOL_CALLS",
    "MAX_TOOL_SUMMARY_CHARS",
    "NON_CALLABLE_ACTIONS",
    "PLAN_VERSION",
    "TOOL_NAMES",
    "AgentErrorCode",
    "AnalysisAnswer",
    "AnalysisAnswerDraft",
    "AnalysisObservation",
    "AnalysisPlan",
    "AnalysisRequest",
    "AnswerStatus",
    "CalculateKpiCall",
    "CalculateKpiToolInput",
    "CalculateKpiToolResult",
    "CleaningPreviewToolPayload",
    "ComparePeriodsCall",
    "ComparePeriodsToolInput",
    "ComparePeriodsToolResult",
    "CreateDashboardSpecCall",
    "CreateDashboardSpecToolInput",
    "CreateDashboardSpecToolResult",
    "DashboardSpecToolPayload",
    "DashboardSpecValidationToolPayload",
    "DatasetToolInput",
    "GenerateReportCall",
    "GenerateReportToolInput",
    "GenerateReportToolResult",
    "GetSchemaCall",
    "GetSchemaToolResult",
    "GroupMetricCall",
    "GroupMetricToolInput",
    "GroupMetricToolResult",
    "LayoutPreferences",
    "PlanStatus",
    "PlanStep",
    "PreviewCleaningCall",
    "PreviewCleaningToolInput",
    "PreviewCleaningToolResult",
    "ProfileDatasetCall",
    "ProfileDatasetToolResult",
    "ProfileToolPayload",
    "ReportToolPayload",
    "SchemaColumn",
    "SchemaToolPayload",
    "ToolCall",
    "ToolError",
    "ToolName",
    "ToolResult",
    "ToolResultBase",
    "ToolStatus",
    "ValidateDashboardSpecCall",
    "ValidateDashboardSpecToolInput",
    "ValidateDashboardSpecToolResult",
    "ValidateDatasetCall",
    "ValidateDatasetToolResult",
    "ValidationToolPayload",
    "is_registered_tool",
]
