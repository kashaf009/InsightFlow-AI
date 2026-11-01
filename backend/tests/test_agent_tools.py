"""Closed registry, owner scoping, and deterministic execution for agent tools."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from io import BytesIO, StringIO
from types import SimpleNamespace
from uuid import UUID

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from app.core.errors import (
    AgentApplyForbiddenError,
    AgentBudgetExceededError,
    AgentToolFailedError,
    AgentToolInvalidInputError,
    AgentToolUnknownError,
    AnalysisResultNotFoundError,
    DashboardNotFoundError,
    DatasetNotFoundError,
    DatasetVersionNotFoundError,
    MetricsUnavailableError,
)
from app.db.base import Base
from app.db.models import AnalysisResult, Dashboard, Dataset, DatasetVersion, Project, Run
from app.schemas.agent import (
    MAX_TOOL_CALLS,
    TOOL_NAMES,
    CalculateKpiCall,
    GetSchemaCall,
    PlanStep,
    ToolCall,
)
from app.schemas.mapping import ConfirmedMapping
from app.schemas.profiles import DatasetProfile, ProfileColumn
from app.services import agent_tools
from app.services.agent_tools import (
    ToolContext,
    execute_tool_call,
    parse_plan_step,
    parse_tool_call,
    registered_tool_names,
)
from app.services.mapping import mapping_to_json
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from phase5_fixtures import PHASE5_MAPPING, PHASE5_SALES_CSV

USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PROJECT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
DATASET_A = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
DATASET_A2 = UUID("cdcdcdcd-cdcd-4dcd-8dcd-cdcdcdcdcdcd")
DATASET_B = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")
VERSION_A = UUID("e1111111-1111-4111-8111-111111111111")
VERSION_A2 = UUID("e2222222-2222-4222-8222-222222222222")
VERSION_B = UUID("e3333333-3333-4333-8333-333333333333")
PROFILE_RUN_A = UUID("f1111111-1111-4111-8111-111111111111")
PROFILE_RESULT_A = UUID("f2222222-2222-4222-8222-222222222222")
RESULT_A = UUID("f3333333-3333-4333-8333-333333333333")
RESULT_A2 = UUID("f4444444-4444-4444-8444-444444444444")
RESULT_B = UUID("f5555555-5555-4555-8555-555555555555")
DASHBOARD_A = UUID("a1111111-1111-4111-8111-111111111111")
DASHBOARD_B = UUID("a2222222-2222-4222-8222-222222222222")
CONFIRMED_AT = "2026-10-30T10:00:00+00:00"
PARQUET_A = "projects/a/datasets/data/derived/v1/data.parquet"
PARQUET_A2 = "projects/a/datasets/data/derived/v2/data.parquet"
PARQUET_B = "projects/b/datasets/data/derived/v1/data.parquet"


class MemoryStorage:
    """In-memory stand-in for the private object store."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def exists(self, key: str) -> bool:
        return key in self.objects


def table_from_csv(content: bytes) -> pa.Table:
    parsed = list(csv.DictReader(StringIO(content.decode("utf-8"))))
    columns = {
        name: [row[name] if row[name].strip() else None for row in parsed] for name in parsed[0]
    }
    return pa.table(columns)


def parquet_from_csv(content: bytes) -> bytes:
    output = BytesIO()
    pq.write_table(table_from_csv(content), output, compression="snappy", use_dictionary=False)
    return output.getvalue()


def profile_payload() -> dict:
    return DatasetProfile(
        row_count=12,
        column_count=8,
        missing_value_count=2,
        missing_value_percent=2.08,
        duplicate_row_count=1,
        columns=[
            ProfileColumn(
                name="order_id",
                position=1,
                inferred_type="string",
                non_null_count=12,
                missing_count=0,
                missing_percent=0.0,
                distinct_count=11,
            )
        ],
        anomalies=[],
    ).model_dump(mode="json")


