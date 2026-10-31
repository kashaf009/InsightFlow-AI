"""Hand-built dashboard specification validation tests."""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest
from app.core.errors import (
    AnalysisResultNotFoundError,
    DashboardResultDatasetMismatchError,
    InvalidDashboardSpecError,
)
from app.db.base import Base
from app.db.models import AnalysisResult, Dataset, Project
from app.schemas.analytics import (
    ComparisonGroupItem,
    ComparisonMetric,
    ComparisonResult,
    ContributionBlock,
    GroupItem,
    MetricGroups,
    MetricResult,
    MetricSeries,
    MetricsQueryResponse,
    ResolvedRange,
    TimeBucket,
)
from app.schemas.dashboards import DashboardSpec
from app.services.dashboards import validate_dashboard_spec
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

OWNER_A = UUID("11111111-1111-4111-8111-111111111111")
OWNER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PROJECT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
DATASET_A = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
DATASET_B = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")
VERSION_A = UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")
RESULT_A = UUID("f1111111-1111-4111-8111-111111111111")
RESULT_B = UUID("f2222222-2222-4222-8222-222222222222")
FOREIGN_RESULT = UUID("f3333333-3333-4333-8333-333333333333")


def metrics_payload(
    *,
    dataset_id: UUID = DATASET_A,
    version_id: UUID = VERSION_A,
    revenue_available: bool = True,
    with_groups: bool = True,
    with_series: bool = True,
    with_comparison: bool = True,
) -> dict:
    """Build the exact JSON shape persisted by the metrics endpoint."""

    return MetricsQueryResponse(
        dataset_id=dataset_id,
        dataset_version_id=version_id,
        dataset_version=1,
        version_kind="raw",
        row_count=12,
        metric_version="1.0",
        anchor_date=date(2026, 3, 31),
        date_range=ResolvedRange(kind="full", start=date(2026, 1, 1), end=date(2026, 3, 31)),
        filters=[],
        returns_policy="net",
        metrics=[
            MetricResult(
                metric="revenue",
                value=865.5 if revenue_available else None,
                unit="currency",
                available=revenue_available,
                reason_code=None if revenue_available else "MIXED_CURRENCY",
                reason="Multiple currency symbols were found." if not revenue_available else None,
            )
        ],
        groups=(
            [
                MetricGroups(
                    metric="revenue",
                    dimension="category",
                    items=[
                        GroupItem(value="Home", metric_value=600.0),
                        GroupItem(value="Garden", metric_value=265.5),
                    ],
                )
            ]
            if with_groups
            else None
        ),
        series=(
            [
                MetricSeries(
                    metric="revenue",
                    granularity="month",
                    buckets=[
                        TimeBucket(
                            start=date(2026, 1, 1),
                            end=date(2026, 1, 31),
                            value=400.0,
                        ),
                        TimeBucket(
                            start=date(2026, 2, 1),
                            end=date(2026, 2, 28),
                            value=465.5,
                        ),
                    ],
                )
            ]
            if with_series
            else None
        ),
        comparison=(
            ComparisonResult(
                period_a=ResolvedRange(
                    kind="absolute", start=date(2026, 1, 1), end=date(2026, 1, 31)
                ),
                period_b=ResolvedRange(
                    kind="absolute", start=date(2026, 2, 1), end=date(2026, 2, 28)
                ),
                metrics=[
                    ComparisonMetric(
                        metric="revenue",
                        unit="currency",
                        period_a=400.0,
                        period_b=465.5,
                        delta=65.5,
                        change_percent=16.375,
                    )
                ],
                contribution=ContributionBlock(
                    metric="revenue",
                    dimension="category",
                    period_a_total=400.0,
                    period_b_total=465.5,
                    total_delta=65.5,
                    suppressed=False,
                    threshold=4.0,
                    items=[
                        ComparisonGroupItem(
                            value="Home",
                            period_a=300.0,
                            period_b=360.0,
                            delta=60.0,
                            change_percent=20.0,
                            contribution_percent=91.6,
                            status="existing",
                        ),
                        ComparisonGroupItem(
                            value="Garden",
                            period_a=100.0,
                            period_b=105.5,
                            delta=5.5,
                            change_percent=5.5,
                            contribution_percent=8.4,
                            status="existing",
                        ),
                    ],
                ),
            )
            if with_comparison
            else None
        ),
        assumptions=["Returns are net-included."],
        warnings=[],
        missing_fields=[],
    ).model_dump(mode="json")


