"""Blog API: owner scoping, lifecycle, streaming, documents, and deliverables."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from time import time
from uuid import UUID, uuid4

import jwt
import pytest
from app.api.endpoints import blog as blog_module
from app.blog import orchestration, pdf_cache
from app.blog.cancellation import clear_cancel, is_cancel_requested, request_pause
from app.blog.media import _signature, signed_media_url
from app.config.settings import Settings, get_settings
from app.core.errors import StorageConfigurationError, StorageWriteError
from app.db.base import Base
from app.db.models import (
    AgentTask,
    BlogDocument,
    BlogImage,
    BlogSource,
    Conversation,
    Message,
    Project,
)
from app.db.repositories.agent_tasks import AgentTaskRepository
from app.db.repositories.agent_thoughts import AgentThoughtRepository
from app.db.repositories.blog import (
    BlogDocumentRepository,
    BlogImageRepository,
    BlogSourceRepository,
)
from app.db.session import get_db_session
from app.main import create_app
from app.services.events import event_bus
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from blog_fixtures import _tiny_png, make_plan, make_sources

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


class FakeMediaStorage:
    """In-memory private object store for image and PDF bytes."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.objects[key] = content
        self.content_types[key] = content_type

    def get(self, key: str) -> bytes:
        if key not in self.objects:
            raise StorageWriteError()
        return self.objects[key]

    def exists(self, key: str) -> bool:
        return key in self.objects

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


