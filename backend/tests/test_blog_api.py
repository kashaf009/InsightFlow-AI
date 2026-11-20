"""Blog API part 1: owner scoping, session lifecycle, submission, and state."""

from __future__ import annotations

from collections.abc import Iterator
from time import time
from uuid import UUID

import jwt
import pytest
from app.api.endpoints import blog as blog_module
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import Conversation, Project
from app.db.repositories.blog import BlogDocumentRepository
from app.db.session import get_db_session
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "blog-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")


def auth_header(user_id: UUID = USER_A) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def blog_api(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Session, list[UUID]]]:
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
        euri_api_key="test-euri-key",
        text_model="euri-auto",
        image_model="euri-image-fast",
        blog_media_signing_secret="test-blog-media-secret",
        blog_enabled=True,
    )
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: settings

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    session.add(Project(id=PROJECT_A, owner_id=USER_A, name="My workspace"))
    session.commit()

    started: list[UUID] = []
    monkeypatch.setattr(
        blog_module, "start_blog_task", lambda task_id, _settings: started.append(task_id)
    )
    client = TestClient(application)
    yield client, session, started
    client.close()
    session.close()
    engine.dispose()


def _create_session(client: TestClient, title: str = "Blog") -> str:
    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions",
        json={"title": title},
        headers=auth_header(),
    )
    assert response.status_code == 200
    return response.json()["id"]


def test_auth_is_required(blog_api: tuple[TestClient, Session, list[UUID]]) -> None:
    client, _session, _started = blog_api

    response = client.get(f"/api/v1/projects/{PROJECT_A}/blog/sessions")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_sessions_are_owner_scoped_and_hide_from_chat(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, _started = blog_api
    session_id = _create_session(client)

    mine = client.get(f"/api/v1/projects/{PROJECT_A}/blog/sessions", headers=auth_header())
    other = client.get(f"/api/v1/projects/{PROJECT_A}/blog/sessions", headers=auth_header(USER_B))
    chat = client.get(f"/api/v1/projects/{PROJECT_A}/chat/sessions", headers=auth_header())

    assert [item["id"] for item in mine.json()] == [session_id]
    assert mine.json()[0]["surface"] == "blog"
    # Another user cannot even see the project, let alone its blog sessions.
    assert other.status_code == 404
    assert other.json()["error"]["code"] == "PROJECT_NOT_FOUND"
    assert chat.json() == []


def test_state_enforces_project_and_owner_boundaries(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    other_project = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
    session.add(Project(id=other_project, owner_id=USER_A, name="Other"))
    session.commit()

    wrong_project = client.get(
        f"/api/v1/projects/{other_project}/blog/sessions/{session_id}/state",
        headers=auth_header(),
    )
    wrong_owner = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/state",
        headers=auth_header(USER_B),
    )

    assert wrong_project.status_code == 404
    assert wrong_owner.status_code == 404


def test_send_creates_task_and_generating_document(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, started = blog_api
    session_id = _create_session(client)

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={
            "message": "Write a guide to data quality",
            "brief": {"audience": "data leaders", "research_mode": "always"},
            "client_request_id": "client-1",
        },
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "processing"
    assert body["task_id"] and body["document_id"]
    assert started == [UUID(body["task_id"])]

    from app.db.models import AgentTask

    task = session.get(AgentTask, UUID(body["task_id"]))
    assert task is not None
    assert task.task_type == "blog_generate"
    assert task.status == "pending"
    assert task.state_json["brief"]["topic"] == "Write a guide to data quality"
    assert task.state_json["client_request_id"] == "client-1"

    document = BlogDocumentRepository.get_for_owner(session, UUID(body["document_id"]), USER_A)
    assert document is not None
    assert document.status == "generating"


def test_client_request_id_is_deduplicated(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, started = blog_api
    session_id = _create_session(client)
    url = f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages"
    payload = {"message": "Write a guide to data quality", "client_request_id": "client-1"}

    first = client.post(url, json=payload, headers=auth_header()).json()
    duplicate = client.post(url, json=payload, headers=auth_header()).json()

    assert first["status"] == "processing"
    assert duplicate["status"] == "duplicate"
    assert duplicate["task_id"] == first["task_id"]
    assert duplicate["document_id"] == first["document_id"]
    assert len(started) == 1


def test_state_shape_reports_active_work(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, _started = blog_api
    session_id = _create_session(client)
    sent = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    ).json()

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/state",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["is_generating"] is True
    assert body["active_task"]["task_type"] == "blog_generate"
    assert body["active_document_id"] == sent["document_id"]
    assert len(body["documents"]) == 1
    assert body["documents"][0]["status"] == "generating"
    assert any(message["role"] == "user" for message in body["messages"])
    assert body["thoughts"] == []


def test_disabled_blog_returns_standard_error(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, _started = blog_api
    settings = Settings(
        _env_file=None,
        supabase_jwt_secret=TEST_SECRET,
        supabase_jwt_audience="authenticated",
        blog_enabled=False,
    )
    client.app.dependency_overrides[get_settings] = lambda: settings  # type: ignore[union-attr]

    response = client.get(f"/api/v1/projects/{PROJECT_A}/blog/sessions", headers=auth_header())

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "BLOG_DISABLED"


def test_delete_session_removes_only_blog_conversation(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    chat_id = UUID("c0c0c0c0-0000-4000-8000-000000000001")
    session.add(
        Conversation(
            id=chat_id,
            project_id=PROJECT_A,
            owner_id=USER_A,
            title="Chat",
            surface="chat",
        )
    )
    session.commit()

    deleted = client.delete(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}",
        headers=auth_header(),
    )
    state = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/state",
        headers=auth_header(),
    )
    chat_state = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{chat_id}/state",
        headers=auth_header(),
    )

    assert deleted.status_code == 204
    assert state.status_code == 404
    assert chat_state.status_code == 200