@pytest.fixture
def dashboard_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add_all(
        [
            Project(id=PROJECT_A, owner_id=OWNER_A, name="Owned"),
            Project(id=PROJECT_B, owner_id=OWNER_B, name="Foreign"),
            Dataset(
                id=DATASET_A,
                project_id=PROJECT_A,
                name="Sales",
                source_filename="sales.csv",
                original_storage_path="private/raw/a.csv",
            ),
            Dataset(
                id=DATASET_B,
                project_id=PROJECT_A,
                name="Other sales",
                source_filename="other.csv",
                original_storage_path="private/raw/b.csv",
            ),
        ]
    )
    session.add_all(
        [
            AnalysisResult(
                id=RESULT_A,
                dataset_id=DATASET_A,
                result_type="metrics_query",
                payload_json=metrics_payload(),
            ),
            AnalysisResult(
                id=RESULT_B,
                dataset_id=DATASET_B,
                result_type="metrics_query",
                payload_json=metrics_payload(dataset_id=DATASET_B),
            ),
        ]
    )
    foreign_dataset = Dataset(
        id=uuid4(),
        project_id=PROJECT_B,
        name="Foreign data",
        source_filename="foreign.csv",
        original_storage_path="private/raw/foreign.csv",
    )
    session.add(foreign_dataset)
    session.flush()
    session.add(
        AnalysisResult(
            id=FOREIGN_RESULT,
            dataset_id=foreign_dataset.id,
            result_type="metrics_query",
            payload_json=metrics_payload(dataset_id=foreign_dataset.id),
        )
    )
    session.commit()
    return session


def widget(
    widget_id: str = "revenue-kpi",
    widget_type: str = "kpi",
    *,
    result_id: UUID = RESULT_A,
    metric: str = "revenue",
    table_source: str | None = None,
) -> dict:
    data = {
        "id": widget_id,
        "type": widget_type,
        "title": widget_id.replace("-", " ").title(),
        "result_id": str(result_id),
        "metric": metric,
    }
    if table_source is not None:
        data["table_source"] = table_source
    return data


def spec(*widgets: dict) -> DashboardSpec:
    return DashboardSpec.model_validate({"spec_version": 1, "widgets": list(widgets)})


def test_valid_spec_resolves_all_widget_types(dashboard_session: Session) -> None:
    validation = validate_dashboard_spec(
        dashboard_session,
        dataset_id=DATASET_A,
        owner_id=OWNER_A,
        spec=spec(
            widget("revenue-kpi", "kpi"),
            widget("revenue-trend", "line"),
            widget("revenue-bars", "bar"),
            widget("revenue-table", "table", table_source="groups"),
        ),
    )

    assert [item.widget_type for item in validation.widgets] == ["kpi", "line", "bar", "table"]
    assert all(item.available for item in validation.widgets)
    assert all(item.unit == "currency" for item in validation.widgets)
    assert all(item.result_id == RESULT_A for item in validation.widgets)
    assert all(item.dataset_version == 1 for item in validation.widgets)
    assert all(
        item.has_groups and item.has_series and item.has_comparison for item in validation.widgets
    )
    assert "value" not in validation.widgets[0].model_dump()


def test_unavailable_metric_is_a_valid_widget(dashboard_session: Session) -> None:
    payload = metrics_payload(revenue_available=False)
    result = AnalysisResult(
        dataset_id=DATASET_A,
        result_type="metrics_query",
        payload_json=payload,
    )
    dashboard_session.add(result)
    dashboard_session.commit()

    validation = validate_dashboard_spec(
        dashboard_session,
        dataset_id=DATASET_A,
        owner_id=OWNER_A,
        spec=spec(widget(result_id=result.id)),
    )

    resolution = validation.widgets[0]
    assert resolution.available is False
    assert resolution.reason_code == "MIXED_CURRENCY"
    assert resolution.reason == "Multiple currency symbols were found."


def test_missing_result_returns_not_found(dashboard_session: Session) -> None:
    with pytest.raises(AnalysisResultNotFoundError) as caught:
        validate_dashboard_spec(
            dashboard_session,
            dataset_id=DATASET_A,
            owner_id=OWNER_A,
            spec=spec(widget(result_id=uuid4())),
        )

    assert caught.value.status_code == 404
    assert caught.value.code == "ANALYSIS_RESULT_NOT_FOUND"


def test_foreign_result_returns_not_found(dashboard_session: Session) -> None:
    with pytest.raises(AnalysisResultNotFoundError):
        validate_dashboard_spec(
            dashboard_session,
            dataset_id=DATASET_A,
            owner_id=OWNER_A,
            spec=spec(widget(result_id=FOREIGN_RESULT)),
        )


def test_cross_dataset_result_is_rejected(dashboard_session: Session) -> None:
    with pytest.raises(DashboardResultDatasetMismatchError) as caught:
        validate_dashboard_spec(
            dashboard_session,
            dataset_id=DATASET_A,
            owner_id=OWNER_A,
            spec=spec(widget(result_id=RESULT_B)),
        )

    assert caught.value.code == "DASHBOARD_RESULT_DATASET_MISMATCH"