@pytest.fixture
def blog_media(
    monkeypatch: pytest.MonkeyPatch,
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> tuple[TestClient, Session, FakeMediaStorage]:
    client, session, _started = blog_api
    storage = FakeMediaStorage()
    monkeypatch.setattr(blog_module, "get_storage_for_bucket", lambda _settings, _bucket: storage)
    return client, session, storage


def _ready_document(
    session: Session,
    conversation_id: UUID,
    *,
    version: int = 1,
    markdown: str | None = None,
    topic: str = "Data quality for revenue teams",
) -> BlogDocument:
    document = BlogDocumentRepository.create(
        session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=conversation_id,
        task_id=None,
        version=version,
        brief={"topic": topic},
        status="generating",
    )
    sources = make_sources()
    research = {
        "queries": ["data quality"],
        "summary": "Reliable records support better forecasts.",
        "key_facts": [],
        "sources": sources,
        "gaps": [],
    }
    return BlogDocumentRepository.complete(
        session,
        document,
        title=topic,
        slug="data-quality-for-revenue-teams",
        mode="direct",
        markdown=markdown or "# Data quality\n\nTrustworthy records improve forecasting.\n",
        word_count=42,
        reading_time_minutes=1,
        plan=make_plan(),
        research=research,
        seo={
            "slug": "data-quality-for-revenue-teams",
            "meta_title": "Data quality for revenue teams",
            "meta_description": "A practical guide to trustworthy revenue data.",
            "keywords": ["data quality"],
        },
        quality={"passed": True, "score": 0.92, "issues": [], "required_revisions": []},
        warnings=["minor formatting warning"],
    )


def _add_sources_and_image(
    session: Session, document: BlogDocument, storage: FakeMediaStorage | None = None
) -> BlogImage:
    BlogSourceRepository.replace_for_blog(session, document.id, make_sources())
    image = BlogImageRepository.create(
        session,
        blog_id=document.id,
        owner_id=USER_A,
        role="cover",
        section_id=None,
        anchor="#intro",
        prompt="An editorial illustration about trustworthy data",
        negative_prompt=None,
        alt_text="Abstract data illustration",
        caption="Cover illustration",
        provider="euri",
        model="euri-image-fast",
        size="1024x1024",
        storage_path=f"blog/{USER_A}/{document.id}/cover.png",
        width=1024,
        height=1024,
        byte_count=64,
    )
    if storage is not None:
        storage.put(image.storage_path or "", _tiny_png(), "image/png")
    BlogDocumentRepository.set_cover(session, document, image.id)
    return image


def _completed_task(session: Session, conversation_id: UUID) -> AgentTask:
    task = AgentTaskRepository.create(
        session,
        conversation_id,
        PROJECT_A,
        USER_A,
        "blog_generate",
        state_json={},
    )
    return AgentTaskRepository.complete(session, task, {"status": "completed"})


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


def test_send_queues_generation_from_sync_endpoint(
    monkeypatch: pytest.MonkeyPatch,
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, _started = blog_api
    session_id = _create_session(client)
    worker_started = threading.Event()

    monkeypatch.setattr(orchestration, "_scheduler_loop", None)
    monkeypatch.setattr(orchestration, "run_blog_task", lambda *_a, **_k: worker_started.set())
    monkeypatch.setattr(blog_module, "start_blog_task", orchestration.start_blog_task)

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    )

    assert response.status_code == 200
    assert worker_started.wait(timeout=2)


def test_send_marks_rows_failed_when_scheduling_fails(
    monkeypatch: pytest.MonkeyPatch,
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)

    def fail_to_schedule(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("no running event loop")

    monkeypatch.setattr(blog_module, "start_blog_task", fail_to_schedule)

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "BLOG_TASK_SCHEDULE_FAILED"
    task = session.scalars(
        select(AgentTask).where(AgentTask.conversation_id == UUID(session_id))
    ).first()
    document = session.scalars(
        select(BlogDocument).where(BlogDocument.conversation_id == UUID(session_id))
    ).first()
    assert task is not None and task.status == "failed"
    assert document is not None and document.status == "failed"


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
    assert body["active_task"]["current_step"] == "Queued"
    assert body["active_task"]["estimate_range_label"]
    assert body["active_task"]["estimated_remaining_seconds"] > 0
    assert body["active_document_id"] == sent["document_id"]
    assert len(body["documents"]) == 1
    assert body["documents"][0]["status"] == "generating"
    assert any(message["role"] == "user" for message in body["messages"])
    assert body["thoughts"] == []


def test_cancel_stops_the_active_blog_task(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    sent = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    ).json()

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/cancel",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["task_id"] == sent["task_id"]
    session.expire_all()
    task = session.get(AgentTask, UUID(sent["task_id"]))
    assert task is not None
    assert task.status == "cancelled"
    assert task.lease_expires_at is None
    document = session.get(BlogDocument, UUID(sent["document_id"]))
    assert document is not None
    assert document.status == "failed"


def test_cancel_is_safe_when_nothing_is_running(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, _started = blog_api
    session_id = _create_session(client)

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/cancel",
        headers=auth_header(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "task_id": None,
        "status": "idle",
        "message": "Nothing is running in this blog session.",
    }


def test_pause_preserves_checkpoint_document_and_thread(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    sent = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    ).json()
    conversation_id = UUID(session_id)
    task_id = UUID(sent["task_id"])
    document_id = UUID(sent["document_id"])
    session.expire_all()
    task_before = session.get(AgentTask, task_id)
    document_before = session.get(BlogDocument, document_id)
    assert task_before is not None and document_before is not None
    checkpoint = dict(task_before.state_json)
    document_status = document_before.status
    document_markdown = document_before.content_markdown
    message_count = len(
        session.scalars(select(Message).where(Message.conversation_id == conversation_id)).all()
    )

    queue = event_bus.subscribe(conversation_id)
    try:
        response = client.post(
            f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/pause",
            headers=auth_header(),
        )
    finally:
        event_bus.unsubscribe(conversation_id, queue)

    assert response.status_code == 200
    assert response.json() == {
        "task_id": str(task_id),
        "status": "paused",
        "message": "Paused by you.",
    }
    assert is_cancel_requested(task_id)
    events = []
    while not queue.empty():
        events.append(queue.get_nowait())
    assert any(event["type"] == "task" for event in events)
    assert any(event["type"] == "paused" for event in events)
    assert not any(event["type"] in {"done", "cancelled"} for event in events)

    session.expire_all()
    task_after = session.get(AgentTask, task_id)
    document_after = session.get(BlogDocument, document_id)
    assert task_after is not None and document_after is not None
    assert task_after.status == "paused"
    assert task_after.current_step == "Paused by you"
    assert task_after.lease_expires_at is None
    assert task_after.state_json == checkpoint
    assert document_after.status == document_status
    assert document_after.content_markdown == document_markdown
    assert (
        len(
            session.scalars(select(Message).where(Message.conversation_id == conversation_id)).all()
        )
        == message_count
    )

    state = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/state",
        headers=auth_header(),
    ).json()
    assert state["active_task"]["status"] == "paused"
    assert state["is_generating"] is False
    assert state["active_document_id"] == str(document_id)
    assert state["documents"][0]["status"] == document_status
    clear_cancel(task_id)


def test_pause_is_owner_and_task_scoped(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    sent = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    ).json()
    task_id = UUID(sent["task_id"])

    wrong_owner = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/pause",
        headers=auth_header(USER_B),
    )
    wrong_project = client.post(
        f"/api/v1/projects/{uuid4()}/blog/sessions/{session_id}/pause",
        headers=auth_header(),
    )
    stale = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/pause",
        json={"task_id": str(uuid4())},
        headers=auth_header(),
    )

    assert wrong_owner.status_code in {403, 404}
    assert wrong_project.status_code in {403, 404}
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_TASK"
    session.expire_all()
    task = session.get(AgentTask, task_id)
    assert task is not None
    assert task.status in {"pending", "running"}
    clear_cancel(task_id)


