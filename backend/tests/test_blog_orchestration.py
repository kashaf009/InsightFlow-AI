"""Orchestration tests: lease, streaming progress, checkpoints, and failure paths."""

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.blog import orchestration
from app.blog.cancellation import (
    BlogCancelled,
    clear_cancel,
    is_cancel_requested,
    request_cancel,
    request_pause,
)
from app.blog.graph import build_blog_graph
from app.blog.nodes import Thought
from app.core.errors import BlogResearchError
from app.db.models import AgentTask, BlogDocument, Message
from app.db.repositories.agent_tasks import AgentTaskRepository
from app.db.repositories.agent_thoughts import AgentThoughtRepository
from app.db.repositories.blog import BlogDocumentRepository
from app.db.repositories.messages import MessageRepository
from app.services.events import event_bus
from langgraph.types import Overwrite
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from blog_fixtures import (
    OWNER,
    FakeImageProvider,
    FakeStorage,
    RecordingSink,
    in_memory_session,
    initial_state,
    make_brief,
    make_model,
    make_plan,
    make_runtime,
    seed_blog_document,
)


class FakeGraph:
    """A graph stand-in that yields node updates and optionally raises."""

    def __init__(self, updates: list[dict[str, Any]], *, error: Exception | None = None) -> None:
        self.updates = updates
        self.error = error

    def stream(self, state: dict[str, Any], *, stream_mode: str | None = None) -> Any:
        assert stream_mode == "updates"
        assert state["brief"] is not None
        yield from self.updates
        if self.error is not None:
            raise self.error


def _updates() -> list[dict[str, Any]]:
    final = {
        "title": "Data quality that holds up",
        "slug": "data-quality-that-holds-up",
        "mode": "direct",
        "word_count": 920,
        "warnings": [],
    }
    return [
        {"router": {"mode": "direct"}},
        {"orchestrator": {"plan": {"sections": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}}},
        {"dispatch": {"section_tasks": [1, 2, 3]}},
        {"write_section": {"worker_outputs": [{"section_id": "a"}]}},
        {"write_section": {"worker_outputs": [{"section_id": "b"}]}},
        {"write_section": {"worker_outputs": [{"section_id": "c"}]}},
        {"reduce": {"merged": {"title": "Data quality that holds up"}}},
        {"merge": {"quality": {"passed": True}}},
        {"seo": {"seo": {"slug": "data-quality-that-holds-up"}}},
        {"finalize": {"final": final}},
    ]


@pytest.fixture
def blog_task() -> Any:
    with in_memory_session() as (session, project_id):
        state = initial_state()
        conversation = seed_blog_document(session, project_id, state)
        document = BlogDocumentRepository.get_for_owner(session, UUID(state["document_id"]), OWNER)
        assert document is not None
        task = AgentTaskRepository.create(
            session,
            conversation.id,
            project_id,
            OWNER,
            "blog_generate",
            state_json={
                "brief": make_brief(),
                "message": "Write a practical article about data quality.",
                "document_id": state["document_id"],
                "version": 1,
                "client_request_id": "request-1",
            },
        )
        BlogDocumentRepository.attach_task(session, document, task.id)
        yield session, project_id, conversation, document, task


def _settings() -> Any:
    return SimpleNamespace(resolved_database_url=None, blog_media_bucket="blog-media")


def _run(
    task: AgentTask,
    session: Any,
    graph: FakeGraph,
) -> None:
    orchestration.run_blog_task(
        task.id,
        _settings(),
        engine=session.get_bind(),
        runtime_factory=lambda *_args: object(),
        graph_factory=lambda _runtime: graph,
    )


def _refresh(session: Any, task: AgentTask) -> AgentTask:
    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert refreshed is not None
    return refreshed


def _events(queue: Any) -> list[dict[str, Any]]:
    """Read the queued events without waiting for a live event loop."""

    return list(queue._queue)  # noqa: SLF001 - test-only inspection


