"""Focused API acceptance tests for NEW_PLAN scenarios (testable without live browser)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from time import time
from typing import Any
from uuid import UUID

import jwt
import pytest
from app.api.endpoints import chat as chat_module
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import Conversation, Dataset, Project
from app.db.repositories.agent_tasks import AgentTaskRepository
from app.db.repositories.reports import ReportRepository
from app.db.session import get_db_session
from app.main import create_app
from app.services.report_content import build_report_content
from app.services.storage import get_cleaned_storage, get_storage
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "acceptance-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
CONVERSATION_A = UUID("c0c0c0c0-0000-4000-8000-000000000001")


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def create_signed_url(
        self,
        key: str,
        expires_in_seconds: int,
        *,
        resource_id: str,
        base_url: str,
    ) -> Any:
        raise NotImplementedError


def auth_header(user_id: UUID = USER_A) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def acceptance_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Session, list[UUID]]]:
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
    storage = FakeStorage()
    application.dependency_overrides[get_storage] = lambda: storage
    application.dependency_overrides[get_cleaned_storage] = lambda: storage

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    session.add(Project(id=PROJECT_A, owner_id=USER_A, name="My workspace"))
    session.add(
        Conversation(
            id=CONVERSATION_A,
            project_id=PROJECT_A,
            owner_id=USER_A,
            title="New analysis",
        )
    )
    session.commit()

    started: list[UUID] = []
    monkeypatch.setattr(chat_module, "start_task", lambda task_id, *_args: started.append(task_id))

    with TestClient(application) as client:
        yield client, session, started

    application.dependency_overrides.clear()
    session.close()
    engine.dispose()


def test_scenario1_file_upload_persists_and_restores_in_chat_state(
    acceptance_client: tuple[TestClient, Session, list[UUID]],
) -> None:
    """Uploaded files/messages remain visible when chat state is reloaded (refresh)."""

    client, session, started = acceptance_client
    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/messages",
        data={"content": "Analyse this data"},
        files=[("files", ("sales.csv", b"order_id,revenue\n1,10\n", "text/csv"))],
        headers=auth_header(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "processing"
    assert body["task_id"] is not None
    assert [str(t) for t in started] == [body["task_id"]]

    session.expire_all()
    state = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    )
    assert state.status_code == 200
    payload = state.json()
    assert any(
        m["role"] == "user" and "Analyse this data" in m["content"] for m in payload["messages"]
    )
    assert any(u["original_filename"] == "sales.csv" for u in payload["uploads"])
    assert payload["conversation"]["id"] == str(CONVERSATION_A)

    # Simulate refresh/new client read: state remains persisted.
    reloaded = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    ).json()
    assert any(u["original_filename"] == "sales.csv" for u in reloaded["uploads"])


def test_scenario4_hitl_state_is_restored_in_chat_state(
    acceptance_client: tuple[TestClient, Session, list[UUID]],
) -> None:
    """A pending HITL decision is returned by state for refresh/session restore."""

    client, session, _started = acceptance_client
    task = AgentTaskRepository.create(
        session,
        CONVERSATION_A,
        PROJECT_A,
        USER_A,
        task_type="upload_process",
        state_json={"human_prompt": "Create a dashboard or report?"},
    )
    AgentTaskRepository.waiting_human(
        session,
        task,
        progress_percent=100,
        current_step="Waiting for your decision",
        state_json={"human_prompt": "Create a dashboard or report?"},
    )

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["needs_human_input"] is True
    assert payload["human_prompt"] == "Create a dashboard or report?"
    assert "dashboard" in payload["actions"]
    assert "report" in payload["actions"]
    assert "both" in payload["actions"]
    assert payload["active_task"]["id"] == str(task.id)
    assert payload["active_task"]["status"] == "waiting_human"


def test_scenario6_report_persists_is_openable_and_exports_pdf(
    acceptance_client: tuple[TestClient, Session, list[UUID]],
) -> None:
    """Persisted report is listable/openable and PDF export path works (owner-scoped)."""

    client, session, _started = acceptance_client
    dataset_id = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")
    session.add(
        Dataset(
            id=dataset_id,
            project_id=PROJECT_A,
            name="Sales data",
            source_filename="sales.csv",
            original_storage_path="private/raw/acceptance.csv",
        )
    )
    session.commit()

    content = build_report_content(
        project_id=PROJECT_A,
        dataset_id=dataset_id,
        dataset_name="Sales data",
        conversation_id=CONVERSATION_A,
        analysis_run_id=None,
        dashboard_id=None,
        analysis_summary={
            "kind": "tabular",
            "row_count": 120,
            "column_count": 3,
            "observations": ["Revenue was $865.50 across the period."],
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
            "missing_value_count": 0,
            "missing_value_percent": 0.0,
            "duplicate_row_count": 0,
            "columns": [],
            "anomalies": [],
        },
        cleaning={"applied": False, "reasons": []},
        dashboard_spec=None,
        widget_views=None,
        generated_at=datetime.now(UTC),
    )
    report = ReportRepository.create(
        session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        dataset_id=dataset_id,
        conversation_id=CONVERSATION_A,
        analysis_run_id=None,
        dashboard_id=None,
        title="Sales data analysis report",
        content_json=content.model_dump(mode="json"),
    )

    listing = client.get(
        f"/api/v1/projects/{PROJECT_A}/reports",
        headers=auth_header(),
    )
    assert listing.status_code == 200
    listed = listing.json()
    items = listed.get("items", listed.get("reports", []))
    assert any(item["id"] == str(report.id) for item in items)

    detail = client.get(f"/api/v1/reports/{report.id}", headers=auth_header())
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["id"] == str(report.id)
    assert payload.get("title") or payload.get("content")

    pdf = client.get(f"/api/v1/reports/{report.id}/pdf", headers=auth_header())
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF")

    # Owner isolation: another user cannot export/open.
    foreign = client.get(
        f"/api/v1/reports/{report.id}/pdf",
        headers=auth_header(UUID("22222222-2222-4222-8222-222222222222")),
    )
    assert foreign.status_code in (403, 404)