def test_pause_is_safe_when_nothing_is_running(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, _started = blog_api
    session_id = _create_session(client)

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/pause",
        headers=auth_header(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "task_id": None,
        "status": "idle",
        "message": "Nothing is running in this blog session.",
    }


def test_resume_requeues_paused_task_and_clears_stale_event(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, started = blog_api
    session_id = _create_session(client)
    sent = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    ).json()
    task_id = UUID(sent["task_id"])
    document_id = UUID(sent["document_id"])
    assert (
        client.post(
            f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/pause",
            headers=auth_header(),
        ).json()["status"]
        == "paused"
    )
    session.expire_all()
    task_before = session.get(AgentTask, task_id)
    document_before = session.get(BlogDocument, document_id)
    assert task_before is not None and document_before is not None
    checkpoint = dict(task_before.state_json)
    document_status = document_before.status
    document_markdown = document_before.content_markdown

    request_pause(task_id)
    assert is_cancel_requested(task_id)
    queue = event_bus.subscribe(UUID(session_id))
    try:
        response = client.post(
            f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/resume",
            json={"task_id": str(task_id)},
            headers=auth_header(),
        )
    finally:
        event_bus.unsubscribe(UUID(session_id), queue)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(task_id)
    assert body["status"] == "pending"
    assert body["current_step"] == "Resuming from checkpoint"
    assert len(started) == 2 and all(item == task_id for item in started)
    assert not is_cancel_requested(task_id)
    events = []
    while not queue.empty():
        events.append(queue.get_nowait())
    assert any(event["type"] == "task" for event in events)
    assert not any(event["type"] in {"done", "cancelled"} for event in events)

    session.expire_all()
    task_after = session.get(AgentTask, task_id)
    document_after = session.get(BlogDocument, document_id)
    assert task_after is not None and document_after is not None
    assert task_after.status == "pending"
    assert task_after.lease_expires_at is None
    assert task_after.state_json == checkpoint
    assert document_after.status == document_status
    assert document_after.content_markdown == document_markdown
    clear_cancel(task_id)


def test_resume_is_owner_session_project_and_task_scoped(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    sent = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    ).json()
    task_id = UUID(sent["task_id"])
    assert (
        client.post(
            f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/pause",
            headers=auth_header(),
        ).status_code
        == 200
    )
    other_session = _create_session(client)

    wrong_session = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{other_session}/resume",
        headers=auth_header(),
    )
    wrong_owner = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/resume",
        headers=auth_header(USER_B),
    )
    wrong_project = client.post(
        f"/api/v1/projects/{uuid4()}/blog/sessions/{session_id}/resume",
        headers=auth_header(),
    )
    stale = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/resume",
        json={"task_id": str(uuid4())},
        headers=auth_header(),
    )

    assert wrong_session.status_code == 409
    assert wrong_session.json()["error"]["code"] == "NO_PAUSED_TASK"
    assert wrong_owner.status_code in {403, 404}
    assert wrong_project.status_code in {403, 404}
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_TASK"
    session.expire_all()
    task = session.get(AgentTask, task_id)
    assert task is not None
    assert task.status == "paused"
    clear_cancel(task_id)


def test_resume_rejects_a_task_that_is_not_paused(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, _started = blog_api
    session_id = _create_session(client)
    client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/messages",
        json={"message": "Write a guide to data quality"},
        headers=auth_header(),
    )

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/resume",
        headers=auth_header(),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NO_PAUSED_TASK"


