"""Tests for the unified chat endpoints: sessions, uploads, state, and HITL."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from time import time
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from app.api.endpoints import chat as chat_module
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import AgentTask, AgentThought, Conversation, Dataset, DatasetVersion, Project
from app.db.repositories.agent_tasks import AgentTaskRepository
from app.db.repositories.agent_thoughts import AgentThoughtRepository
from app.db.repositories.messages import MessageRepository
from app.db.repositories.uploads import UploadRepository
from app.db.session import get_db_session
from app.main import create_app
from app.services.chat_control import clear as clear_chat_control
from app.services.chat_control import is_pause_requested, is_stop_requested
from app.services.memory import remember
from app.services.storage import get_cleaned_storage, get_storage
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "chat-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
CONVERSATION_A = UUID("c0c0c0c0-0000-4000-8000-000000000001")


class FakeStorage:
    """In-memory stand-in for the private object store."""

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


def make_task(
    session: Session,
    *,
    status: str = "running",
    state_json: dict[str, Any] | None = None,
) -> AgentTask:
    task = AgentTaskRepository.create(
        session,
        conversation_id=CONVERSATION_A,
        project_id=PROJECT_A,
        owner_id=USER_A,
        task_type="analysis",
        state_json=state_json or {"keep": "checkpoint"},
    )
    task.status = status
    task.completed_steps = ["ingest"]
    task.step_index = 1
    task.progress_percent = 20
    task.current_step = "Analyzing"
    task.lease_expires_at = datetime.now(UTC) + timedelta(minutes=5)
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


@pytest.fixture
def chat_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Session, list[UUID], FakeStorage]]:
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
        yield client, session, started, storage
    session.close()
    engine.dispose()


def test_create_and_list_sessions_are_owner_scoped(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, _session, _started, _storage = chat_client

    created = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions",
        json={"title": "Revenue review"},
        headers=auth_header(),
    )
    listed = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions",
        headers=auth_header(),
    )
    foreign = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions",
        json={"title": "Foreign"},
        headers=auth_header(USER_B),
    )

    assert created.status_code == 200
    assert created.json()["title"] == "Revenue review"
    assert listed.status_code == 200
    assert str(created.json()["id"]) in [item["id"] for item in listed.json()]
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "PROJECT_NOT_FOUND"


def test_message_without_a_file_prompts_for_an_upload(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, started, _storage = chat_client

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/messages",
        data={"content": "Hello"},
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "awaiting_upload"
    assert body["task_id"] is None
    assert started == []
    state = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    ).json()
    assert any("Upload a CSV" in message["content"] for message in state["messages"])


def test_upload_message_persists_the_file_and_starts_a_task(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, started, storage = chat_client

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/messages",
        data={"content": "Analyze this sales file"},
        files=[("files", ("sales.csv", b"order_id,revenue\n1,10\n", "text/csv"))],
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "processing"
    assert body["task_id"] is not None
    assert [str(task_id) for task_id in started] == [body["task_id"]]
    uploads = UploadRepository.list_for_conversation(session, CONVERSATION_A, USER_A)
    assert len(uploads) == 1
    assert uploads[0].original_filename == "sales.csv"
    assert uploads[0].storage_path is not None
    assert uploads[0].storage_path in storage.objects
    task = session.get(AgentTask, UUID(body["task_id"]))
    assert task is not None
    assert task.task_type == "upload_process"
    assert task.state_json["upload_ids"] == [str(uploads[0].id)]


def test_unsupported_file_type_is_rejected(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, _session, started, _storage = chat_client

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/messages",
        data={"content": "Analyze this"},
        files=[("files", ("malware.exe", b"MZ", "application/octet-stream"))],
        headers=auth_header(),
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"
    assert started == []


def test_state_reports_a_pending_human_decision(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client
    task = AgentTaskRepository.create(
        session,
        CONVERSATION_A,
        PROJECT_A,
        USER_A,
        "upload_process",
        state_json={"human_prompt": "Revenue is ready. What next?"},
    )
    AgentTaskRepository.waiting_human(
        session,
        task,
        progress_percent=100,
        current_step="Waiting for your decision",
        state_json={"human_prompt": "Revenue is ready. What next?"},
    )
    AgentThoughtRepository.create(
        session,
        task.id,
        CONVERSATION_A,
        "summary",
        "Analysis complete.",
    )

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human_input"] is True
    assert body["human_prompt"] == "Revenue is ready. What next?"
    assert body["actions"] == ["dashboard", "report", "both", "follow_up"]
    assert body["active_task"]["status"] == "waiting_human"
    assert body["thoughts"][0]["content"] == "Analysis complete."


def test_state_and_replay_bound_thoughts_for_long_conversations(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    """A long activity history returns only the newest page, still oldest-first."""

    client, session, _started, _storage = chat_client
    task = AgentTaskRepository.create(
        session,
        CONVERSATION_A,
        PROJECT_A,
        USER_A,
        "upload_process",
        state_json={},
    )
    base = datetime.now(UTC) - timedelta(hours=1)
    session.add_all(
        [
            AgentThought(
                id=uuid4(),
                task_id=task.id,
                conversation_id=CONVERSATION_A,
                thought_type="thought",
                content=f"thought {index}",
                metadata_json={},
                created_at=base + timedelta(seconds=index),
            )
            for index in range(250)
        ]
    )
    session.commit()

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    )
    assert response.status_code == 200
    contents = [thought["content"] for thought in response.json()["thoughts"]]
    assert len(contents) == 200
    assert contents[0] == "thought 50"
    assert contents[-1] == "thought 249"

    stream = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/stream",
        headers=auth_header(),
    )
    assert stream.status_code == 200
    assert "thought 249" in stream.text
    assert "thought 0\n" not in stream.text


def test_action_requires_a_pending_decision(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, _session, _started, _storage = chat_client

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/actions",
        json={"action": "dashboard"},
        headers=auth_header(),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NO_PENDING_DECISION"


def test_action_resumes_the_waiting_task(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, started, _storage = chat_client
    task = AgentTaskRepository.create(
        session,
        CONVERSATION_A,
        PROJECT_A,
        USER_A,
        "upload_process",
        state_json={"human_prompt": "What next?"},
    )
    AgentTaskRepository.waiting_human(
        session,
        task,
        progress_percent=100,
        current_step="Waiting for your decision",
        state_json={"human_prompt": "What next?"},
    )

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/actions",
        json={"action": "both"},
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "pending"
    assert str(task.id) in [str(task_id) for task_id in started]
    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert refreshed is not None
    assert refreshed.state_json["action"] == "both"
    conversation = session.get(Conversation, CONVERSATION_A)
    assert conversation is not None
    assert conversation.metadata_json["pending_action"] == "both"


def test_state_is_owner_scoped(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, _session, _started, _storage = chat_client

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(USER_B),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


def test_stream_replays_persisted_thoughts_then_returns_at_hitl(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client
    task = AgentTaskRepository.create(
        session,
        CONVERSATION_A,
        PROJECT_A,
        USER_A,
        "upload_process",
        state_json={"human_prompt": "What next?"},
    )
    AgentThoughtRepository.create(
        session,
        task.id,
        CONVERSATION_A,
        "thought",
        "Inspecting the uploaded file.",
    )
    AgentTaskRepository.waiting_human(
        session,
        task,
        progress_percent=100,
        current_step="Waiting for your decision",
        state_json={"human_prompt": "What next?"},
    )

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/stream",
        headers=auth_header(),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: thought" in response.text
    assert "Inspecting the uploaded file." in response.text
    assert "event: task" in response.text
    assert "waiting_human" in response.text
    assert "event: eta" in response.text
    assert "event: human_input" in response.text
    assert "What next?" in response.text


def test_stream_replays_typed_query_page_and_eta_events(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client
    task = make_task(session, status="paused")
    AgentThoughtRepository.create(
        session,
        task.id,
        CONVERSATION_A,
        "thought",
        "Searching: “LangGraph checkpointing”",
        {"phase": "search_query", "node": "research", "query": "LangGraph checkpointing"},
    )
    AgentThoughtRepository.create(
        session,
        task.id,
        CONVERSATION_A,
        "thought",
        "Found: LangGraph docs — langchain.ai",
        {
            "phase": "source_found",
            "node": "research",
            "title": "LangGraph docs",
            "url": "https://langchain.ai/langgraph/",
        },
    )

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/stream",
        headers=auth_header(),
    )

    assert response.status_code == 200
    assert "event: search_query" in response.text
    assert '"query": "LangGraph checkpointing"' in response.text
    assert "event: source" in response.text
    assert '"url": "https://langchain.ai/langgraph/"' in response.text
    assert "event: eta" in response.text
    assert '"estimate_range_label": "Paused"' in response.text
    assert "event: paused" in response.text


def test_stream_replays_artifact_and_state_keeps_artifact_metadata(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client
    report_id = uuid4()
    artifact = {
        "type": "report",
        "id": str(report_id),
        "report_id": str(report_id),
        "version": "2.0",
        "title": "Sales analysis report",
        "preview_url": f"/reports/{report_id}",
        "url": f"/reports/{report_id}",
        "pdf_url": f"/api/v1/reports/{report_id}/pdf",
        "generated_at": "2026-01-02T03:04:00+00:00",
        "etag": '"stable-etag"',
    }
    task = make_task(session, status="completed")
    task.result_json = {"action": "report", "artifacts": {"report": artifact}}
    session.add(task)
    session.commit()
    AgentThoughtRepository.create(
        session,
        task.id,
        CONVERSATION_A,
        "thought",
        "Report ready: Sales analysis report.",
        {**artifact, "artifact": artifact, "phase": "artifact", "node": "report"},
    )
    MessageRepository.create(
        session,
        CONVERSATION_A,
        "assistant",
        "Your report is ready.",
        metadata_json={"report_id": artifact["id"], "artifact": artifact},
    )

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/stream",
        headers=auth_header(),
    )

    assert response.status_code == 200
    assert "event: artifact" in response.text
    assert '"pdf_url": "/api/v1/reports/' in response.text
    assert '"etag": "\\"stable-etag\\""' in response.text

    state_response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    )
    assert state_response.status_code == 200
    messages = state_response.json()["messages"]
    assert any(message["metadata_json"].get("artifact") == artifact for message in messages)


def test_conversation_is_required_for_streaming(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, _session, _started, _storage = chat_client
    missing = UUID("c0c0c0c0-0000-4000-8000-000000000099")

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{missing}/stream",
        headers=auth_header(),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


def test_action_endpoint_schedules_the_task_on_the_event_loop(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session, _started, _storage = chat_client
    task = AgentTaskRepository.create(
        session,
        CONVERSATION_A,
        PROJECT_A,
        USER_A,
        "upload_process",
        state_json={"human_prompt": "What next?"},
    )
    AgentTaskRepository.waiting_human(
        session,
        task,
        progress_percent=100,
        current_step="Waiting for your decision",
        state_json={"human_prompt": "What next?"},
    )
    resumed: list[UUID] = []

    def require_running_loop(task_id: UUID, *_args: Any) -> None:
        asyncio.get_running_loop()
        resumed.append(task_id)

    monkeypatch.setattr(chat_module, "start_task", require_running_loop)

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/actions",
        json={"action": "report"},
        headers=auth_header(),
    )

    assert response.status_code == 200
    assert resumed == [task.id]


def test_follow_up_retrieves_long_term_memory_into_task_state_and_message(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, started, _storage = chat_client
    dataset_id = uuid4()
    version_id = uuid4()
    session.add(
        Dataset(
            id=dataset_id,
            project_id=PROJECT_A,
            name="Sales data",
            source_filename="sales.csv",
            original_storage_path=f"projects/{PROJECT_A}/datasets/{dataset_id}/raw/sales.csv",
        )
    )
    session.add(
        DatasetVersion(
            id=version_id,
            dataset_id=dataset_id,
            version=1,
            kind="raw",
            storage_path=f"projects/{PROJECT_A}/datasets/{dataset_id}/raw/sales.csv",
        )
    )
    remember(
        session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Northern region revenue grew 18% in Q1.",
        importance_score=0.9,
    )
    conversation = session.get(Conversation, CONVERSATION_A)
    assert conversation is not None
    conversation.metadata_json = {
        **(conversation.metadata_json or {}),
        "last_dataset": {"dataset_id": str(dataset_id), "name": "Sales data"},
    }
    session.add(conversation)
    session.commit()

    response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/messages",
        data={"content": "What happened to northern revenue?"},
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "processing"
    assert started

    task = session.get(AgentTask, UUID(body["task_id"]))
    assert task is not None
    memories = (task.state_json or {}).get("relevant_memories") or []
    assert memories
    assert any("Northern" in item.get("content", "") for item in memories)

    session.expire_all()
    messages = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    ).json()["messages"]
    assistant = [m for m in messages if m["role"] == "assistant"][-1]
    assert "Relevant notes from prior work" in assistant["content"]


def test_delete_session_removes_owned_conversation(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client

    response = client.delete(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}",
        headers=auth_header(),
    )
    assert response.status_code == 204
    session.expire_all()
    assert session.get(Conversation, CONVERSATION_A) is None

    missing = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"

    other_owner = client.delete(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}",
        headers=auth_header(USER_B),
    )
    assert other_owner.status_code == 404


def test_pause_preserves_checkpoint_and_replays_typed_events(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client
    task = make_task(session)

    try:
        response = client.post(
            f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/pause",
            json={"task_id": str(task.id)},
            headers=auth_header(),
        )
    finally:
        clear_chat_control(task.id)

    assert response.status_code == 200
    assert response.json() == {
        "task_id": str(task.id),
        "status": "paused",
        "message": "Paused by you.",
    }
    assert is_pause_requested(task.id) is False

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert refreshed is not None
    assert refreshed.status == "paused"
    assert refreshed.lease_expires_at is None
    assert refreshed.current_step == "Paused by you"
    assert refreshed.completed_steps == ["ingest"]
    assert refreshed.state_json == {"keep": "checkpoint"}

    stream = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/stream",
        headers=auth_header(),
    )
    assert stream.status_code == 200
    assert "event: task\n" in stream.text
    assert "event: paused\n" in stream.text
    assert '"status": "paused"' in stream.text
    assert "event: done\n" in stream.text


def test_stop_ends_run_without_deleting_chat_history(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client
    task = make_task(session)

    try:
        response = client.post(
            f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/stop",
            headers=auth_header(),
        )
    finally:
        clear_chat_control(task.id)

    assert response.status_code == 200
    assert response.json()["status"] == "stopped"
    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert refreshed is not None
    assert refreshed.status == "stopped"
    assert refreshed.lease_expires_at is None
    assert refreshed.current_step == "Stopped by you"
    assert refreshed.completed_steps == ["ingest"]
    assert refreshed.state_json == {"keep": "checkpoint"}

    state = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/state",
        headers=auth_header(),
    ).json()
    assert state["conversation"]["id"] == str(CONVERSATION_A)
    assert state["uploads"] == []

    stream = client.get(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/stream",
        headers=auth_header(),
    )
    assert "event: stopped\n" in stream.text
    assert "event: done\n" in stream.text


def test_pause_rejects_wrong_conversation_and_stale_task(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client
    task = make_task(session)
    other_id = uuid4()
    session.add(
        Conversation(
            id=other_id,
            project_id=PROJECT_A,
            owner_id=USER_A,
            title="Another conversation",
        )
    )
    session.commit()

    wrong_conversation = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{other_id}/pause",
        headers=auth_header(),
    )
    assert wrong_conversation.status_code == 200
    assert wrong_conversation.json()["status"] == "idle"
    assert not is_pause_requested(task.id)

    missing_conversation = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{uuid4()}/pause",
        headers=auth_header(),
    )
    assert missing_conversation.status_code == 404
    assert missing_conversation.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"

    wrong_owner = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/pause",
        headers=auth_header(USER_B),
    )
    assert wrong_owner.status_code == 404

    stale = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/pause",
        json={"task_id": str(uuid4())},
        headers=auth_header(),
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_TASK"

    session.expire_all()
    assert session.get(AgentTask, task.id) is not None
    assert session.get(AgentTask, task.id).status == "running"  # type: ignore[union-attr]


def test_control_is_safe_for_terminal_and_waiting_tasks(
    chat_client: tuple[TestClient, Session, list[UUID], FakeStorage],
) -> None:
    client, session, _started, _storage = chat_client
    terminal = make_task(session)
    AgentTaskRepository.complete(session, terminal, {})
    waiting = make_task(session, status="waiting_human")

    terminal_response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/stop",
        headers=auth_header(),
    )
    assert terminal_response.status_code == 200
    assert terminal_response.json() == {
        "task_id": None,
        "status": "idle",
        "message": "No active task.",
    }
    assert is_stop_requested(terminal.id) is False

    waiting_response = client.post(
        f"/api/v1/projects/{PROJECT_A}/chat/sessions/{CONVERSATION_A}/pause",
        headers=auth_header(),
    )
    assert waiting_response.status_code == 200
    assert waiting_response.json()["status"] == "idle"
    assert is_pause_requested(waiting.id) is False

    session.expire_all()
    assert session.get(AgentTask, terminal.id).status == "completed"  # type: ignore[union-attr]
    assert session.get(AgentTask, waiting.id).status == "waiting_human"  # type: ignore[union-attr]