def metrics_payload(dataset_id: UUID, result_id: UUID) -> dict:
    """Minimal persisted metrics payload with only a KPI block."""

    return {
        "result_id": str(result_id),
        "dataset_id": str(dataset_id),
        "dataset_version_id": str(VERSION_A),
        "dataset_version": 1,
        "version_kind": "raw",
        "row_count": 12,
        "metric_version": "1.0",
        "computed_at": None,
        "anchor_date": "2026-05-25",
        "date_range": {
            "kind": "full",
            "start": "2026-01-05",
            "end": "2026-05-25",
            "unit": None,
            "count": None,
            "offset": None,
        },
        "filters": [],
        "returns_policy": "net",
        "metrics": [
            {
                "metric": "revenue",
                "value": 865.5,
                "unit": "currency",
                "available": True,
                "reason_code": None,
                "reason": None,
            }
        ],
        "assumptions": ["Returns are net-included."],
        "warnings": [],
        "missing_fields": [],
    }


def kpi_widget(result_id: UUID = RESULT_A, widget_id: str = "revenue-kpi") -> dict:
    return {
        "id": widget_id,
        "type": "kpi",
        "title": "Revenue",
        "result_id": str(result_id),
        "metric": "revenue",
    }


@pytest.fixture
def agent_env() -> Iterator[tuple[Session, MemoryStorage]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    storage = MemoryStorage()
    parquet = parquet_from_csv(PHASE5_SALES_CSV)
    storage.objects[PARQUET_A] = parquet
    storage.objects[PARQUET_A2] = parquet
    storage.objects[PARQUET_B] = parquet

    session.add_all(
        [
            Project(id=PROJECT_A, owner_id=USER_A, name="Sales"),
            Project(id=PROJECT_B, owner_id=USER_B, name="Foreign"),
            Dataset(
                id=DATASET_A,
                project_id=PROJECT_A,
                name="Sales data",
                source_filename="sales.csv",
                original_storage_path="private/raw/a.csv",
                row_count=12,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            Dataset(
                id=DATASET_A2,
                project_id=PROJECT_A,
                name="Other sales",
                source_filename="other.csv",
                original_storage_path="private/raw/a2.csv",
                row_count=12,
                column_count=8,
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            Dataset(
                id=DATASET_B,
                project_id=PROJECT_B,
                name="Foreign data",
                source_filename="foreign.csv",
                original_storage_path="private/raw/b.csv",
                row_count=12,
                column_count=8,
            ),
            DatasetVersion(
                id=VERSION_A,
                dataset_id=DATASET_A,
                version=1,
                kind="raw",
                storage_path="private/raw/a.csv",
                parquet_storage_path=PARQUET_A,
                row_count=12,
            ),
            DatasetVersion(
                id=VERSION_A2,
                dataset_id=DATASET_A,
                version=2,
                kind="cleaned",
                storage_path=PARQUET_A2,
                parquet_storage_path=PARQUET_A2,
                parent_version_id=VERSION_A,
                row_count=12,
            ),
            DatasetVersion(
                id=VERSION_B,
                dataset_id=DATASET_B,
                version=1,
                kind="raw",
                storage_path="private/raw/b.csv",
                parquet_storage_path=PARQUET_B,
                row_count=12,
            ),
            Run(
                id=PROFILE_RUN_A,
                project_id=PROJECT_A,
                dataset_id=DATASET_A,
                dataset_version_id=VERSION_A,
                run_type="profiling",
                status="succeeded",
            ),
            AnalysisResult(
                id=PROFILE_RESULT_A,
                run_id=PROFILE_RUN_A,
                dataset_id=DATASET_A,
                result_type="profile",
                payload_json=profile_payload(),
            ),
            AnalysisResult(
                id=RESULT_A,
                dataset_id=DATASET_A,
                result_type="metrics_query",
                payload_json=metrics_payload(DATASET_A, RESULT_A),
            ),
            AnalysisResult(
                id=RESULT_A2,
                dataset_id=DATASET_A2,
                result_type="metrics_query",
                payload_json=metrics_payload(DATASET_A2, RESULT_A2),
            ),
            AnalysisResult(
                id=RESULT_B,
                dataset_id=DATASET_B,
                result_type="metrics_query",
                payload_json=metrics_payload(DATASET_B, RESULT_B),
            ),
            Dashboard(
                id=DASHBOARD_A,
                project_id=PROJECT_A,
                dataset_id=DATASET_A,
                title="Executive revenue",
                spec_json={"spec_version": 1, "widgets": [kpi_widget()]},
            ),
            Dashboard(
                id=DASHBOARD_B,
                project_id=PROJECT_B,
                dataset_id=DATASET_B,
                title="Foreign dashboard",
                spec_json={"spec_version": 1, "widgets": [kpi_widget(RESULT_B)]},
            ),
        ]
    )
    session.commit()
    yield session, storage
    session.close()
    engine.dispose()


def context(
    session: Session,
    storage: MemoryStorage,
    *,
    owner_id: UUID = USER_A,
    project_id: UUID = PROJECT_A,
    dataset_id: UUID = DATASET_A,
    remaining_tool_calls: int = MAX_TOOL_CALLS,
) -> ToolContext:
    return ToolContext(
        session=session,
        owner_id=owner_id,
        project_id=project_id,
        dataset_id=dataset_id,
        request_id="req-agent-tools",
        storage=storage,
        remaining_tool_calls=remaining_tool_calls,
    )


def dataset_call(tool: str, **extra: object) -> ToolCall:
    return parse_tool_call(tool, {"dataset_id": str(DATASET_A), **extra})


def test_registry_is_closed_and_excludes_apply_cleaning() -> None:
    names = registered_tool_names()

    assert names == TOOL_NAMES
    assert len(names) == len(set(names)) == 10
    assert "apply_cleaning" not in names


def test_parse_tool_call_rejects_unknown_and_forbidden_tools() -> None:
    with pytest.raises(AgentToolUnknownError):
        parse_tool_call("drop_everything", {})

    with pytest.raises(AgentApplyForbiddenError):
        parse_tool_call("apply_cleaning", {"dataset_id": str(DATASET_A)})


def test_parse_tool_call_rejects_invalid_arguments_without_echoing_values() -> None:
    with pytest.raises(AgentToolInvalidInputError) as caught:
        parse_tool_call(
            "calculate_kpi",
            {"dataset_id": str(DATASET_A), "metric": "profit_margin"},
        )

    details = caught.value.details or {}
    fields = details.get("fields", [])
    assert fields
    assert all(set(field) == {"field", "reason"} for field in fields)
    assert "profit_margin" not in str(details)


def test_parse_plan_step_validates_the_nested_discriminated_call() -> None:
    step = parse_plan_step(
        {
            "step_number": 1,
            "rationale": "Read the confirmed schema before querying metrics.",
            "call": {"tool": "get_schema", "dataset_id": str(DATASET_A)},
        }
    )

    assert isinstance(step, PlanStep)
    assert isinstance(step.call, GetSchemaCall)

    with pytest.raises(AgentToolInvalidInputError):
        parse_plan_step(
            {
                "step_number": 0,
                "rationale": "Invalid step number.",
                "call": {"tool": "get_schema", "dataset_id": str(DATASET_A)},
            }
        )


def test_get_schema_reads_owned_version_without_storage_paths(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    result = execute_tool_call(
        context(session, storage),
        dataset_call("get_schema", version_id=str(VERSION_A)),
    )

    assert result.status == "ok"
    assert result.tool == "get_schema"
    assert result.payload is not None
    assert result.payload.dataset_id == DATASET_A
    assert result.payload.version == 1
    assert result.payload.mapping is not None
    assert result.payload.mapping.revenue == "revenue"
    assert {column.name for column in result.payload.columns} >= {"order_id", "revenue"}
    revenue = next(column for column in result.payload.columns if column.name == "revenue")
    assert revenue.mapped_field == "revenue"
    assert "projects/" not in result.model_dump_json()


def test_get_schema_rejects_a_foreign_dataset_and_version(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env

    with pytest.raises(DatasetNotFoundError):
        execute_tool_call(
            context(session, storage, owner_id=USER_B),
            dataset_call("get_schema"),
        )

    with pytest.raises(DatasetVersionNotFoundError):
        execute_tool_call(
            context(session, storage),
            dataset_call("get_schema", version_id=str(VERSION_B)),
        )

    with pytest.raises(AgentToolInvalidInputError):
        execute_tool_call(
            context(session, storage),
            dataset_call("get_schema", version_id=str(VERSION_A2), dataset_id=str(DATASET_A2)),
        )


def test_profile_dataset_reads_only_the_persisted_profile(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    result = execute_tool_call(
        context(session, storage),
        dataset_call("profile_dataset", version_id=str(VERSION_A)),
    )

    assert result.status == "ok"
    assert result.payload is not None
    assert result.payload.profile.row_count == 12
    assert result.payload.profile.duplicate_row_count == 1
    assert result.result_ids == [PROFILE_RESULT_A]

    with pytest.raises(AgentToolFailedError):
        execute_tool_call(
            context(session, storage),
            dataset_call("profile_dataset", version_id=str(VERSION_A2)),
        )

    with pytest.raises(AgentToolFailedError):
        execute_tool_call(
            context(session, storage, owner_id=USER_B, project_id=PROJECT_B, dataset_id=DATASET_B),
            dataset_call("profile_dataset", dataset_id=str(DATASET_B)),
        )


def test_validate_dataset_returns_deterministic_checks(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    result = execute_tool_call(
        context(session, storage),
        dataset_call("validate_dataset", version_id=str(VERSION_A)),
    )

    assert result.status == "ok"
    assert result.payload is not None
    validation = result.payload.validation
    assert validation.dataset_id == DATASET_A
    assert validation.version == 1
    assert validation.checks
    assert {check.status for check in validation.checks} <= {"passed", "action_required"}


def test_calculate_kpi_persists_exactly_one_result(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    result = execute_tool_call(
        context(session, storage),
        dataset_call("calculate_kpi", metric="revenue"),
    )

    assert result.status == "ok"
    assert result.tool == "calculate_kpi"
    assert result.result is not None
    assert result.result.metrics[0].value == 865.5
    assert result.result.result_id is not None
    assert result.result_ids == [result.result.result_id]

    stored = session.get(AnalysisResult, result.result.result_id)
    assert stored is not None
    assert stored.result_type == "metrics_query"
    assert stored.dataset_id == DATASET_A
    assert stored.payload_json["metrics"][0]["value"] == 865.5
    run = session.get(Run, stored.run_id)
    assert run is not None
    assert run.run_type == "analysis"
    assert run.status == "succeeded"


def test_compare_periods_persists_the_comparison(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    result = execute_tool_call(
        context(session, storage),
        dataset_call(
            "compare_periods",
            metric="revenue",
            period_a={"kind": "absolute", "start": "2026-01-01", "end": "2026-03-31"},
            period_b={"kind": "absolute", "start": "2026-04-01", "end": "2026-05-31"},
        ),
    )

    assert result.status == "ok"
    assert result.result is not None
    comparison = result.result.comparison
    assert comparison is not None
    assert comparison.metrics[0].period_a == 490.5
    assert comparison.metrics[0].period_b == 375.0
    assert comparison.metrics[0].delta == -115.5
    assert result.result_ids == [result.result.result_id]


def test_group_metric_persists_the_groups(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    result = execute_tool_call(
        context(session, storage),
        dataset_call("group_metric", metric="revenue", dimension="category"),
    )

    assert result.status == "ok"
    assert result.result is not None
    groups = result.result.groups
    assert groups is not None
    assert groups[0].dimension == "category"
    values = {item.value: item.metric_value for item in groups[0].items}
    assert values["Hardware"] == 700.5
    assert values["Software"] == 165.0


def test_repeated_metric_calls_are_deterministic_but_separately_persisted(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    first = execute_tool_call(
        context(session, storage),
        dataset_call("calculate_kpi", metric="revenue"),
    )
    second = execute_tool_call(
        context(session, storage),
        dataset_call("calculate_kpi", metric="revenue"),
    )

    assert first.result is not None
    assert second.result is not None
    assert first.result.metrics == second.result.metrics
    assert first.result_ids != second.result_ids
    stored = session.scalars(
        select(AnalysisResult).where(AnalysisResult.result_type == "metrics_query")
    ).all()
    assert {row.id for row in stored} >= {first.result_ids[0], second.result_ids[0]}


def test_preview_cleaning_persists_a_preview_and_never_applies_it(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    versions_before = session.scalar(select(func.count()).select_from(DatasetVersion))

    result = execute_tool_call(
        context(session, storage),
        dataset_call(
            "preview_cleaning",
            source_version_id=str(VERSION_A),
            plan={
                "operations": [
                    {"operation": "flag_duplicates"},
                    {"operation": "parse_numbers", "column": "revenue", "errors": "quarantine"},
                ]
            },
        ),
    )

    assert result.status == "ok"
    assert result.tool == "preview_cleaning"
    assert result.payload is not None
    payload = result.payload
    assert payload.preview_id
    assert payload.run_id
    assert payload.source_version == 1
    assert payload.operation_count == 2
    assert payload.requires_approval is True
    assert result.result_ids == [payload.preview_id]

    preview = session.get(AnalysisResult, payload.preview_id)
    assert preview is not None
    assert preview.result_type == "cleaning_preview"
    assert preview.payload_json["requires_approval"] is True
    run = session.get(Run, payload.run_id)
    assert run is not None
    assert run.status == "succeeded"
    assert run.run_type == "cleaning"

    versions_after = session.scalar(select(func.count()).select_from(DatasetVersion))
    assert versions_after == versions_before
    assert session.get(DatasetVersion, VERSION_A2) is not None


def test_preview_cleaning_rejects_an_unsafe_rule(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env

    with pytest.raises(AgentToolInvalidInputError):
        execute_tool_call(
            context(session, storage),
            dataset_call(
                "preview_cleaning",
                plan={"operations": [{"operation": "trim_whitespace", "columns": ["missing"]}]},
            ),
        )


def test_create_dashboard_spec_drafts_without_persisting_a_dashboard(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    ctx = context(session, storage)
    kpi = execute_tool_call(ctx, dataset_call("calculate_kpi", metric="revenue"))
    grouped = execute_tool_call(
        ctx, dataset_call("group_metric", metric="revenue", dimension="category")
    )
    compared = execute_tool_call(
        ctx,
        dataset_call(
            "compare_periods",
            metric="revenue",
            period_a={"kind": "absolute", "start": "2026-01-01", "end": "2026-03-31"},
            period_b={"kind": "absolute", "start": "2026-04-01", "end": "2026-05-31"},
        ),
    )
    result_ids = [*kpi.result_ids, *grouped.result_ids, *compared.result_ids]
    dashboards_before = session.scalar(select(func.count()).select_from(Dashboard))

    result = execute_tool_call(
        ctx,
        parse_tool_call(
            "create_dashboard_spec",
            {
                "analysis_result_ids": [str(result_id) for result_id in result_ids],
                "layout_preferences": {"title": "Revenue review"},
            },
        ),
    )

    assert result.status == "ok"
    assert result.payload is not None
    widgets = result.payload.spec.widgets
    assert result.payload.widget_count == 3
    assert [widget.type for widget in widgets] == ["kpi", "bar", "table"]
    assert widgets[1].metric == "revenue"
    assert widgets[2].table_source == "comparison"
    assert result.summary == "Drafted 'Revenue review' with 3 widgets."
    assert result.result_ids == result_ids

    dashboards_after = session.scalar(select(func.count()).select_from(Dashboard))
    assert dashboards_after == dashboards_before


def test_create_dashboard_spec_rejects_foreign_and_cross_dataset_results(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env

    with pytest.raises(AnalysisResultNotFoundError):
        execute_tool_call(
            context(session, storage),
            parse_tool_call(
                "create_dashboard_spec",
                {"analysis_result_ids": [str(RESULT_B)]},
            ),
        )

    with pytest.raises(AnalysisResultNotFoundError):
        execute_tool_call(
            context(session, storage),
            parse_tool_call(
                "create_dashboard_spec",
                {"analysis_result_ids": [str(RESULT_A2)]},
            ),
        )


def test_validate_dashboard_spec_resolves_owned_results(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    ctx = context(session, storage)
    grouped = execute_tool_call(
        ctx, dataset_call("group_metric", metric="revenue", dimension="category")
    )

    result = execute_tool_call(
        ctx,
        parse_tool_call(
            "validate_dashboard_spec",
            {
                "spec": {
                    "spec_version": 1,
                    "widgets": [
                        {
                            "id": "revenue-by-category",
                            "type": "bar",
                            "title": "Revenue by category",
                            "result_id": str(grouped.result_ids[0]),
                            "metric": "revenue",
                        }
                    ],
                }
            },
        ),
    )

    assert result.status == "ok"
    assert result.payload is not None
    resolution = result.payload.validation.widgets[0]
    assert resolution.available is True
    assert resolution.has_groups is True
    assert resolution.widget_type == "bar"
    assert result.result_ids == grouped.result_ids


def test_generate_report_composes_a_persisted_data_report(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    result = execute_tool_call(
        context(session, storage),
        parse_tool_call("generate_report", {"dashboard_id": str(DASHBOARD_A)}),
    )

    assert result.status == "ok"
    assert result.payload is not None
    report = result.payload.report
    assert report.dashboard_id == DASHBOARD_A
    assert report.dataset_id == DATASET_A
    assert report.dashboard_title == "Executive revenue"
    assert report.kpis[0].metric == "revenue"
    assert report.kpis[0].value == 865.5
    assert report.quality_notes.status == "available"
    assert report.quality_notes.row_count == 12
    assert result.result_ids == [RESULT_A]


def test_generate_report_rejects_foreign_or_cross_dataset_dashboards(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env

    with pytest.raises(DashboardNotFoundError):
        execute_tool_call(
            context(session, storage, owner_id=USER_B, project_id=PROJECT_B, dataset_id=DATASET_B),
            parse_tool_call("generate_report", {"dashboard_id": str(DASHBOARD_A)}),
        )

    with pytest.raises(DashboardNotFoundError):
        execute_tool_call(
            context(session, storage),
            parse_tool_call("generate_report", {"dashboard_id": str(DASHBOARD_B)}),
        )


def test_apply_cleaning_cannot_be_executed_even_with_a_forged_call(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env

    with pytest.raises(AgentApplyForbiddenError):
        execute_tool_call(
            context(session, storage),
            SimpleNamespace(tool="apply_cleaning"),  # type: ignore[arg-type]
        )


def test_budget_exhaustion_blocks_the_handler(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    ctx = context(session, storage, remaining_tool_calls=0)

    with pytest.raises(AgentBudgetExceededError):
        execute_tool_call(ctx, dataset_call("get_schema"))


def test_expected_app_error_becomes_a_safe_tool_failure(
    agent_env: tuple[Session, MemoryStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, storage = agent_env

    def unavailable(_ctx: ToolContext, _call: GetSchemaCall) -> None:
        raise MetricsUnavailableError()

    monkeypatch.setitem(agent_tools._HANDLERS, "get_schema", unavailable)

    with pytest.raises(AgentToolFailedError) as caught:
        execute_tool_call(context(session, storage), dataset_call("get_schema"))

    assert caught.value.code == "AGENT_TOOL_FAILED"
    assert caught.value.message == MetricsUnavailableError().message


def test_unexpected_exception_never_leaks_internal_details(
    agent_env: tuple[Session, MemoryStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, storage = agent_env

    def explode(_ctx: ToolContext, _call: GetSchemaCall) -> None:
        raise RuntimeError("internal stack detail: /private/path and secret-token")

    monkeypatch.setitem(agent_tools._HANDLERS, "get_schema", explode)

    with pytest.raises(AgentToolFailedError) as caught:
        execute_tool_call(context(session, storage), dataset_call("get_schema"))

    assert caught.value.code == "AGENT_TOOL_FAILED"
    assert caught.value.message == "A required analysis tool failed."
    assert "secret-token" not in caught.value.message
    assert "/private/path" not in caught.value.message


def test_ownership_errors_are_not_converted_to_tool_failures(
    agent_env: tuple[Session, MemoryStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, storage = agent_env

    def missing(_ctx: ToolContext, _call: CalculateKpiCall) -> None:
        raise DatasetNotFoundError()

    monkeypatch.setitem(agent_tools._HANDLERS, "calculate_kpi", missing)

    with pytest.raises(DatasetNotFoundError):
        execute_tool_call(
            context(session, storage),
            dataset_call("calculate_kpi", metric="revenue"),
        )
