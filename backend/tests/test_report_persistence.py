"""Tests for persisted reports, regeneration, and PDF export."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from time import time
from uuid import UUID

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import Dataset, Project, Report
from app.db.repositories.reports import ReportRepository
from app.db.session import get_db_session
from app.main import create_app
from app.services.pdf import build_report_pdf
from app.services.report_content import build_report_content
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "report-persistence-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_A = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
CONVERSATION_A = UUID("c0c0c0c0-0000-4000-8000-000000000001")


def auth_header(user_id: UUID = USER_A) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def report_content(dataset_name: str = "Sales data"):
    return build_report_content(
        project_id=PROJECT_A,
        dataset_id=DATASET_A,
        dataset_name=dataset_name,
        conversation_id=CONVERSATION_A,
        analysis_run_id=None,
        dashboard_id=None,
        analysis_summary={
            "kind": "tabular",
            "row_count": 120,
            "column_count": 3,
            "observations": [
                "Revenue was $865.50 across the period.",
                "Revenue trend increased over the period.",
            ],
            "kpis": [
                {
                    "metric": "revenue",
                    "label": "Revenue",
                    "value": 865.5,
                    "unit": "currency",
                    "available": True,
                    "reason": None,
                }
            ],
        },
        profile={
            "row_count": 120,
            "column_count": 3,
            "missing_value_count": 7,
            "missing_value_percent": 5.8,
            "duplicate_row_count": 0,
            "columns": [],
            "anomalies": [
                {
                    "column": "revenue",
                    "kind": "outlier_values",
                    "count": 3,
                    "message": "Three revenue values sit outside the interquartile range.",
                }
            ],
        },
        cleaning={"applied": False, "reasons": ["No material quality issues required cleaning."]},
        dashboard_spec=None,
        widget_views=None,
        generated_at=datetime.now(UTC),
    )


def create_report(
    session: Session,
    *,
    title: str = "Sales data analysis report",
    content=None,
) -> Report:
    if content is None:
        content_json = report_content().model_dump(mode="json")
    elif isinstance(content, dict):
        content_json = content
    else:
        content_json = content.model_dump(mode="json")
    return ReportRepository.create(
        session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        dataset_id=DATASET_A,
        conversation_id=CONVERSATION_A,
        analysis_run_id=None,
        dashboard_id=None,
        title=title,
        content_json=content_json,
    )


@pytest.fixture
def report_client() -> Iterator[tuple[TestClient, Session]]:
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
    session.add(Project(id=PROJECT_A, owner_id=USER_A, name="My workspace"))
    session.add(
        Dataset(
            id=DATASET_A,
            project_id=PROJECT_A,
            name="Sales data",
            source_filename="sales.csv",
            original_storage_path="private/raw/a.csv",
        )
    )
    session.commit()
    with TestClient(application) as client:
        yield client, session
    session.close()
    engine.dispose()


def test_report_list_requires_a_valid_token(
    report_client: tuple[TestClient, Session],
) -> None:
    client, _session = report_client

    response = client.get(f"/api/v1/projects/{PROJECT_A}/reports")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_report_list_returns_only_owned_reports_newest_first(
    report_client: tuple[TestClient, Session],
) -> None:
    client, session = report_client
    first = create_report(session, title="Older report")
    first.created_at = datetime(2026, 1, 1, 9, 0, 0, tzinfo=UTC)
    first.updated_at = datetime(2026, 1, 1, 9, 0, 0, tzinfo=UTC)
    second = create_report(session, title="Newer report")
    second.created_at = datetime(2026, 1, 2, 9, 0, 0, tzinfo=UTC)
    second.updated_at = datetime(2026, 1, 2, 9, 0, 0, tzinfo=UTC)
    session.add_all([first, second])
    session.commit()

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/reports",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["limit"] == 20
    assert [item["id"] for item in body["items"]] == [str(second.id), str(first.id)]
    assert body["items"][0]["title"] == "Newer report"
    assert body["items"][0]["dataset_name"] == "Sales data"


def test_report_detail_returns_structured_sections(
    report_client: tuple[TestClient, Session],
) -> None:
    client, session = report_client
    report = create_report(session)

    response = client.get(f"/api/v1/reports/{report.id}", headers=auth_header())

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(report.id)
    assert body["content"]["content_version"] == "1.0"
    assert body["content"]["dataset_name"] == "Sales data"
    assert body["content"]["kpis"][0]["value"] == 865.5
    keys = [section["key"] for section in body["content"]["sections"]]
    assert keys == [
        "dataset_overview",
        "data_quality",
        "data_cleaning",
        "exploratory_analysis",
        "key_performance_indicators",
        "trends",
        "statistical_findings",
        "visualizations",
        "anomalies",
        "business_insights",
        "recommendations",
        "conclusion",
    ]


def test_report_detail_is_owner_scoped(
    report_client: tuple[TestClient, Session],
) -> None:
    client, session = report_client
    report = create_report(session)

    response = client.get(f"/api/v1/reports/{report.id}", headers=auth_header(USER_B))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "REPORT_NOT_FOUND"


def test_report_list_is_owner_scoped_by_project(
    report_client: tuple[TestClient, Session],
) -> None:
    client, session = report_client
    create_report(session)

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/reports",
        headers=auth_header(USER_B),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PROJECT_NOT_FOUND"


def test_invalid_report_content_returns_a_safe_error(
    report_client: tuple[TestClient, Session],
) -> None:
    client, session = report_client
    report = create_report(session, content={"unexpected": "shape"})

    response = client.get(f"/api/v1/reports/{report.id}", headers=auth_header())

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REPORT_CONTENT_INVALID"


def test_regenerate_rebuilds_persisted_report_content(
    report_client: tuple[TestClient, Session],
) -> None:
    client, session = report_client
    report = create_report(session)

    response = client.post(
        f"/api/v1/reports/{report.id}/regenerate",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(report.id)
    assert body["title"] == "Sales data analysis report"
    assert body["content"]["kpis"][0]["value"] == 865.5
    session.expire_all()
    refreshed = session.get(Report, report.id)
    assert refreshed is not None
    assert refreshed.content_json["dataset_name"] == "Sales data"


def test_report_pdf_is_generated_from_persisted_content(
    report_client: tuple[TestClient, Session],
) -> None:
    client, session = report_client
    report = create_report(session)

    response = client.get(f"/api/v1/reports/{report.id}/pdf", headers=auth_header())

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF-1.4")
    assert b"Sales data analysis report" in response.content


def test_report_pdf_is_owner_scoped(
    report_client: tuple[TestClient, Session],
) -> None:
    client, session = report_client
    report = create_report(session)

    response = client.get(f"/api/v1/reports/{report.id}/pdf", headers=auth_header(USER_B))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "REPORT_NOT_FOUND"


def test_build_report_pdf_is_deterministic_for_the_same_content() -> None:
    content = report_content()

    first = build_report_pdf(content)
    second = build_report_pdf(content)

    assert first == second
    assert first.startswith(b"%PDF-1.4")
    assert b"Executive summary" in first or b"Sales data" in first
