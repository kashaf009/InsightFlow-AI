"""Tests for the single auto-created workspace endpoint."""

from __future__ import annotations

from collections.abc import Iterator
from time import time
from uuid import UUID

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import Project
from app.db.readiness import _SURFACE_SUPPORT_CACHE
from app.db.repositories.conversations import ConversationRepository
from app.db.session import get_db_session
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "workspace-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")


def auth_header(user_id: UUID = USER_A) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def workspace_client() -> Iterator[tuple[TestClient, Session]]:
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
    with TestClient(application) as client:
        yield client, session
    session.close()
    engine.dispose()


def test_workspace_requires_a_valid_token(
    workspace_client: tuple[TestClient, Session],
) -> None:
    client, _session = workspace_client

    response = client.get("/api/v1/workspace")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_get_workspace_before_creation_returns_no_project(
    workspace_client: tuple[TestClient, Session],
) -> None:
    client, _session = workspace_client

    response = client.get("/api/v1/workspace", headers=auth_header())

    assert response.status_code == 200
    body = response.json()
    assert body["project_id"] is None
    assert body["name"] is None
    assert body["created_at"] is None
    assert body["conversations"] == []


def test_post_workspace_creates_one_project_and_is_idempotent(
    workspace_client: tuple[TestClient, Session],
) -> None:
    client, session = workspace_client

    first = client.post("/api/v1/workspace", headers=auth_header())
    second = client.post("/api/v1/workspace", headers=auth_header())

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["project_id"] == second.json()["project_id"]
    assert first.json()["name"] == "My workspace"
    assert [item["title"] for item in first.json()["conversations"]] == ["New analysis"]
    assert first.json()["conversations"][0]["id"] == second.json()["conversations"][0]["id"]
    count = session.scalar(
        select(func.count()).select_from(Project).where(Project.owner_id == USER_A)
    )
    assert count == 1


def test_workspace_reuses_existing_chats_without_auto_creating_more(
    workspace_client: tuple[TestClient, Session],
) -> None:
    client, session = workspace_client
    first = client.post("/api/v1/workspace", headers=auth_header()).json()
    project_id = UUID(first["project_id"])
    ConversationRepository.create(session, project_id, USER_A, "Revenue review")

    reopened = client.post("/api/v1/workspace", headers=auth_header())

    assert reopened.status_code == 200
    assert {item["title"] for item in reopened.json()["conversations"]} == {
        "New analysis",
        "Revenue review",
    }
    assert len(reopened.json()["conversations"]) == 2


def test_workspace_lists_only_the_owners_conversations(
    workspace_client: tuple[TestClient, Session],
) -> None:
    client, session = workspace_client

    created = client.post("/api/v1/workspace", headers=auth_header()).json()
    project_id = UUID(created["project_id"])
    conversation = ConversationRepository.create(session, project_id, USER_A, "Revenue review")

    own = client.get("/api/v1/workspace", headers=auth_header())
    foreign = client.get("/api/v1/workspace", headers=auth_header(USER_B))

    assert own.status_code == 200
    own_ids = {item["id"] for item in own.json()["conversations"]}
    assert str(conversation.id) in own_ids
    assert len(own_ids) == 2
    assert foreign.json()["project_id"] is None
    assert foreign.json()["conversations"] == []


def test_each_owner_receives_an_isolated_workspace(
    workspace_client: tuple[TestClient, Session],
) -> None:
    client, _session = workspace_client

    first = client.post("/api/v1/workspace", headers=auth_header(USER_A)).json()
    second = client.post("/api/v1/workspace", headers=auth_header(USER_B)).json()

    assert first["project_id"] != second["project_id"]
    assert (
        client.get("/api/v1/workspace", headers=auth_header(USER_A)).json()["project_id"]
        == first["project_id"]
    )
    assert (
        client.get("/api/v1/workspace", headers=auth_header(USER_B)).json()["project_id"]
        == second["project_id"]
    )


def test_workspace_opens_against_legacy_conversation_schema_without_surface() -> None:
    """Pre-0007 databases must not break the analysis workspace."""

    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    _SURFACE_SUPPORT_CACHE.pop(id(engine), None)
    with engine.begin() as connection:
        connection.execute(
            text(
                "create table projects ("
                "id varchar primary key, "
                "owner_id varchar not null, "
                "name varchar not null, "
                "created_at datetime)"
            )
        )
        connection.execute(
            text(
                "create table conversations ("
                "id varchar primary key, "
                "project_id varchar not null, "
                "owner_id varchar not null, "
                "title varchar, "
                "status varchar not null, "
                "metadata_json json, "
                "created_at datetime, "
                "updated_at datetime)"
            )
        )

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
    try:
        with TestClient(application) as client:
            response = client.post("/api/v1/workspace", headers=auth_header())
            assert response.status_code == 200
            body = response.json()
            assert body["project_id"] is not None
            assert body["name"] == "My workspace"
            assert [item["title"] for item in body["conversations"]] == ["New analysis"]

            project_id = UUID(body["project_id"])
            ConversationRepository.create(session, project_id, USER_A, "Revenue review")
            listed = client.get("/api/v1/workspace", headers=auth_header())
            assert listed.status_code == 200
            assert {item["title"] for item in listed.json()["conversations"]} == {
                "New analysis",
                "Revenue review",
            }
    finally:
        session.close()
        engine.dispose()


def test_chat_sessions_work_against_legacy_conversation_schema_without_surface() -> None:
    """Chat session endpoints must stay usable before migration 0007."""

    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    _SURFACE_SUPPORT_CACHE.pop(id(engine), None)
    with engine.begin() as connection:
        connection.execute(
            text(
                "create table projects ("
                "id varchar primary key, "
                "owner_id varchar not null, "
                "name varchar not null, "
                "created_at datetime)"
            )
        )
        connection.execute(
            text(
                "create table conversations ("
                "id varchar primary key, "
                "project_id varchar not null, "
                "owner_id varchar not null, "
                "title varchar, "
                "status varchar not null, "
                "metadata_json json, "
                "created_at datetime, "
                "updated_at datetime)"
            )
        )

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
    try:
        with TestClient(application) as client:
            workspace = client.post("/api/v1/workspace", headers=auth_header())
            assert workspace.status_code == 200
            project_id = workspace.json()["project_id"]

            created = client.post(
                f"/api/v1/projects/{project_id}/chat/sessions",
                headers=auth_header(),
                json={"title": "Legacy analysis"},
            )
            assert created.status_code == 200
            conversation_id = created.json()["id"]
            assert created.json()["title"] == "Legacy analysis"

            listed = client.get(
                f"/api/v1/projects/{project_id}/chat/sessions",
                headers=auth_header(),
            )
            assert listed.status_code == 200
            listed_ids = {item["id"] for item in listed.json()}
            assert conversation_id in listed_ids
            assert len(listed_ids) == 2

            deleted = client.delete(
                f"/api/v1/projects/{project_id}/chat/sessions/{conversation_id}",
                headers=auth_header(),
            )
            assert deleted.status_code == 204
    finally:
        session.close()
        engine.dispose()