def test_run_blog_task_completes_and_checkpoints(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task
    queue = event_bus.subscribe(task.conversation_id)
    try:
        _run(task, session, FakeGraph(_updates()))
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    refreshed = _refresh(session, task)
    assert refreshed.status == "completed"
    assert refreshed.progress_percent == 100
    assert refreshed.lease_expires_at is None
    assert refreshed.result_json["title"] == "Data quality that holds up"
    assert "router" in refreshed.completed_steps
    assert "finalize" in refreshed.completed_steps
    assert refreshed.state_json["graph_state"]["final"]["word_count"] == 920
    assert any(event.get("type") == "done" for event in _events(queue))


def test_live_preview_persists_partial_article_while_generating(blog_task: Any) -> None:
    session, _project_id, _conversation, document, task = blog_task
    updates = [
        {"router": {"mode": "direct"}},
        {"orchestrator": {"plan": make_plan()}},
        {
            "write_section": {
                "worker_outputs": [
                    {
                        "section_id": "why-it-matters",
                        "heading": "Why It Matters",
                        "markdown": "## Why It Matters\n\nClean records keep forecasts honest.",
                    }
                ]
            }
        },
    ]
    queue = event_bus.subscribe(task.conversation_id)
    try:
        _run(task, session, FakeGraph(updates))
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    session.expire_all()
    refreshed = session.get(BlogDocument, document.id)
    assert refreshed is not None
    markdown = refreshed.content_markdown or ""
    assert refreshed.status == "generating"
    assert refreshed.title == "Data Quality for Revenue Teams"
    assert "## Table of Contents" in markdown
    assert "## 1. Why It Matters" in markdown
    assert "Clean records keep forecasts honest." in markdown
    assert [row["id"] for row in refreshed.outline_json] == [
        "introduction",
        "why-it-matters",
        "conclusion",
    ]

    preview_events = [event for event in _events(queue) if event.get("type") == "preview"]
    assert preview_events
    assert all(event["document_id"] == str(document.id) for event in preview_events)
    assert all(event["is_partial"] is True for event in preview_events)
    assert preview_events[-1]["stage"] == "Writing sections"
    assert preview_events[-1]["etag"].startswith('"')


def test_progress_is_monotonic_and_workers_span_the_middle(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task
    queue = event_bus.subscribe(task.conversation_id)
    try:
        _run(task, session, FakeGraph(_updates()))
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    task_events = [event["task"] for event in _events(queue) if event.get("type") == "task"]
    progress = [task["progress_percent"] for task in task_events]
    assert all("estimate_range_label" in task for task in task_events)
    assert progress[0] == 0
    assert 5 in progress
    assert progress == sorted(progress)
    assert any(30 <= value <= 65 for value in progress)
    assert 72 in progress and 78 in progress and 100 in progress


def test_starting_checkpoint_publishes_before_runtime_setup(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task
    queue = event_bus.subscribe(task.conversation_id)
    runtime_started = threading.Event()
    release_runtime = threading.Event()
    errors: list[Exception] = []

    def slow_runtime(*_args: Any) -> object:
        runtime_started.set()
        if not release_runtime.wait(timeout=2):
            raise TimeoutError("runtime was not released")
        return object()

    def work() -> None:
        try:
            orchestration.run_blog_task(
                task.id,
                _settings(),
                engine=session.get_bind(),
                runtime_factory=slow_runtime,
                graph_factory=lambda _runtime: FakeGraph(_updates()),
            )
        except Exception as exc:  # surfaced to the test after join
            errors.append(exc)

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    try:
        assert runtime_started.wait(timeout=2)
        events = _events(queue)
        assert any(
            event.get("type") == "task" and event["task"]["current_step"] == "Starting generation"
            for event in events
        )
    finally:
        release_runtime.set()
        worker.join(timeout=3)
        event_bus.unsubscribe(task.conversation_id, queue)

    assert not errors


def test_claimed_lease_blocks_a_second_worker(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task
    from datetime import UTC, datetime, timedelta

    task.lease_expires_at = datetime.now(UTC) + timedelta(minutes=5)
    session.commit()
    queue = event_bus.subscribe(task.conversation_id)
    try:
        _run(task, session, FakeGraph(_updates()))
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    refreshed = _refresh(session, task)
    assert refreshed.status == "pending"
    assert refreshed.completed_steps == []
    assert _events(queue) == []


def test_terminal_task_is_a_noop(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task
    AgentTaskRepository.complete(session, task, {"kept": True})

    _run(task, session, FakeGraph(_updates()))

    refreshed = _refresh(session, task)
    assert refreshed.result_json == {"kept": True}
    assert refreshed.completed_steps == []


def test_failure_releases_lease_and_appends_safe_message(blog_task: Any) -> None:
    session, _project_id, _conversation, document, task = blog_task
    queue = event_bus.subscribe(task.conversation_id)
    try:
        _run(task, session, FakeGraph(_updates(), error=RuntimeError("secret details")))
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    refreshed = _refresh(session, task)
    assert refreshed.status == "failed"
    assert refreshed.lease_expires_at is None
    assert refreshed.error_json["code"] == "BLOG_GENERATION_FAILED"
    assert "secret details" not in refreshed.error_json["detail"]
    assert "secret details" not in refreshed.error_json["message"]
    assert BlogDocumentRepository.get_for_owner(session, document.id, OWNER).status == "failed"  # type: ignore[union-attr]
    messages = MessageRepository.list_for_conversation(session, task.conversation_id)
    assert any(message.role == "assistant" for message in messages)
    assert any(event.get("type") == "error" for event in _events(queue))
    assert any(event.get("type") == "done" for event in _events(queue))


def test_app_error_keeps_its_stable_code(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task

    _run(task, session, FakeGraph(_updates(), error=BlogResearchError()))

    refreshed = _refresh(session, task)
    assert refreshed.status == "failed"
    assert refreshed.error_json["code"] == "BLOG_RESEARCH_FAILED"
    assert refreshed.error_json["message"] == "Research sources could not be retrieved."


def test_cancel_marks_task_stopped_and_publishes_done(blog_task: Any) -> None:
    session, _project_id, _conversation, document, task = blog_task
    queue = event_bus.subscribe(task.conversation_id)

    class CancellingGraph:
        def stream(self, state: dict[str, Any], *, stream_mode: str | None = None) -> Any:
            assert stream_mode == "updates"
            assert request_cancel(task.id)
            raise BlogCancelled()

    try:
        _run(task, session, CancellingGraph())  # type: ignore[arg-type]
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    refreshed = _refresh(session, task)
    assert refreshed.status == "cancelled"
    assert refreshed.lease_expires_at is None
    assert not is_cancel_requested(task.id)
    assert BlogDocumentRepository.get_for_owner(session, document.id, OWNER).status == "failed"  # type: ignore[union-attr]
    messages = MessageRepository.list_for_conversation(session, task.conversation_id)
    assert any(message.content == "Stopped by you." for message in messages)
    event_types = [event.get("type") for event in _events(queue)]
    assert "cancelled" in event_types
    assert "done" in event_types


@pytest.mark.parametrize(
    ("stage", "updates", "expected_steps", "state_key"),
    [
        ("router", [{"router": {"mode": "direct"}}], ["router"], "mode"),
        (
            "research",
            [
                {"router": {"mode": "research"}},
                {"research": {"sources": [{"url": "https://example.com"}]}},
            ],
            ["router", "research"],
            "mode",
        ),
        (
            "writing",
            _updates()[:4],
            ["router", "orchestrator", "dispatch", "write_section"],
            "plan",
        ),
        (
            "image_generate",
            _updates()[:9] + [{"image_generate": {"images": [], "warnings": []}}],
            [
                "router",
                "orchestrator",
                "dispatch",
                "write_section",
                "write_section",
                "write_section",
                "reduce",
                "merge",
                "seo",
                "image_generate",
            ],
            "seo",
        ),
    ],
)
def test_pause_keeps_checkpoint_at_every_stage(
    blog_task: Any,
    stage: str,
    updates: list[dict[str, Any]],
    expected_steps: list[str],
    state_key: str,
) -> None:
    session, _project_id, _conversation, document, task = blog_task
    session.expire_all()
    document_before = session.get(BlogDocument, document.id)
    assert document_before is not None
    document_status = document_before.status
    document_markdown = document_before.content_markdown
    message_count = len(
        session.scalars(
            select(Message).where(Message.conversation_id == task.conversation_id)
        ).all()
    )
    queue = event_bus.subscribe(task.conversation_id)

    class PausingGraph:
        def stream(self, state: dict[str, Any], *, stream_mode: str | None = None) -> Any:
            assert stream_mode == "updates"
            yield from updates
            request_pause(task.id)
            raise BlogCancelled(f"Paused from {stage}.")

    try:
        _run(task, session, PausingGraph())  # type: ignore[arg-type]
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    refreshed = _refresh(session, task)
    assert refreshed.status == "paused"
    assert refreshed.lease_expires_at is None
    assert refreshed.completed_steps == expected_steps
    assert refreshed.step_index == len(expected_steps)
    assert refreshed.state_json["graph_state"][state_key]
    assert not is_cancel_requested(task.id)

    session.expire_all()
    document_after = session.get(BlogDocument, document.id)
    assert document_after is not None
    assert document_after.status == document_status
    if document_after.content_markdown != document_markdown:
        # The live preview may persist the in-progress article, but a pause
        # must never publish it as a finished document.
        assert document_after.status != "ready"
    assert (
        len(
            session.scalars(
                select(Message).where(Message.conversation_id == task.conversation_id)
            ).all()
        )
        == message_count
    )

    event_types = [event.get("type") for event in _events(queue)]
    assert "task" in event_types
    assert "paused" in event_types
    assert "done" not in event_types
    assert "cancelled" not in event_types


def test_pause_before_worker_starts_preserves_existing_checkpoint(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task
    checkpoint = {"graph_state": {"mode": "direct", "plan": {"sections": []}}}
    AgentTaskRepository.checkpoint(
        session,
        task,
        step_index=1,
        completed_steps=["router"],
        progress_percent=5,
        current_step="Choosing a research strategy",
        state_json=checkpoint,
    )
    task.lease_expires_at = None
    session.commit()
    request_pause(task.id)
    queue = event_bus.subscribe(task.conversation_id)
    try:
        _run(task, session, FakeGraph(_updates()))
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    refreshed = _refresh(session, task)
    assert refreshed.status == "paused"
    assert refreshed.lease_expires_at is None
    assert refreshed.completed_steps == ["router"]
    assert refreshed.state_json["graph_state"] == checkpoint["graph_state"]
    assert not is_cancel_requested(task.id)
    assert "done" not in [event.get("type") for event in _events(queue)]


def test_trace_sink_persists_and_publishes(blog_task: Any) -> None:
    session, _project_id, conversation, _document, task = blog_task
    sink = orchestration._PersistingTraceSink(session, task, conversation.id)
    queue = event_bus.subscribe(conversation.id)
    try:
        sink.emit(Thought(node="router", status="completed", message="Route chosen"))
    finally:
        event_bus.unsubscribe(conversation.id, queue)

    thoughts = AgentThoughtRepository.list_for_task(session, task.id)
    assert len(thoughts) == 1
    assert thoughts[0].thought_type == "thought"
    assert thoughts[0].metadata_json["node"] == "router"
    assert any(event.get("type") == "thought" for event in _events(queue))


def test_client_request_id_dedupe(blog_task: Any) -> None:
    session, project_id, conversation, _document, task = blog_task

    assert (
        orchestration.find_client_request_task(session, conversation.id, "request-1").id == task.id
    )
    assert orchestration.find_client_request_task(session, conversation.id, "other") is None
    AgentTaskRepository.create(
        session,
        conversation.id,
        project_id,
        OWNER,
        "blog_revise",
        state_json={"client_request_id": "request-1"},
    )
    found = orchestration.find_client_request_task(session, conversation.id, "request-1")
    assert found is not None
    assert found.state_json["client_request_id"] == "request-1"


def test_recover_stale_blog_tasks(monkeypatch: pytest.MonkeyPatch, blog_task: Any) -> None:
    session, project_id, conversation, _document, task = blog_task
    analysis_task = AgentTaskRepository.create(
        session,
        conversation.id,
        project_id,
        OWNER,
        "upload_process",
        state_json={"upload_ids": []},
    )
    paused_task = AgentTaskRepository.create(
        session,
        conversation.id,
        project_id,
        OWNER,
        "blog_generate",
        state_json={"graph_state": {"step": "writing"}},
    )
    AgentTaskRepository.pause(session, paused_task)
    started: list[UUID] = []
    monkeypatch.setattr(orchestration, "get_engine", lambda _url: session.get_bind())
    monkeypatch.setattr(
        orchestration, "start_blog_task", lambda task_id, _s: started.append(task_id)
    )

    count = orchestration.recover_stale_blog_tasks(
        SimpleNamespace(resolved_database_url="sqlite+pysqlite://")
    )

    assert count == 1
    assert started == [task.id]
    assert analysis_task.id not in started
    assert paused_task.id not in started


def test_run_blog_task_drives_the_real_graph(blog_task: Any) -> None:
    session, _project_id, _conversation, document, task = blog_task
    sink = RecordingSink()
    runtime = make_runtime(
        make_model(make_plan(), mode="direct"),
        sink,
        session=session,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
    )
    queue = event_bus.subscribe(task.conversation_id)
    try:
        orchestration.run_blog_task(
            task.id,
            _settings(),
            engine=session.get_bind(),
            runtime_factory=lambda _settings_value, _session, _task, _conversation: runtime,
            graph_factory=build_blog_graph,
        )
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    refreshed = _refresh(session, task)
    assert refreshed.status == "completed"
    assert refreshed.progress_percent == 100
    assert {"router", "finalize"} <= set(refreshed.completed_steps)
    assert any(event.get("type") == "done" for event in _events(queue))
    assert "finalize" in sink.nodes
    stored = BlogDocumentRepository.get_for_owner(session, document.id, OWNER)
    assert stored is not None and stored.status == "ready"
    assert stored.pdf_storage_path
    assert any(key.endswith(".pdf") for key in runtime.storage.objects)


def test_initial_state_carries_identity_and_input(blog_task: Any) -> None:
    _session, _project_id, _conversation, _document, task = blog_task
    state_json = dict(task.state_json or {})

    state = orchestration._initial_state(task, state_json)

    assert state["task_id"] == str(task.id)
    assert state["owner_id"] == str(OWNER)
    assert state["document_id"] == state_json["document_id"]
    assert state["brief"] == state_json["brief"]
    assert state["force_refresh"] is False


def test_initial_state_replays_checkpoint_without_allowing_spoofed_identity(
    blog_task: Any,
) -> None:
    _session, _project_id, _conversation, _document, task = blog_task
    state_json = dict(task.state_json or {})
    state_json["graph_state"] = {
        "mode": "research",
        "plan": {"sections": [{"id": "kept"}]},
        "task_id": str(uuid4()),
        "owner_id": str(uuid4()),
    }

    state = orchestration._initial_state(task, state_json)

    assert state["mode"] == "research"
    assert state["plan"] == {"sections": [{"id": "kept"}]}
    assert state["task_id"] == str(task.id)
    assert state["owner_id"] == str(OWNER)


def test_initial_state_replays_generated_content_from_checkpoint(blog_task: Any) -> None:
    _session, _project_id, _conversation, _document, task = blog_task
    state_json = dict(task.state_json or {})
    state_json["graph_state"] = {
        "router": {"mode": "research"},
        "research": {"sources": [{"id": "s1", "url": "https://example.com"}]},
        "source_urls": ["https://example.com"],
        "plan": {"sections": [{"id": "kept"}]},
        "section_tasks": [{"section": {"id": "kept"}}],
        "worker_outputs": [{"section_id": "kept", "markdown": "## Kept\n\nReal body."}],
        "worker_errors": [{"section_id": "kept", "code": "worker_failed"}],
        "merged": {"title": "Kept", "markdown": "# Kept\n\n## Kept\n\nReal body."},
        "quality": {"score": 0.9, "issues": []},
        "repair_sections": ["kept"],
        "seo": {"slug": "kept"},
        "image_plan": {"required": False, "images": []},
        "images": [{"spec_id": "img_01", "status": "ready"}],
        "final": {"title": "Kept"},
        "progress": {"percent": 50},
        "owner_id": str(uuid4()),
    }

    state = orchestration._initial_state(task, state_json)

    assert state["router"] == state_json["graph_state"]["router"]
    assert state["research"] == state_json["graph_state"]["research"]
    assert state["source_urls"] == state_json["graph_state"]["source_urls"]
    assert state["section_tasks"] == state_json["graph_state"]["section_tasks"]
    assert state["worker_outputs"] == state_json["graph_state"]["worker_outputs"]
    assert state["worker_errors"] == state_json["graph_state"]["worker_errors"]
    assert state["repair_sections"] == state_json["graph_state"]["repair_sections"]
    assert state["images"] == state_json["graph_state"]["images"]
    assert state["owner_id"] == str(OWNER)


def test_state_patch_preserves_reducer_lists_and_respects_overwrite() -> None:
    state: dict[str, Any] = {
        "worker_outputs": [{"section_id": "a"}],
        "warnings": ["first"],
        "plan": {"title": "Original"},
    }

    orchestration._apply_state_patch(
        state,
        {
            "worker_outputs": [{"section_id": "b"}],
            "warnings": ["second"],
            "plan": {"title": "Updated"},
        },
    )

    assert state["worker_outputs"] == [{"section_id": "a"}, {"section_id": "b"}]
    assert state["warnings"] == ["first", "second"]
    assert state["plan"] == {"title": "Updated"}

    orchestration._apply_state_patch(
        state, {"worker_outputs": Overwrite(value=[{"section_id": "c"}])}
    )
    assert state["worker_outputs"] == [{"section_id": "c"}]


def test_pause_after_writing_preserves_worker_drafts_for_resume(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task
    updates = _updates()[:5]
    queue = event_bus.subscribe(task.conversation_id)

    class PausingGraph:
        def stream(self, state: dict[str, Any], *, stream_mode: str | None = None) -> Any:
            assert stream_mode == "updates"
            yield from updates
            request_pause(task.id)
            raise BlogCancelled("Paused after writing.")

    try:
        _run(task, session, PausingGraph())  # type: ignore[arg-type]
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    refreshed = _refresh(session, task)
    checkpoint = refreshed.state_json["graph_state"]
    assert refreshed.status == "paused"
    assert checkpoint["section_tasks"] == [1, 2, 3]
    assert checkpoint["worker_outputs"] == [{"section_id": "a"}, {"section_id": "b"}]

    restored = orchestration._initial_state(refreshed, dict(refreshed.state_json or {}))
    assert restored["worker_outputs"] == checkpoint["worker_outputs"]
    assert restored["section_tasks"] == checkpoint["section_tasks"]


def test_resume_replays_checkpoint_after_clearing_a_stale_event(blog_task: Any) -> None:
    session, _project_id, _conversation, _document, task = blog_task
    checkpoint = {"mode": "direct", "plan": {"sections": [{"id": "kept"}]}}
    persisted = dict(task.state_json or {})
    persisted["graph_state"] = checkpoint
    AgentTaskRepository.checkpoint(
        session,
        task,
        step_index=1,
        completed_steps=["router", "orchestrator"],
        progress_percent=25,
        current_step="Planning the article outline",
        state_json=persisted,
    )
    task.lease_expires_at = None
    session.commit()
    request_pause(task.id)
    assert is_cancel_requested(task.id)
    clear_cancel(task.id)
    AgentTaskRepository.resume(session, task)

    captured: dict[str, Any] = {}

    class ReplayGraph(FakeGraph):
        def stream(self, state: dict[str, Any], *, stream_mode: str | None = None) -> Any:
            captured.update(state)
            yield from super().stream(state, stream_mode=stream_mode)

    queue = event_bus.subscribe(task.conversation_id)
    try:
        _run(task, session, ReplayGraph(_updates()))
    finally:
        event_bus.unsubscribe(task.conversation_id, queue)

    assert captured["mode"] == "direct"
    assert captured["plan"] == checkpoint["plan"]
    refreshed = _refresh(session, task)
    assert refreshed.status == "completed"
    assert refreshed.result_json["title"] == "Data quality that holds up"
    assert any(event.get("type") == "done" for event in _events(queue))


def test_start_blog_task_queues_on_bound_loop_from_worker_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loop = asyncio.new_event_loop()
    loop_thread = threading.Thread(target=loop.run_forever, daemon=True)
    loop_thread.start()
    worker_started = threading.Event()
    calls: list[UUID] = []

    monkeypatch.setattr(
        orchestration,
        "run_blog_task",
        lambda task_id, _s, **_k: (
            calls.append(UUID(str(task_id))),
            worker_started.set(),
        ),
    )
    orchestration.bind_blog_scheduler(loop)
    try:
        caller = threading.Thread(
            target=lambda: orchestration.start_blog_task(uuid4(), SimpleNamespace()),
            daemon=True,
        )
        caller.start()
        caller.join(timeout=2)

        assert worker_started.wait(timeout=2)
        assert len(calls) == 1
    finally:
        orchestration.bind_blog_scheduler(None)
        loop.call_soon_threadsafe(loop.stop)
        loop_thread.join(timeout=2)
        loop.close()


def test_agent_thought_constraint_matches_supabase(blog_task: Any) -> None:
    session, _project_id, conversation, _document, task = blog_task

    with pytest.raises(IntegrityError):
        AgentThoughtRepository.create(
            session,
            task.id,
            conversation.id,
            "blog.router",
            "Invalid thought type",
            {"node": "router"},
        )
    session.rollback()


def test_thought_persistence_failure_does_not_poison_worker(
    monkeypatch: pytest.MonkeyPatch, blog_task: Any
) -> None:
    session, _project_id, conversation, _document, task = blog_task
    sink = orchestration._PersistingTraceSink(
        session, task, conversation.id, bind=session.get_bind()
    )
    real_create = AgentThoughtRepository.create
    seen_sessions: list[Any] = []

    def fail_isolated_persistence(thought_session: Any, *args: Any, **kwargs: Any) -> Any:
        seen_sessions.append(thought_session)
        if thought_session is not session:
            raise RuntimeError("database unavailable")
        return real_create(thought_session, *args, **kwargs)

    monkeypatch.setattr(orchestration.AgentThoughtRepository, "create", fail_isolated_persistence)
    queue = event_bus.subscribe(conversation.id)
    try:
        sink.emit(Thought(node="router", status="running", message="Planning the route"))
        events = _events(queue)
    finally:
        event_bus.unsubscribe(conversation.id, queue)

    assert seen_sessions and seen_sessions[0] is not session
    assert any(
        event.get("type") == "thought" and event.get("content") == "Planning the route"
        for event in events
    )
    AgentTaskRepository.checkpoint(
        session,
        task,
        step_index=1,
        completed_steps=["router"],
        progress_percent=5,
        current_step="Choosing a research strategy",
        state_json={},
    )
    assert _refresh(session, task).progress_percent == 5


def test_scheduled_task_exception_is_retrieved(monkeypatch: pytest.MonkeyPatch) -> None:
    loop = asyncio.new_event_loop()
    loop_thread = threading.Thread(target=loop.run_forever, daemon=True)
    logged = threading.Event()
    calls: list[tuple[str, tuple[Any, ...]]] = []
    loop_thread.start()

    def fake_error(message: str, *args: Any) -> None:
        calls.append((message, args))
        logged.set()

    monkeypatch.setattr(orchestration.logger, "error", fake_error)

    async def failing_worker() -> None:
        raise RuntimeError("secret provider details")

    try:
        loop.call_soon_threadsafe(
            lambda: orchestration._track_task(loop.create_task(failing_worker()))
        )
        assert logged.wait(timeout=2)
    finally:
        loop.call_soon_threadsafe(loop.stop)
        loop_thread.join(timeout=2)
        loop.close()

    assert any(
        message == "blog scheduled task failed type=%s" and args == ("RuntimeError",)
        for message, args in calls
    )
    assert all("secret provider details" not in message for message, _ in calls)
