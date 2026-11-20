"""Blog revision, regeneration, rate limits, and startup recovery wiring."""

from __future__ import annotations

from collections.abc import Iterator
from time import time
from typing import Any
from uuid import UUID

import jwt
import pytest
from app import main as main_module
from app.api.endpoints import blog as blog_module
from app.config.settings import Settings, get_settings
from app.core.limiter import limiter
from app.db.base import Base
from app.db.models import AgentTask, Conversation, Project
from app.db.repositories.blog import BlogDocumentRepository
from app.db.session import get_db_session
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "blog-revision-test-secret-that-is-long-enough"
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


def _settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": "sqlite+pysqlite://",
        "supabase_jwt_secret": TEST_SECRET,
        "supabase_jwt_audience": "authenticated",
        "euri_api_key": "test-euri-key",
        "text_model": "euri-auto",
        "image_model": "euri-image-fast",
        "blog_media_signing_secret": "test-blog-media-secret",
        "blog_enabled": True,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture
def revision_api(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Session, Conversation, Any, list[UUID]]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    settings = _settings()
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: settings

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    session.add(Project(id=PROJECT_A, owner_id=USER_A, name="My workspace"))
    conversation = Conversation(
        project_id=PROJECT_A,
        owner_id=USER_A,
        title="Blog",
        status="active",
        surface="blog",
    )
    session.add(conversation)
    session.commit()

    document = BlogDocumentRepository.create(
        session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=conversation.id,
        task_id=None,
        version=1,
        brief={
            "topic": "Data quality for revenue teams",
            "audience": "revenue leaders",
            "tone": "analytical",
        },
        status="generating",
    )
    prior = BlogDocumentRepository.complete(
        session,
        document,
        title="Data quality for revenue teams",
        slug="data-quality-for-revenue-teams",
        mode="direct",
        markdown="# Data quality\n\nTrustworthy records improve forecasting.\n",
        word_count=42,
        reading_time_minutes=1,
    )

    started: list[UUID] = []
    monkeypatch.setattr(
        blog_module, "start_blog_task", lambda task_id, _settings: started.append(task_id)
    )
    client = TestClient(application)
    yield client, session, conversation, prior, started
    client.close()
    session.close()
    engine.dispose()


def _task(session: Session, task_id: UUID) -> AgentTask:
    task = session.get(AgentTask, task_id)
    assert task is not None
    return task


def test_revise_creates_a_superseding_version_with_prior_context(
    revision_api: tuple[TestClient, Session, Conversation, Any, list[UUID]],
) -> None:
    client, session, conversation, prior, started = revision_api
    url = f"/api/v1/projects/{PROJECT_A}/blog/documents/{prior.id}/revise"

    response = client.post(
        url,
        json={"instruction": "Make the conclusion shorter and add a checklist."},
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "revision_started"
    assert UUID(body["task_id"]) in started
    session.expire_all()
    task = _task(session, UUID(body["task_id"]))
    assert task.task_type == "blog_revise"
    assert task.state_json["revision_instruction"].startswith("Make the conclusion shorter")
    assert task.state_json["force_refresh"] is False
    assert task.state_json["prior_document_id"] == str(prior.id)
    assert "Trustworthy records" in task.state_json["short_term"]["summary"]
    assert "Make the conclusion shorter" in task.state_json["short_term"]["summary"]
    assert task.state_json["brief"]["audience"] == "revenue leaders"

    document = BlogDocumentRepository.get_for_owner(session, UUID(body["document_id"]), USER_A)
    assert document is not None
    assert document.version == 2
    assert document.supersedes_id == prior.id
    assert document.status == "generating"
    session.expire_all()
    assert prior.status == "ready"
    assert conversation.id == prior.conversation_id


def test_revise_merges_optional_brief_overrides(
    revision_api: tuple[TestClient, Session, Conversation, Any, list[UUID]],
) -> None:
    client, session, _conversation, prior, _started = revision_api

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{prior.id}/revise",
        json={
            "instruction": "Tighten the introduction for executives.",
            "brief": {"tone": "authoritative"},
        },
        headers=auth_header(),
    )

    assert response.status_code == 200
    task = _task(session, UUID(response.json()["task_id"]))
    assert task.state_json["brief"]["tone"] == "authoritative"
    assert task.state_json["brief"]["audience"] == "revenue leaders"