def test_state_reports_resource_counts_for_every_version(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    conversation = session.scalar(select(Conversation).where(Conversation.id == UUID(session_id)))
    assert conversation is not None

    for version in (1, 2):
        document = BlogDocumentRepository.create(
            session,
            owner_id=USER_A,
            project_id=PROJECT_A,
            conversation_id=conversation.id,
            task_id=None,
            version=version,
            brief={"topic": "Data quality", "target_word_count": 600},
            status="ready",
        )
        document.content_markdown = f"# Version {version}\n\n## Section\n\nBody."
        for index, source in enumerate(make_sources()[: version + 1]):
            session.add(
                BlogSource(
                    blog_id=document.id,
                    source_key=f"v{version}-s{index}",
                    url=source["url"],
                    title=source["title"],
                    domain=source["domain"],
                    snippet=source["snippet"],
                    score=source["score"],
                    credibility=source["credibility"],
                )
            )
        for index in range(version):
            session.add(
                BlogImage(
                    blog_id=document.id,
                    owner_id=USER_A,
                    role="inline",
                    prompt="a test image",
                    alt_text="test",
                    status="ready",
                    storage_path=f"v{version}-{index}.png",
                )
            )
    session.commit()

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/state",
        headers=auth_header(),
    )

    assert response.status_code == 200
    versions = {item["version"]: item for item in response.json()["documents"]}
    assert versions[1]["source_count"] == 2
    assert versions[1]["image_count"] == 1
    assert versions[2]["source_count"] == 3
    assert versions[2]["image_count"] == 2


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


def test_delete_session_cleans_up_generated_media(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, storage = blog_media
    session_id = _create_session(client)
    document = _ready_document(session, UUID(session_id))
    image = _add_sources_and_image(session, document, storage)
    key = image.storage_path or ""
    pdf_key = f"blog/{USER_A}/{document.id}/article.pdf"
    BlogDocumentRepository.update_pdf(session, document, pdf_key, document.version)
    storage.put(pdf_key, _tiny_png(), "application/pdf")
    assert key in storage.objects
    assert pdf_key in storage.objects

    deleted = client.delete(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}",
        headers=auth_header(),
    )

    assert deleted.status_code == 204
    assert key not in storage.objects
    assert pdf_key not in storage.objects


