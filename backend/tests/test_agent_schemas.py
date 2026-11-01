"""Hand-built tests for the analysis-plan and registered-tool contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from app.core.errors import (
    AgentAnalysisNotFoundError,
    AgentApplyForbiddenError,
    AgentBudgetExceededError,
    AgentInvalidOutputError,
    AgentNeedsInputError,
    AgentPlanInvalidError,
    AgentTimeoutError,
    AgentToolFailedError,
    AgentToolInvalidInputError,
    AgentToolUnknownError,
)
from app.schemas.agent import (
    MAX_PLAN_STEPS,
    NON_CALLABLE_ACTIONS,
    TOOL_NAMES,
    AnalysisAnswer,
    AnalysisPlan,
    AnalysisRequest,
    CalculateKpiCall,
    CalculateKpiToolResult,
    CleaningPreviewToolPayload,
    ComparePeriodsCall,
    CreateDashboardSpecCall,
    CreateDashboardSpecToolResult,
    DashboardSpecToolPayload,
    GenerateReportCall,
    GetSchemaCall,
    GetSchemaToolResult,
    GroupMetricCall,
    LayoutPreferences,
    PreviewCleaningCall,
    SchemaColumn,
    SchemaToolPayload,
    ToolResult,
    is_registered_tool,
)
from app.schemas.analytics import MetricFilter, MetricResult, MetricsQueryResponse
from app.schemas.dashboards import DashboardSpec, DashboardWidget
from pydantic import TypeAdapter, ValidationError

DATASET_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
VERSION_ID = UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")
RESULT_ID = UUID("f1111111-1111-4111-8111-111111111111")
RESULT_ID_B = UUID("f2222222-2222-4222-8222-222222222222")
DASHBOARD_ID = UUID("d1111111-1111-4111-8111-111111111111")


def metrics_response(result_id: UUID | None = RESULT_ID) -> MetricsQueryResponse:
    return MetricsQueryResponse(
        result_id=result_id,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
        dataset_version=1,
        version_kind="raw",
        row_count=5,
        metric_version="1.0",
        anchor_date=None,
        date_range=None,
        filters=[],
        returns_policy="net",
        metrics=[
            MetricResult(
                metric="revenue",
                value=100.0,
                unit="currency",
                available=True,
            )
        ],
        assumptions=[],
        warnings=[],
        missing_fields=[],
    )


def calculate_call(**overrides: object) -> dict:
    payload = {
        "tool": "calculate_kpi",
        "dataset_id": str(DATASET_ID),
        "metric": "revenue",
    }
    payload.update(overrides)
    return payload


def step(step_number: int, call: dict, rationale: str = "Deterministic metric.") -> dict:
    return {"step_number": step_number, "call": call, "rationale": rationale}


def planned_plan(*steps: dict, **overrides: object) -> dict:
    payload = {
        "status": "planned",
        "objective": "Compare revenue for two months.",
        "steps": list(steps),
    }
    payload.update(overrides)
    return payload


def dashboard_spec() -> DashboardSpec:
    return DashboardSpec(
        widgets=[
            DashboardWidget(
                id="revenue-kpi",
                type="kpi",
                title="Revenue",
                result_id=RESULT_ID,
                metric="revenue",
            )
        ]
    )


def test_tool_names_are_unique_and_exclude_apply_cleaning() -> None:
    assert len(TOOL_NAMES) == 10
    assert len(set(TOOL_NAMES)) == len(TOOL_NAMES)
    assert "apply_cleaning" not in TOOL_NAMES
    assert "apply_cleaning" in NON_CALLABLE_ACTIONS
    assert is_registered_tool("calculate_kpi") is True
    assert is_registered_tool("apply_cleaning") is False
    assert is_registered_tool("run_sql") is False


def test_valid_plan_parses_and_serializes_deterministically() -> None:
    raw = planned_plan(
        step(1, calculate_call()),
        step(
            2,
            {
                "tool": "group_metric",
                "dataset_id": str(DATASET_ID),
                "metric": "revenue",
                "dimension": "category",
            },
        ),
        assumptions=["Revenue uses the confirmed mapping."],
        limitations=["The data cannot establish why revenue changed."],
    )

    plan = AnalysisPlan.model_validate(raw)

    assert plan.plan_version == 1
    assert plan.status == "planned"
    assert [item.step_number for item in plan.steps] == [1, 2]
    assert isinstance(plan.steps[0].call, CalculateKpiCall)
    assert isinstance(plan.steps[1].call, GroupMetricCall)
    assert plan.clarifying_question is None
    assert plan.model_dump_json() == AnalysisPlan.model_validate(raw).model_dump_json()


def test_needs_input_plan_requires_question_and_no_steps() -> None:
    plan = AnalysisPlan.model_validate(
        {
            "status": "needs_input",
            "objective": "Analyse revenue.",
            "clarifying_question": "Which date column should I use?",
            "required_inputs": ["date column"],
        }
    )
    assert plan.steps == []
    assert plan.clarifying_question == "Which date column should I use?"

    with pytest.raises(ValidationError, match="must not contain tool steps"):
        AnalysisPlan.model_validate(
            {
                "status": "needs_input",
                "objective": "Analyse revenue.",
                "steps": [step(1, calculate_call())],
                "clarifying_question": "Which date column should I use?",
            }
        )
    with pytest.raises(ValidationError, match="require a clarifying question"):
        AnalysisPlan.model_validate({"status": "needs_input", "objective": "Analyse revenue."})
    with pytest.raises(ValidationError, match="must not ask a clarifying question"):
        AnalysisPlan.model_validate(
            planned_plan(
                step(1, calculate_call()),
                clarifying_question="Should I continue?",
            )
        )
    with pytest.raises(ValidationError, match="at least one tool step"):
        AnalysisPlan.model_validate(planned_plan())


def test_plan_rejects_bad_step_order_duplicates_and_bounds() -> None:
    with pytest.raises(ValidationError, match="numbered 1..n"):
        AnalysisPlan.model_validate(
            planned_plan(
                step(2, calculate_call()),
                step(
                    1,
                    {
                        "tool": "group_metric",
                        "dataset_id": str(DATASET_ID),
                        "metric": "revenue",
                        "dimension": "category",
                    },
                ),
            )
        )

    with pytest.raises(ValidationError, match="must not repeat the same tool call"):
        AnalysisPlan.model_validate(
            planned_plan(step(1, calculate_call()), step(2, calculate_call()))
        )

    too_many = [
        step(index + 1, calculate_call(metric=metric))
        for index, metric in enumerate(
            ["revenue", "units_sold", "order_count", "average_order_value"]
        )
    ]
    assert len(AnalysisPlan.model_validate(planned_plan(*too_many)).steps) == 4

    with pytest.raises(ValidationError):
        AnalysisPlan.model_validate(
            planned_plan(*[step(index + 1, calculate_call()) for index in range(9)])
        )

    assert MAX_PLAN_STEPS == 8


def test_plan_rejects_unknown_tool_and_apply_cleaning() -> None:
    with pytest.raises(ValidationError, match="tool"):
        AnalysisPlan.model_validate(
            planned_plan(
                step(
                    1,
                    {"tool": "run_sql", "dataset_id": str(DATASET_ID), "query": "select 1"},
                )
            )
        )
    with pytest.raises(ValidationError, match="tool"):
        AnalysisPlan.model_validate(
            planned_plan(step(1, {"tool": "apply_cleaning", "dataset_id": str(DATASET_ID)}))
        )


def test_tool_calls_forbid_extra_and_unbounded_arguments() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        CalculateKpiCall.model_validate(calculate_call(sql="select * from sales"))
    with pytest.raises(ValidationError, match="Extra inputs"):
        CalculateKpiCall.model_validate(calculate_call(metrics=["revenue", "units_sold"]))
    with pytest.raises(ValidationError):
        CalculateKpiCall.model_validate(calculate_call(metric="profit"))

    filters = [
        {"field": field, "values": ["West"]}
        for field in ("category", "product", "region", "category", "product", "region")
    ]
    with pytest.raises(ValidationError):
        CalculateKpiCall.model_validate(calculate_call(filters=filters))
    with pytest.raises(ValidationError, match="filtered once"):
        CalculateKpiCall.model_validate(
            calculate_call(
                filters=[
                    {"field": "region", "values": ["West"]},
                    {"field": "region", "values": ["East"]},
                ]
            )
        )
    with pytest.raises(ValidationError):
        CalculateKpiCall.model_validate(
            calculate_call(
                date_range={
                    "kind": "absolute",
                    "start": "2026-02-01",
                    "end": "2026-01-01",
                }
            )
        )


def test_period_comparison_and_group_inputs_are_bounded() -> None:
    comparison = ComparePeriodsCall.model_validate(
        {
            "tool": "compare_periods",
            "dataset_id": str(DATASET_ID),
            "metric": "revenue",
            "period_a": {"kind": "absolute", "start": "2026-01-01", "end": "2026-01-31"},
            "period_b": {"kind": "absolute", "start": "2026-02-01", "end": "2026-02-28"},
            "dimension": "category",
            "filters": [{"field": "region", "values": ["West"]}],
        }
    )
    assert comparison.allow_overlap is False
    assert comparison.returns_policy == "net"

    with pytest.raises(ValidationError):
        GroupMetricCall.model_validate(
            {
                "tool": "group_metric",
                "dataset_id": str(DATASET_ID),
                "metric": "revenue",
                "dimension": "unknown",
            }
        )


def test_preview_cleaning_is_preview_only_and_bounded() -> None:
    call = PreviewCleaningCall.model_validate(
        {
            "tool": "preview_cleaning",
            "dataset_id": str(DATASET_ID),
            "plan": {
                "operations": [{"operation": "normalize_column_names"}],
                "key_columns": [],
            },
        }
    )
    assert call.plan.operations[0].operation == "normalize_column_names"

    with pytest.raises(ValidationError, match="at most 10 cleaning operations"):
        PreviewCleaningCall.model_validate(
            {
                "tool": "preview_cleaning",
                "dataset_id": str(DATASET_ID),
                "plan": {
                    "operations": [{"operation": "normalize_column_names"}] * 11,
                    "key_columns": [],
                },
            }
        )
    with pytest.raises(ValidationError, match="Extra inputs"):
        PreviewCleaningCall.model_validate(
            {
                "tool": "preview_cleaning",
                "dataset_id": str(DATASET_ID),
                "plan": {
                    "operations": [{"operation": "normalize_column_names"}],
                    "key_columns": [],
                },
                "apply": True,
            }
        )


def test_dashboard_and_report_inputs_bound_result_ids() -> None:
    draft = CreateDashboardSpecCall.model_validate(
        {
            "tool": "create_dashboard_spec",
            "analysis_result_ids": [str(RESULT_ID), str(RESULT_ID_B)],
            "layout_preferences": {"title": "Revenue", "preferred_widget_types": ["kpi", "line"]},
        }
    )
    assert isinstance(draft.layout_preferences, LayoutPreferences)
    assert draft.layout_preferences.title == "Revenue"

    with pytest.raises(ValidationError, match="unique"):
        CreateDashboardSpecCall.model_validate(
            {
                "tool": "create_dashboard_spec",
                "analysis_result_ids": [str(RESULT_ID), str(RESULT_ID)],
            }
        )
    with pytest.raises(ValidationError):
        CreateDashboardSpecCall.model_validate(
            {"tool": "create_dashboard_spec", "analysis_result_ids": []}
        )
    with pytest.raises(ValidationError):
        CreateDashboardSpecCall.model_validate(
            {
                "tool": "create_dashboard_spec",
                "analysis_result_ids": [str(uuid4()) for _ in range(13)],
            }
        )

    report = GenerateReportCall.model_validate(
        {
            "tool": "generate_report",
            "dashboard_id": str(DASHBOARD_ID),
            "analysis_result_ids": [str(RESULT_ID)],
        }
    )
    assert report.analysis_result_ids == [RESULT_ID]
    with pytest.raises(ValidationError, match="unique"):
        GenerateReportCall.model_validate(
            {
                "tool": "generate_report",
                "dashboard_id": str(DASHBOARD_ID),
                "analysis_result_ids": [str(RESULT_ID), str(RESULT_ID)],
            }
        )


def test_schema_call_and_result_round_trip() -> None:
    call = GetSchemaCall.model_validate(
        {"tool": "get_schema", "dataset_id": str(DATASET_ID), "version_id": str(VERSION_ID)}
    )
    assert call.version_id == VERSION_ID

    payload = SchemaToolPayload(
        dataset_id=DATASET_ID,
        version_id=VERSION_ID,
        version=1,
        version_kind="raw",
        row_count=5,
        columns=[SchemaColumn(name="Revenue", inferred_type="number", mapped_field="revenue")],
    )
    result = GetSchemaToolResult(
        tool="get_schema",
        status="ok",
        summary="Read the dataset schema.",
        payload=payload,
    )
    parsed = TypeAdapter(ToolResult).validate_python(result.model_dump(mode="json"))
    assert isinstance(parsed, GetSchemaToolResult)
    assert parsed.payload == payload


def test_result_status_requires_matching_error_and_payload() -> None:
    with pytest.raises(ValidationError, match="require a payload"):
        GetSchemaToolResult(tool="get_schema", status="ok", summary="Missing payload.")

    with pytest.raises(ValidationError, match="require an error"):
        GetSchemaToolResult(tool="get_schema", status="error", summary="Failed safely.")

    with pytest.raises(ValidationError, match="AGENT_NEEDS_INPUT"):
        GetSchemaToolResult(
            tool="get_schema",
            status="needs_input",
            summary="Needs a column.",
            error={
                "code": "AGENT_TOOL_FAILED",
                "message": "Missing column.",
                "next_step": "Confirm the date column.",
            },
        )

    error_result = GetSchemaToolResult(
        tool="get_schema",
        status="error",
        summary="The dataset is unavailable.",
        error={
            "code": "AGENT_TOOL_FAILED",
            "message": "The dataset artifact could not be read.",
            "next_step": "Retry the analysis.",
        },
    )
    assert error_result.payload is None
    assert error_result.error is not None

    with pytest.raises(ValidationError, match="must not carry a payload"):
        GetSchemaToolResult(
            tool="get_schema",
            status="error",
            summary="The dataset is unavailable.",
            payload=SchemaToolPayload(
                dataset_id=DATASET_ID,
                version_id=VERSION_ID,
                version=1,
                version_kind="raw",
                row_count=5,
                columns=[SchemaColumn(name="Revenue", inferred_type="number")],
            ),
            error={
                "code": "AGENT_TOOL_FAILED",
                "message": "The dataset artifact could not be read.",
                "next_step": "Retry the analysis.",
            },
        )


def test_metrics_result_requires_a_persisted_result_id() -> None:
    with pytest.raises(ValidationError, match="require a result_id"):
        CalculateKpiToolResult(
            tool="calculate_kpi",
            status="ok",
            summary="Revenue total.",
            result=metrics_response(result_id=None),
            result_ids=[],
        )

    with pytest.raises(ValidationError, match="include the persisted result_id"):
        CalculateKpiToolResult(
            tool="calculate_kpi",
            status="ok",
            summary="Revenue total.",
            result=metrics_response(),
            result_ids=[],
        )

    result = CalculateKpiToolResult(
        tool="calculate_kpi",
        status="ok",
        summary="Revenue total.",
        result=metrics_response(),
        result_ids=[RESULT_ID],
    )
    assert result.result is not None
    assert result.result.result_id == RESULT_ID


def test_unavailable_metric_is_preserved_without_a_substitute_value() -> None:
    payload = metrics_response()
    payload.metrics[0] = MetricResult(
        metric="revenue",
        value=None,
        unit="currency",
        available=False,
        reason_code="MISSING_FIELDS",
        reason="Revenue needs a mapped revenue or quantity and price column.",
    )
    result = CalculateKpiToolResult(
        tool="calculate_kpi",
        status="ok",
        summary="Revenue is unavailable with a stored reason.",
        result=payload,
        result_ids=[RESULT_ID],
    )
    assert result.result is not None
    assert result.result.metrics[0].value is None
    assert result.result.metrics[0].available is False
    assert result.result.metrics[0].reason_code == "MISSING_FIELDS"


def test_dashboard_spec_payload_matches_widget_count() -> None:
    payload = DashboardSpecToolPayload(spec=dashboard_spec(), widget_count=1)
    assert payload.widget_count == 1

    with pytest.raises(ValidationError, match="widget_count"):
        DashboardSpecToolPayload(spec=dashboard_spec(), widget_count=2)

    result = CreateDashboardSpecToolResult(
        tool="create_dashboard_spec",
        status="ok",
        summary="Drafted a one-widget spec.",
        payload=payload,
        result_ids=[RESULT_ID],
    )
    assert result.payload is not None
    assert result.payload.spec.spec_version == 1


def test_cleaning_preview_payload_is_bounded_and_not_applied() -> None:
    payload = CleaningPreviewToolPayload(
        preview_id=uuid4(),
        run_id=uuid4(),
        dataset_id=DATASET_ID,
        source_version_id=VERSION_ID,
        source_version=1,
        requires_approval=True,
        operation_count=1,
        row_count_before=5,
        row_count_after=4,
        affected_row_percent=20.0,
        anomaly_labels=["20% of rows would be removed"],
        samples=[],
        created_at=datetime.now(UTC),
    )
    assert payload.requires_approval is True
    assert payload.row_count_after == 4

    with pytest.raises(ValidationError):
        CleaningPreviewToolPayload(
            preview_id=uuid4(),
            run_id=uuid4(),
            dataset_id=DATASET_ID,
            source_version_id=VERSION_ID,
            source_version=1,
            requires_approval=True,
            operation_count=1,
            row_count_before=5,
            row_count_after=4,
            affected_row_percent=120.0,
            created_at=datetime.now(UTC),
        )


def test_answer_requires_evidence_for_success_and_question_for_needs_input() -> None:
    answer = AnalysisAnswer(
        status="succeeded",
        summary="Revenue was 100.00 in the stored result.",
        observations=[
            {
                "text": "Revenue totalled 100.00.",
                "result_ids": [str(RESULT_ID)],
                "metric": "revenue",
            }
        ],
        tool_results=[
            CalculateKpiToolResult(
                tool="calculate_kpi",
                status="ok",
                summary="Revenue total.",
                result=metrics_response(),
                result_ids=[RESULT_ID],
            )
        ],
    )
    assert answer.observations[0].result_ids == [RESULT_ID]

    with pytest.raises(ValidationError, match="at least one observation"):
        AnalysisAnswer(status="succeeded", summary="Revenue was 100.00.")

    with pytest.raises(ValidationError, match="require a clarifying question"):
        AnalysisAnswer(status="needs_input", summary="I need one detail.")

    with pytest.raises(ValidationError, match="must not report observations"):
        AnalysisAnswer(
            status="needs_input",
            summary="I need one detail.",
            clarifying_question="Which column holds the order date?",
            observations=[{"text": "Revenue was 100.00."}],
        )

    with pytest.raises(ValidationError, match="must not report observations"):
        AnalysisAnswer(
            status="failed",
            summary="The analysis failed.",
            observations=[{"text": "Revenue was 100.00."}],
        )


def test_analysis_request_is_clean_and_bounded() -> None:
    request = AnalysisRequest.model_validate({"request_text": "  Compare   revenue  "})
    assert request.request_text == "Compare revenue"

    with pytest.raises(ValidationError):
        AnalysisRequest.model_validate({"request_text": "   "})
    with pytest.raises(ValidationError):
        AnalysisRequest.model_validate({"request_text": "x" * 2_001})
    with pytest.raises(ValidationError, match="Extra inputs"):
        AnalysisRequest.model_validate({"request_text": "Revenue?", "sql": "select 1"})


def test_metric_filters_use_the_existing_bounded_type() -> None:
    call = CalculateKpiCall.model_validate(
        calculate_call(filters=[{"field": "region", "values": ["West", "East"]}])
    )
    assert isinstance(call.filters[0], MetricFilter)
    assert call.filters[0].values == ["West", "East"]


def test_agent_error_codes_and_statuses_are_stable() -> None:
    cases = [
        (AgentToolUnknownError(), 400, "AGENT_TOOL_UNKNOWN"),
        (AgentToolInvalidInputError("Bad arguments."), 400, "AGENT_TOOL_INVALID_INPUT"),
        (AgentPlanInvalidError("Bad plan."), 400, "AGENT_PLAN_INVALID"),
        (AgentBudgetExceededError("Too many calls."), 422, "AGENT_BUDGET_EXCEEDED"),
        (AgentTimeoutError(), 504, "AGENT_TIMEOUT"),
        (AgentInvalidOutputError(), 502, "AGENT_LLM_INVALID_OUTPUT"),
        (AgentNeedsInputError("Which column?"), 409, "AGENT_NEEDS_INPUT"),
        (AgentToolFailedError(), 502, "AGENT_TOOL_FAILED"),
        (AgentAnalysisNotFoundError(), 404, "AGENT_ANALYSIS_NOT_FOUND"),
        (AgentApplyForbiddenError(), 403, "AGENT_APPLY_FORBIDDEN"),
    ]
    for error, status_code, code in cases:
        assert error.status_code == status_code
        assert error.code == code
        assert error.next_step
