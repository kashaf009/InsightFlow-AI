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
from app.db.repositories.uploads import UploadRepository
from app.db.session import get_db_session
from app.main import create_app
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
    assert "event: human_input" in response.text
    assert "What next?" in response.text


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