def test_delete_session_succeeds_when_media_storage_is_unavailable(
    blog_api: tuple[TestClient, Session, list[UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _session, _started = blog_api

    def unavailable(_settings: Settings, _bucket: str) -> None:
        raise StorageConfigurationError()

    monkeypatch.setattr(blog_module, "get_storage_for_bucket", unavailable)
    session_id = _create_session(client)

    deleted = client.delete(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}",
        headers=auth_header(),
    )

    assert deleted.status_code == 204


def test_stream_replays_thoughts_task_and_done(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    conversation_id = UUID(session_id)
    task = _completed_task(session, conversation_id)
    AgentThoughtRepository.create(
        session,
        task.id,
        conversation_id,
        "thought",
        "Chose a direct route",
        {"node": "router"},
    )

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/stream",
        headers={**auth_header(), "Accept": "text/event-stream"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert "event: thought" in response.text
    assert "Chose a direct route" in response.text
    assert "event: task" in response.text
    assert "event: done" in response.text
    assert "human_input" not in response.text


def test_stream_replays_typed_research_events(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, session, _started = blog_api
    session_id = _create_session(client)
    conversation_id = UUID(session_id)
    task = _completed_task(session, conversation_id)
    AgentThoughtRepository.create(
        session,
        task.id,
        conversation_id,
        "thought",
        'Searching: "data quality benchmarks"',
        {"phase": "search_query", "query": "data quality benchmarks"},
    )
    AgentThoughtRepository.create(
        session,
        task.id,
        conversation_id,
        "thought",
        "Found: HBR — hbr.org",
        {
            "phase": "source_found",
            "query": "data quality benchmarks",
            "title": "HBR",
            "url": "https://hbr.org/quality",
            "domain": "hbr.org",
            "score": 0.8,
        },
    )

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/stream",
        headers={**auth_header(), "Accept": "text/event-stream"},
    )

    assert response.status_code == 200
    assert "event: search_query" in response.text
    assert "event: source" in response.text
    assert "data quality benchmarks" in response.text
    assert "https://hbr.org/quality" in response.text


def test_stream_is_owner_and_project_scoped(
    blog_api: tuple[TestClient, Session, list[UUID]],
) -> None:
    client, _session, _started = blog_api
    session_id = _create_session(client)
    other_project = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")

    wrong_user = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/sessions/{session_id}/stream",
        headers=auth_header(USER_B),
    )
    wrong_project = client.get(
        f"/api/v1/projects/{other_project}/blog/sessions/{session_id}/stream",
        headers=auth_header(),
    )

    assert wrong_user.status_code == 404
    assert wrong_project.status_code == 404


def test_document_returns_full_payload(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    _add_sources_and_image(session, document, storage)

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["status"] == "ready"
    assert body["summary"]["source_count"] == 3
    assert body["summary"]["image_count"] == 1
    assert body["summary"]["has_cover"] is True
    assert "Trustworthy records" in body["content_markdown"]
    assert body["plan"]["title"] == "Data Quality for Revenue Teams"
    assert body["research"]["summary"] == "Reliable records support better forecasts."
    assert body["seo"]["slug"] == "data-quality-for-revenue-teams"
    assert body["quality"]["passed"] is True
    assert body["warnings"] == ["minor formatting warning"]
    assert [source["source_key"] for source in body["sources"]] == ["s1", "s2", "s3"]
    assert body["images"][0]["url"].startswith("/api/v1/blog/media/")


def test_document_not_ready_returns_standard_error(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, _storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = BlogDocumentRepository.create(
        session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=conversation_id,
        task_id=None,
        version=1,
        brief={"topic": "Pending article"},
        status="generating",
    )

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}",
        headers=auth_header(),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "BLOG_DOCUMENT_NOT_READY"


def test_preview_serves_partial_content_for_a_generating_document(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, _storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = BlogDocumentRepository.create(
        session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=conversation_id,
        task_id=None,
        version=1,
        brief={"topic": "Live preview article"},
        status="generating",
    )
    url = f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}/preview"

    empty = client.get(url, headers=auth_header())
    assert empty.status_code == 200
    assert empty.json()["status"] == "generating"
    assert empty.json()["is_partial"] is True
    assert empty.json()["markdown"] == ""

    BlogDocumentRepository.update_draft(
        session,
        document,
        title="Live preview article",
        markdown="# Live preview article\n\n## Introduction\n\n_This section is being written…_\n",
        word_count=12,
        reading_time_minutes=1,
    )
    first = client.get(url, headers=auth_header())
    assert first.status_code == 200
    body = first.json()
    assert body["status"] == "generating"
    assert body["is_partial"] is True
    assert "being written" in body["markdown"]
    assert body["etag"] == first.headers["etag"]

    BlogDocumentRepository.update_draft(
        session,
        document,
        title="Live preview article",
        markdown="# Live preview article\n\n## Introduction\n\nA finished introduction.\n",
        word_count=20,
        reading_time_minutes=1,
    )
    second = client.get(url, headers=auth_header())
    assert second.status_code == 200
    assert second.json()["etag"] != body["etag"]

    wrong_user = client.get(url, headers=auth_header(USER_B))
    assert wrong_user.status_code == 404


def test_document_is_owner_and_project_scoped(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, _storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    other_project = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")

    wrong_user = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}",
        headers=auth_header(USER_B),
    )
    wrong_project = client.get(
        f"/api/v1/projects/{other_project}/blog/documents/{document.id}",
        headers=auth_header(),
    )

    assert wrong_user.status_code == 404
    assert wrong_user.json()["error"]["code"] == "BLOG_NOT_FOUND"
    assert wrong_project.status_code == 404


def test_preview_etag_changes_when_content_is_regenerated(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    _add_sources_and_image(session, document, storage)
    url = f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}/preview"

    first = client.get(url, headers=auth_header())
    assert first.status_code == 200
    body = first.json()
    assert body["etag"] == first.headers["etag"]
    assert body["etag"].startswith('"') and body["etag"].endswith('"')
    assert "token=" in body["images"][0]["url"]
    assert body["sources"][0]["id"] == "s1"

    BlogDocumentRepository.complete(
        session,
        document,
        title=document.title,
        slug=document.slug,
        mode=document.mode,
        markdown="# Data quality\n\nRegenerated with a different conclusion.\n",
        word_count=48,
        reading_time_minutes=1,
    )
    second = client.get(url, headers=auth_header())

    assert second.status_code == 200
    assert second.json()["etag"] != body["etag"]
    assert second.headers["etag"] == second.json()["etag"]


def test_pdf_returns_bytes_and_caches_one_copy(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    _add_sources_and_image(session, document, storage)
    url = f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}/pdf"

    first = client.get(url, headers=auth_header())
    assert first.status_code == 200
    assert first.headers["content-type"].startswith("application/pdf")
    assert 'filename="data-quality-for-revenue-teams.pdf"' in first.headers["content-disposition"]
    assert first.content.startswith(b"%PDF-")
    session.expire_all()
    cached = session.get(BlogDocument, document.id)
    assert cached is not None
    assert cached.pdf_storage_path
    assert len(storage.objects) == 2  # cover image plus cached PDF

    second = client.get(url, headers=auth_header())
    assert second.content == first.content
    assert len(storage.objects) == 2


def test_pdf_stale_cache_falls_back_to_a_fresh_render(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    _add_sources_and_image(session, document, storage)
    url = f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}/pdf"

    first = client.get(url, headers=auth_header())
    assert first.status_code == 200
    session.expire_all()
    cached = session.get(BlogDocument, document.id)
    assert cached is not None and cached.pdf_storage_path
    # Simulate a stale cache entry that no longer holds PDF bytes.
    storage.objects[cached.pdf_storage_path] = b"<html>stale</html>"

    second = client.get(url, headers=auth_header())

    assert second.status_code == 200
    assert second.content.startswith(b"%PDF-")
    assert second.headers["content-disposition"] == first.headers["content-disposition"]
    assert storage.objects[cached.pdf_storage_path].startswith(b"%PDF-")


def test_pdf_warm_endpoint_prepares_a_reusable_download(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session, storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    _add_sources_and_image(session, document, storage)
    warm_url = f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}/pdf/warm"

    response = client.post(warm_url, headers=auth_header())

    assert response.status_code == 202
    assert response.json()["status"] in {"ready", "warming"}
    session.expire_all()
    cached = session.get(BlogDocument, document.id)
    assert cached is not None and cached.pdf_storage_path
    assert any(key.endswith(".pdf") for key in storage.objects)

    # The later click must be served from the warm copy without another render.
    monkeypatch.setattr(pdf_cache, "build_blog_pdf", lambda *_args, **_kwargs: 1 / 0)
    downloaded = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}/pdf",
        headers=auth_header(),
    )
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"%PDF-")