def test_regenerate_keeps_the_brief_and_defaults_to_fresh_research(
    revision_api: tuple[TestClient, Session, Conversation, Any, list[UUID]],
) -> None:
    client, session, _conversation, prior, started = revision_api

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{prior.id}/regenerate",
        json={},
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "processing"
    assert UUID(body["task_id"]) in started
    task = _task(session, UUID(body["task_id"]))
    assert task.task_type == "blog_generate"
    assert task.state_json["force_refresh"] is True
    assert task.state_json["brief"]["topic"] == "Data quality for revenue teams"
    assert "Regenerate the article" in task.state_json["message"]
    document = BlogDocumentRepository.get_for_owner(session, UUID(body["document_id"]), USER_A)
    assert document is not None
    assert document.version == 2
    assert document.supersedes_id == prior.id


def test_regenerate_can_reuse_cached_research(
    revision_api: tuple[TestClient, Session, Conversation, Any, list[UUID]],
) -> None:
    client, session, _conversation, prior, _started = revision_api

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{prior.id}/regenerate",
        json={"force_refresh": False},
        headers=auth_header(),
    )

    assert response.status_code == 200
    task = _task(session, UUID(response.json()["task_id"]))
    assert task.state_json["force_refresh"] is False


def test_revise_rejects_blank_instructions(
    revision_api: tuple[TestClient, Session, Conversation, Any, list[UUID]],
) -> None:
    client, _session, _conversation, prior, started = revision_api

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{prior.id}/revise",
        json={"instruction": "   "},
        headers=auth_header(),
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BLOG_REVISION_REQUIRED"
    assert started == []


def test_revision_routes_enforce_ownership_and_readiness(
    revision_api: tuple[TestClient, Session, Conversation, Any, list[UUID]],
) -> None:
    client, session, _conversation, prior, _started = revision_api
    other_project = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
    generating = BlogDocumentRepository.create(
        session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=prior.conversation_id,
        task_id=None,
        version=2,
        brief={"topic": "Pending"},
        status="generating",
    )

    wrong_user = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{prior.id}/revise",
        json={"instruction": "Shorten the intro."},
        headers=auth_header(USER_B),
    )
    wrong_project = client.post(
        f"/api/v1/projects/{other_project}/blog/documents/{prior.id}/regenerate",
        json={},
        headers=auth_header(),
    )
    not_ready = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{generating.id}/revise",
        json={"instruction": "Shorten the intro."},
        headers=auth_header(),
    )

    assert wrong_user.status_code == 404
    assert wrong_project.status_code == 404
    assert not_ready.status_code == 409
    assert not_ready.json()["error"]["code"] == "BLOG_DOCUMENT_NOT_READY"


def test_blog_rate_limits_use_the_standard_envelope(
    revision_api: tuple[TestClient, Session, Conversation, Any, list[UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _session, conversation, _prior, _started = revision_api
    limited = _settings(blog_rate_limit="2/hour", blog_pdf_rate_limit="1/hour")
    monkeypatch.setattr(blog_module, "get_settings", lambda: limited)
    monkeypatch.setattr(limiter, "enabled", True)
    limiter._storage.reset()  # noqa: SLF001 - test-only limiter reset
    url = f"/api/v1/projects/{PROJECT_A}/blog/sessions/{conversation.id}/messages"

    responses = [
        client.post(url, json={"message": "Write about data quality"}, headers=auth_header())
        for _ in range(3)
    ]

    assert [response.status_code for response in responses] == [200, 200, 429]
    error = responses[-1].json()["error"]
    assert error["code"] == "RATE_LIMIT_EXCEEDED"
    assert error["next_step"]
    assert responses[-1].headers["x-request-id"]
    limiter._storage.reset()  # noqa: SLF001 - leave no state for later tests


def test_pdf_rate_limit_uses_the_standard_envelope(
    revision_api: tuple[TestClient, Session, Conversation, Any, list[UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _session, _conversation, prior, _started = revision_api
    limited = _settings(blog_rate_limit="2/hour", blog_pdf_rate_limit="1/hour")
    monkeypatch.setattr(blog_module, "get_settings", lambda: limited)
    monkeypatch.setattr(limiter, "enabled", True)
    limiter._storage.reset()  # noqa: SLF001 - test-only limiter reset
    url = f"/api/v1/projects/{PROJECT_A}/blog/documents/{prior.id}/pdf"

    first = client.get(url, headers=auth_header())
    second = client.get(url, headers=auth_header())

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    limiter._storage.reset()  # noqa: SLF001 - leave no state for later tests


def test_startup_recovers_stale_blog_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Any] = []
    monkeypatch.setattr(main_module, "_recover_blog_tasks", lambda settings: calls.append(settings))

    with TestClient(create_app()) as _client:
        pass

    assert len(calls) == 1