def test_non_metrics_result_is_not_accepted(dashboard_session: Session) -> None:
    result = AnalysisResult(
        dataset_id=DATASET_A,
        result_type="profile",
        payload_json=metrics_payload(),
    )
    dashboard_session.add(result)
    dashboard_session.commit()

    with pytest.raises(AnalysisResultNotFoundError):
        validate_dashboard_spec(
            dashboard_session,
            dataset_id=DATASET_A,
            owner_id=OWNER_A,
            spec=spec(widget(result_id=result.id)),
        )


def test_duplicate_widget_ids_are_rejected(dashboard_session: Session) -> None:
    with pytest.raises(InvalidDashboardSpecError) as caught:
        validate_dashboard_spec(
            dashboard_session,
            dataset_id=DATASET_A,
            owner_id=OWNER_A,
            spec=spec(
                widget("same-id", "kpi"),
                widget("same-id", "bar"),
            ),
        )

    assert caught.value.code == "DASHBOARD_WIDGET_ID_DUPLICATE"


def test_missing_metric_is_rejected(dashboard_session: Session) -> None:
    with pytest.raises(InvalidDashboardSpecError) as caught:
        validate_dashboard_spec(
            dashboard_session,
            dataset_id=DATASET_A,
            owner_id=OWNER_A,
            spec=spec(widget(metric="units_sold")),
        )

    assert caught.value.code == "DASHBOARD_METRIC_NOT_FOUND"


@pytest.mark.parametrize(
    ("widget_data", "payload_kwargs", "expected_code"),
    [
        (
            widget("trend", "line"),
            {"with_series": False},
            "DASHBOARD_SERIES_NOT_FOUND",
        ),
        (
            widget("bars", "bar"),
            {"with_groups": False},
            "DASHBOARD_GROUPS_NOT_FOUND",
        ),
        (
            widget("series-table", "table", table_source="series"),
            {"with_series": False},
            "DASHBOARD_SERIES_NOT_FOUND",
        ),
        (
            widget("comparison-table", "table", table_source="comparison"),
            {"with_comparison": False},
            "DASHBOARD_COMPARISON_NOT_FOUND",
        ),
    ],
)
def test_missing_data_blocks_are_rejected(
    dashboard_session: Session,
    widget_data: dict,
    payload_kwargs: dict,
    expected_code: str,
) -> None:
    result = AnalysisResult(
        dataset_id=DATASET_A,
        result_type="metrics_query",
        payload_json=metrics_payload(**payload_kwargs),
    )
    dashboard_session.add(result)
    dashboard_session.commit()
    widget_data["result_id"] = str(result.id)

    with pytest.raises(InvalidDashboardSpecError) as caught:
        validate_dashboard_spec(
            dashboard_session,
            dataset_id=DATASET_A,
            owner_id=OWNER_A,
            spec=spec(widget_data),
        )

    assert caught.value.code == expected_code
    assert caught.value.details == {
        "widget_ids": [widget_data["id"]],
        "metric": "revenue",
    }


@pytest.mark.parametrize(
    "payload",
    [
        {
            "spec_version": 1,
            "widgets": [widget(f"widget-{index}") for index in range(13)],
        },
        {"spec_version": 1, "widgets": [widget("UPPERCASE")]},
        {"spec_version": 1, "widgets": [{**widget("kpi"), "metric": "profit"}]},
        {"spec_version": 1, "widgets": [{**widget("kpi"), "unexpected": True}]},
        {"spec_version": 1, "widgets": [{**widget("kpi"), "table_source": "groups"}]},
        {"spec_version": 1, "widgets": [widget("table-without-source", "table")]},
        {"spec_version": 2, "widgets": [widget()]},
    ],
)
def test_shape_and_bounds_are_rejected(payload: dict) -> None:
    with pytest.raises(ValidationError):
        DashboardSpec.model_validate(payload)


def test_normalization_is_deterministic_and_trims_titles(dashboard_session: Session) -> None:
    raw = {
        "spec_version": 1,
        "widgets": [
            {
                "id": " revenue-kpi ",
                "type": "kpi",
                "title": "  Revenue   total  ",
                "result_id": str(RESULT_A),
                "metric": "revenue",
            }
        ],
    }
    first = validate_dashboard_spec(
        dashboard_session,
        dataset_id=DATASET_A,
        owner_id=OWNER_A,
        spec=DashboardSpec.model_validate(raw),
    )
    second = validate_dashboard_spec(
        dashboard_session,
        dataset_id=DATASET_A,
        owner_id=OWNER_A,
        spec=DashboardSpec.model_validate(raw),
    )

    assert first.spec.widgets[0].id == "revenue-kpi"
    assert first.spec.widgets[0].title == "Revenue total"
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
