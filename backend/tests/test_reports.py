"""Owner-scoped dashboard report tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from time import time
from uuid import UUID

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import AnalysisResult, Dataset, Project, Run, RunType
from app.db.session import get_db_session
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "dashboard-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_A = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
RESULT_A = UUID("f1111111-1111-4111-8111-111111111111")
PROFILE_RUN = UUID("a1111111-1111-4111-8111-111111111111")
PROFILE_RESULT = UUID("a2222222-2222-4222-8222-222222222222")
ANALYSIS_RUN = UUID("b1111111-1111-4111-8111-111111111111")


def auth_header(user_id: UUID = USER_A) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def metrics_payload(dataset_id: UUID = DATASET_A, result_id: UUID = RESULT_A) -> dict:
    return {
        "result_id": str(result_id),
        "dataset_id": str(dataset_id),
        "dataset_version_id": str(UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")),
        "dataset_version": 1,
        "version_kind": "raw",
        "row_count": 12,
        "metric_version": "1.0",
        "computed_at": None,
        "anchor_date": "2026-03-31",
        "date_range": {
            "kind": "full",
            "start": "2026-01-01",
            "end": "2026-03-31",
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
        "groups": [
            {
                "metric": "revenue",
                "dimension": "category",
                "items": [
                    {"value": "Home", "metric_value": 600.0},
                    {"value": "Garden", "metric_value": 265.5},
                ],
                "other_group_count": 0,
            }
        ],
        "series": [
            {
                "metric": "revenue",
                "granularity": "month",
                "buckets": [
                    {"start": "2026-01-01", "end": "2026-01-31", "value": 400.0},
                    {"start": "2026-02-01", "end": "2026-02-28", "value": 465.5},
                ],
            }
        ],
        "comparison": {
            "period_a": {
                "kind": "absolute",
                "start": "2026-01-01",
                "end": "2026-01-31",
                "unit": None,
                "count": None,
                "offset": None,
            },
            "period_b": {
                "kind": "absolute",
                "start": "2026-02-01",
                "end": "2026-02-28",
                "unit": None,
                "count": None,
                "offset": None,
            },
            "metrics": [
                {
                    "metric": "revenue",
                    "unit": "currency",
                    "period_a": 400.0,
                    "period_b": 465.5,
                    "delta": 65.5,
                    "change_percent": 16.375,
                    "change_reason": None,
                }
            ],
            "contribution": None,
        },
        "assumptions": ["Returns are net-included."],
        "warnings": [],
        "missing_fields": [],
    }


def recommendation_set(status: str = "available") -> dict:
    if status != "available":
        return {
            "recommendation_version": 1,
            "status": "unavailable",
            "items": [],
            "withheld_count": 0,
            "limitations": ["No evidence-backed recommendation could be generated."],
        }
    return {
        "recommendation_version": 1,
        "status": "available",
        "items": [
            {
                "title": "Review revenue performance",
                "finding": {
                    "text": "Revenue was 865.50.",
                    "evidence": [
                        {
                            "result_id": str(RESULT_A),
                            "metric": "revenue",
                            "label": "Total revenue",
                        }
                    ],
                },
                "interpretation": {"text": "The result may reflect normal period variation."},
                "action": {"text": "Review pricing and availability with the team."},
                "confidence": "medium",
                "limitations": ["The data does not establish the cause of the change."],
            }
        ],
        "withheld_count": 0,
        "limitations": [],
    }


def analysis_payload(recommendations: dict | None = None) -> dict:
    return {
        "envelope_version": 1,
        "answer": {
            "status": "succeeded",
            "summary": "Revenue is available from the stored result.",
            "observations": [
                {
                    "text": "Revenue was 865.50.",
                    "result_ids": [str(RESULT_A)],
                    "metric": "revenue",
                }
            ],
            "clarifying_question": None,
            "missing_data": [],
            "limitations": [],
            "recommendations": recommendations or recommendation_set(),
        },
        "tools": [
            {
                "tool": "calculate_kpi",
                "status": "ok",
                "summary": "Calculated revenue.",
                "result_ids": [str(RESULT_A)],
                "error_code": None,
            }
        ],
        "tool_calls_used": 1,
        "total_tokens": 10,
        "elapsed_seconds": 0.1,
        "error_message": None,
    }


def profile_payload() -> dict:
    return {
        "profile_version": "1.0",
        "row_count": 120,
        "column_count": 3,
        "missing_value_count": 7,
        "missing_value_percent": 5.8,
        "duplicate_row_count": 2,
        "columns": [
            {
                "name": "order_id",
                "position": 1,
                "inferred_type": "integer",
                "non_null_count": 120,
                "missing_count": 0,
                "missing_percent": 0,
                "distinct_count": 120,
            }
        ],
        "anomalies": [
            {
                "column": "revenue",
                "kind": "outlier_values",
                "count": 3,
                "message": "Three revenue values sit outside the interquartile range.",
            }
        ],
    }


def widget(widget_id: str = "revenue-kpi", *, result_id: UUID = RESULT_A) -> dict:
    return {
        "id": widget_id,
        "type": "kpi",
        "title": "Revenue",
        "result_id": str(result_id),
        "metric": "revenue",
    }


def dashboard_payload(*widgets: dict) -> dict:
    return {
        "title": "Executive revenue",
        "dataset_id": str(DATASET_A),
        "spec": {"spec_version": 1, "widgets": list(widgets or [widget()])},
    }


@pytest.fixture
def dashboard_client() -> Iterator[tuple[TestClient, Session]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    settings = Settings(
        _env_file=None,
        database_url="sqlite+pysqlite://",
        supabase_jwt_secret=TEST_SECRET,
        supabase_jwt_audience="authenticated",
    )
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: settings

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    session.add_all(
        [
            Project(id=PROJECT_A, owner_id=USER_A, name="Sales"),
            Dataset(
                id=DATASET_A,
                project_id=PROJECT_A,
                name="Sales data",
                source_filename="sales.csv",
                original_storage_path="private/raw/a.csv",
            ),
            AnalysisResult(
                id=RESULT_A,
                dataset_id=DATASET_A,
                result_type="metrics_query",
                payload_json=metrics_payload(),
            ),
        ]
    )
    session.commit()
    with TestClient(application) as client:
        yield client, session
    session.close()
    engine.dispose()


def create_dashboard(client: TestClient, payload: dict | None = None) -> TestClient:
    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/dashboards",
        json=payload if payload is not None else dashboard_payload(widget()),
        headers=auth_header(),
    )
    assert response.status_code == 201
    return response


def add_profile(session: Session, payload: dict | None = None) -> None:
    run = Run(
        id=PROFILE_RUN,
        project_id=PROJECT_A,
        dataset_id=DATASET_A,
        run_type=RunType.PROFILING.value,
        status="succeeded",
    )
    session.add(run)
    session.flush()
    session.add(
        AnalysisResult(
            id=PROFILE_RESULT,
            run_id=run.id,
            dataset_id=DATASET_A,
            result_type="profile",
            payload_json=profile_payload() if payload is None else payload,
        )
    )
    session.commit()


def add_analysis(session: Session, recommendations: dict | None = None) -> None:
    session.add(
        Run(
            id=ANALYSIS_RUN,
            project_id=PROJECT_A,
            dataset_id=DATASET_A,
            run_type=RunType.ANALYSIS.value,
            status="succeeded",
            request_text="What was total revenue?",
            summary_json=analysis_payload(recommendations),
            finished_at=datetime.now(UTC),
        )
    )
    session.commit()


def test_report_requires_a_valid_token(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    response = client.get(f"/api/v1/dashboards/{dashboard_id}/report")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
    assert "Traceback" not in response.text


def test_report_returns_persisted_kpi_values(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    response = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    dashboard_detail = client.get(
        f"/api/v1/dashboards/{dashboard_id}",
        headers=auth_header(),
    )
    persisted_value = dashboard_detail.json()["widgets"][0]["metrics"][0]["value"]
    assert body["dashboard_id"] == dashboard_id
    assert body["dataset_name"] == "Sales data"
    assert body["kpis"][0]["value"] == persisted_value == 865.5
    assert body["kpis"][0]["unit"] == "currency"
    assert body["kpis"][0]["available"] is True
    assert body["report_version"] == "1.0"
    assert body["dataset_versions"] == [1]
    assert body["metric_versions"] == ["1.0"]


def test_report_document_matches_the_dashboard_presentation(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    report = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(),
    )
    dashboard = client.get(
        f"/api/v1/dashboards/{dashboard_id}",
        headers=auth_header(),
    )

    assert report.status_code == 200
    document = report.json()["document"]
    presentation = dashboard.json()["presentation"]
    assert document is not None
    assert presentation is not None
    assert document["document_version"] == "2.0"
    assert [kpi["value"] for kpi in document["kpis"]] == [
        kpi["value"] for kpi in presentation["kpis"]
    ]
    assert [kpi["value"] for kpi in document["kpis"]] == [
        kpi["value"] for kpi in report.json()["kpis"]
    ]
    assert document["provenance"]["result_ids"]
    assert document["provenance"]["result_ids"] == presentation["method"]["result_ids"]
    assert document["provenance"]["mode"] == "stored"


def test_report_marks_missing_profile_and_empty_findings(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    response = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["findings"]["status"] == "unavailable"
    assert body["findings"]["analysis_id"] is None
    assert body["findings"]["recommendations"]["status"] == "unavailable"
    assert body["findings"]["recommendations"]["items"] == []
    assert body["findings"]["recommendations"]["limitations"]
    assert body["quality_notes"]["status"] == "unavailable"
    assert body["limitations"]
    assert body["kpis"][0]["value"] == 865.5


def test_report_is_owner_scoped_and_safe_for_missing_dashboards(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    foreign = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(USER_B),
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "DASHBOARD_NOT_FOUND"

    missing = client.get(
        "/api/v1/dashboards/eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee/report",
        headers=auth_header(),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "DASHBOARD_NOT_FOUND"


def test_report_maps_stored_profile_quality_notes(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, session = dashboard_client
    add_profile(session)
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    response = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(),
    )

    assert response.status_code == 200
    notes = response.json()["quality_notes"]
    assert notes["status"] == "available"
    assert notes["row_count"] == 120
    assert notes["column_count"] == 3
    assert notes["missing_value_count"] == 7
    assert notes["missing_value_percent"] == 5.8
    assert notes["duplicate_row_count"] == 2
    assert notes["anomalies"][0]["kind"] == "outlier_values"
    assert notes["assumptions"] == ["Returns are net-included."]
    assert notes["warnings"] == []


def test_report_includes_latest_verified_recommendations_with_provenance(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, session = dashboard_client
    add_analysis(session)
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    response = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(),
    )

    assert response.status_code == 200
    findings = response.json()["findings"]
    assert findings["status"] == "available"
    assert findings["analysis_id"] == str(ANALYSIS_RUN)
    assert findings["analysis_request"] == "What was total revenue?"
    assert findings["analysis_finished_at"]
    recommendations = findings["recommendations"]
    assert recommendations["status"] == "available"
    item = recommendations["items"][0]
    assert item["finding"]["evidence"][0]["result_id"] == str(RESULT_A)
    assert item["action"] == {
        "text": "Review pricing and availability with the team.",
        "execution": "advisory_only",
        "requires_human_approval": True,
    }
    assert item["limitations"] == ["The data does not establish the cause of the change."]


def test_report_shows_unavailable_when_analysis_has_no_verified_recommendations(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, session = dashboard_client
    add_analysis(session, recommendation_set("unavailable"))
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    response = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(),
    )

    assert response.status_code == 200
    findings = response.json()["findings"]
    assert findings["status"] == "unavailable"
    assert findings["analysis_id"] == str(ANALYSIS_RUN)
    assert findings["recommendations"]["status"] == "unavailable"
    assert findings["recommendations"]["items"] == []


def test_report_treats_unreadable_profile_as_unavailable(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, session = dashboard_client
    add_profile(session, {"unexpected": "shape"})
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    response = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(),
    )

    assert response.status_code == 200
    notes = response.json()["quality_notes"]
    assert notes["status"] == "unavailable"
    assert notes["reason"]
    assert notes["missing_value_count"] is None
    assert notes["assumptions"] == ["Returns are net-included."]


def test_report_contains_no_fabricated_findings_text(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client, dashboard_payload(widget()))
    dashboard_id = created.json()["id"]

    response = client.get(
        f"/api/v1/dashboards/{dashboard_id}/report",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["findings"]["status"] == "unavailable"
    assert body["findings"]["recommendations"]["items"] == []
    serialized = response.text.lower()
    for forbidden in (
        "tier-1",
        "suggested action",
        "observed fact",
        "possible reason",
    ):
        assert forbidden not in serialized