def test_pdf_render_failure_returns_standard_error(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session, _storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    monkeypatch.setattr(pdf_cache, "build_blog_pdf", lambda *_args, **_kwargs: 1 / 0)

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/blog/documents/{document.id}/pdf",
        headers=auth_header(),
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "BLOG_PDF_FAILED"


def test_media_returns_bytes_for_a_valid_capability_link(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    image = _add_sources_and_image(session, document, storage)
    settings: Settings = client.app.dependency_overrides[get_settings]()  # type: ignore[union-attr]
    url = signed_media_url(settings, image_id=image.id, owner_id=USER_A)
    assert url is not None

    response = client.get(url)

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert "max-age=31536000" in response.headers["cache-control"]
    assert "immutable" in response.headers["cache-control"]
    assert response.content == _tiny_png()


def test_media_rejects_expired_and_foreign_tokens(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, session, storage = blog_media
    conversation_id = UUID(_create_session(client))
    document = _ready_document(session, conversation_id)
    image = _add_sources_and_image(session, document, storage)
    settings: Settings = client.app.dependency_overrides[get_settings]()  # type: ignore[union-attr]
    secret = settings.resolved_blog_media_secret or ""

    expired_at = int(time()) - 10
    expired = f"{USER_A}.{expired_at}.{_signature(secret, str(image.id), str(USER_A), expired_at)}"
    foreign = signed_media_url(settings, image_id=image.id, owner_id=USER_B)
    assert foreign is not None

    expired_response = client.get(f"/api/v1/blog/media/{image.id}?token={expired}")
    foreign_response = client.get(foreign)
    missing_response = client.get(f"/api/v1/blog/media/{image.id}")

    assert expired_response.status_code == 403
    assert expired_response.json()["error"]["code"] == "BLOG_MEDIA_LINK_INVALID"
    assert foreign_response.status_code == 403
    assert missing_response.status_code == 422


def test_media_rejects_unknown_image(
    blog_media: tuple[TestClient, Session, FakeMediaStorage],
) -> None:
    client, _session, _storage = blog_media
    settings: Settings = client.app.dependency_overrides[get_settings]()  # type: ignore[union-attr]
    unknown = uuid4()
    url = signed_media_url(settings, image_id=unknown, owner_id=USER_A)
    assert url is not None

    response = client.get(url)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "BLOG_MEDIA_LINK_INVALID"
