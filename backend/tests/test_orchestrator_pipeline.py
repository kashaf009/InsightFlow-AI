"""Checkpoint, resume, and HITL tests for the unified orchestrator."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.config.settings import Settings
from app.core.errors import UploadValidationError
from app.db.base import Base
from app.db.models import AgentTask, AgentThought, Conversation, Message, Project
from app.db.repositories.agent_tasks import AgentTaskRepository
from app.schemas.profiles import DatasetProfile, ProfileColumn
from app.schemas.report_content import ReportContent, ReportSection
from app.services import chat_control, orchestrator
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

USER_A = UUID("11111111-1111-4111-8111-111111111111")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
CONVERSATION_A = UUID("c0c0c0c0-0000-4000-8000-000000000001")


@pytest.fixture
def orchestrator_session() -> Iterator[tuple[Session, Any]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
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
    yield session, engine
    session.close()
    engine.dispose()


def make_task(
    session: Session,
    *,
    state_json: dict[str, Any] | None = None,
) -> AgentTask:
    return AgentTaskRepository.create(
        session,
        conversation_id=CONVERSATION_A,
        project_id=PROJECT_A,
        owner_id=USER_A,
        task_type="analysis",
        state_json=state_json or {},
    )


def settings_for_tests() -> Settings:
    return Settings(_env_file=None, database_url="sqlite+pysqlite://")


class RecordingEventBus:
    """Capture published events without touching the global in-process bus."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def publish(self, _conversation_id: Any, event: dict[str, Any]) -> None:
        self.events.append(dict(event))


def recording_stage(calls: list[str], state_updates: dict[str, Any] | None = None):
    def fake_execute(
        session: Session,
        task: AgentTask,
        conversation: Conversation,
        stage: str,
        state: dict[str, Any],
        settings: Settings,
        raw_storage: Any,
        cleaned_storage: Any,
    ) -> dict[str, Any]:
        calls.append(stage)
        state[stage] = "done"
        if state_updates:
            state.update(state_updates)
        return state

    return fake_execute


def test_pipeline_runs_every_stage_and_waits_for_human(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert refreshed is not None
    assert calls == list(orchestrator.PIPELINE_STAGES)
    assert refreshed.status == "waiting_human"
    assert refreshed.completed_steps == list(orchestrator.PIPELINE_STAGES)
    assert refreshed.step_index == len(orchestrator.PIPELINE_STAGES)
    assert refreshed.progress_percent == 100
    assert refreshed.current_step == "Waiting for your decision"
    assert refreshed.state_json["ingest"] == "done"
    assert refreshed.state_json["summarize"] == "done"


def test_pipeline_emits_typed_narration_and_eta(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)
    bus = RecordingEventBus()
    monkeypatch.setattr(orchestrator, "event_bus", bus)
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage([]))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    event_types = {event["type"] for event in bus.events}
    assert {"task", "eta", "step"}.issubset(event_types)
    assert any(
        event["type"] == "step" and event["metadata"].get("activity") == "researching"
        for event in bus.events
    )
    task_events = [event["task"] for event in bus.events if event["type"] == "task"]
    assert task_events[0]["estimate_range_label"]

    thoughts = list(
        session.scalars(
            select(AgentThought)
            .where(AgentThought.task_id == task.id)
            .order_by(AgentThought.created_at, AgentThought.id)
        )
    )
    assert thoughts
    assert all(thought.thought_type == "thought" for thought in thoughts)
    assert all(thought.metadata_json.get("phase") == "step" for thought in thoughts)
    assert any(thought.metadata_json.get("status") == "running" for thought in thoughts)


def test_report_stage_persists_and_broadcasts_chat_artifact(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, _engine = orchestrator_session
    task = make_task(session)
    conversation = session.get(Conversation, CONVERSATION_A)
    assert conversation is not None
    report_id = uuid4()
    dataset_id = uuid4()
    report_content = ReportContent(
        content_version="2.0",
        title="Sales analysis report",
        generated_at=datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
        project_id=PROJECT_A,
        dataset_id=dataset_id,
        dataset_name="Sales",
        executive_summary="Revenue grew.",
        sections=[ReportSection(key="summary", title="Summary", paragraphs=["Revenue grew."])],
    )
    bus = RecordingEventBus()
    monkeypatch.setattr(orchestrator, "event_bus", bus)
    monkeypatch.setattr(
        orchestrator,
        "_primary_version",
        lambda _session, _state, _owner_id: (
            SimpleNamespace(id=dataset_id, name="Sales", column_mapping={}),
            SimpleNamespace(id=uuid4()),
        ),
    )
    monkeypatch.setattr(orchestrator, "_profile_result_id", lambda *_args: None)
    monkeypatch.setattr(orchestrator, "build_report_content", lambda **_kwargs: report_content)
    monkeypatch.setattr(
        orchestrator.ReportRepository,
        "create",
        lambda *_args, **_kwargs: SimpleNamespace(id=report_id),
    )

    state: dict[str, Any] = {}
    orchestrator._stage_report(session, task, conversation, state)

    artifact = state["artifacts"]["report"]
    assert artifact["report_id"] == str(report_id)
    assert artifact["version"] == "2.0"
    assert artifact["preview_url"] == f"/reports/{report_id}"
    assert artifact["pdf_url"] == f"/api/v1/reports/{report_id}/pdf"
    assert artifact["etag"].startswith('"')

    messages = list(
        session.scalars(select(Message).where(Message.conversation_id == CONVERSATION_A))
    )
    assert any(message.metadata_json.get("artifact") == artifact for message in messages)

    thoughts = list(
        session.scalars(
            select(AgentThought).where(AgentThought.task_id == task.id)
        )
    )
    artifact_thoughts = [
        thought
        for thought in thoughts
        if thought.metadata_json.get("phase") == "artifact"
    ]
    assert len(artifact_thoughts) == 1
    assert artifact_thoughts[0].metadata_json["artifact"] == artifact

    artifact_events = [event for event in bus.events if event.get("type") == "artifact"]
    assert len(artifact_events) == 1
    assert artifact_events[0]["artifact"] == artifact


def test_resume_skips_completed_stages(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)
    task.completed_steps = ["ingest", "assess"]
    task.status = "pending"
    task.lease_expires_at = None
    session.add(task)
    session.commit()
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert calls == ["clean", "validate", "analyze", "summarize"]
    assert refreshed is not None
    assert refreshed.completed_steps == list(orchestrator.PIPELINE_STAGES)
    assert refreshed.status == "waiting_human"


def test_interrupted_running_task_resumes_from_checkpoint_after_lease_expiry(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate a crash mid-pipeline: expired running task resumes without rework."""

    from datetime import UTC, datetime, timedelta

    session, engine = orchestrator_session
    task = make_task(session)
    task.completed_steps = ["ingest", "assess"]
    task.status = "running"
    task.lease_expires_at = datetime.now(UTC) - timedelta(seconds=30)
    task.state_json = {"interrupted": True}
    session.add(task)
    session.commit()
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert calls == ["clean", "validate", "analyze", "summarize"]
    assert refreshed is not None
    assert refreshed.completed_steps == list(orchestrator.PIPELINE_STAGES)
    assert refreshed.status == "waiting_human"
    assert refreshed.state_json.get("interrupted") is True


def test_second_run_does_not_repeat_work(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)
    first_calls = list(calls)
    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    assert first_calls == list(orchestrator.PIPELINE_STAGES)
    assert calls == first_calls


def test_a_claimed_lease_blocks_a_second_worker(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)
    assert AgentTaskRepository.claim(session, task.id) is True
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    assert calls == []


def test_dashboard_action_runs_only_the_action_stage(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session, state_json={"action": "dashboard"})
    task.completed_steps = list(orchestrator.PIPELINE_STAGES)
    task.status = "pending"
    task.lease_expires_at = None
    session.add(task)
    session.commit()
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert calls == ["dashboard"]
    assert refreshed is not None
    assert refreshed.status == "completed"
    assert refreshed.progress_percent == 100
    assert refreshed.result_json["action"] == "dashboard"


def test_both_action_runs_dashboard_then_report(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session, state_json={"action": "both"})
    task.completed_steps = list(orchestrator.PIPELINE_STAGES)
    task.status = "pending"
    task.lease_expires_at = None
    session.add(task)
    session.commit()
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert calls == ["dashboard", "report"]
    assert refreshed is not None
    assert refreshed.status == "completed"
    assert refreshed.result_json["action"] == "both"


def test_follow_up_action_completes_without_extra_stages(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session, state_json={"action": "follow_up"})
    task.completed_steps = list(orchestrator.PIPELINE_STAGES)
    task.status = "pending"
    task.lease_expires_at = None
    session.add(task)
    session.commit()
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert calls == []
    assert refreshed is not None
    assert refreshed.status == "completed"
    messages = list(
        session.scalars(select(Message).where(Message.conversation_id == CONVERSATION_A))
    )
    assert any("follow-up" in message.content for message in messages)


def test_validation_failure_is_persisted_without_repeating_stages(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)

    def failing_execute(
        session: Session,
        task: AgentTask,
        conversation: Conversation,
        stage: str,
        state: dict[str, Any],
        settings: Settings,
        raw_storage: Any,
        cleaned_storage: Any,
    ) -> dict[str, Any]:
        if stage == "clean":
            raise UploadValidationError(
                "NO_FILE",
                "No file was provided.",
                "Attach a document and try again.",
            )
        return state

    monkeypatch.setattr(orchestrator, "_execute_stage", failing_execute)

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert refreshed is not None
    assert refreshed.status == "failed"
    assert refreshed.error_json["code"] == "NO_FILE"
    assert refreshed.completed_steps == ["ingest", "assess"]
    messages = list(
        session.scalars(select(Message).where(Message.conversation_id == CONVERSATION_A))
    )
    assert any("No file was provided." in message.content for message in messages)


def test_recover_stale_tasks_resumes_only_recoverable_tasks(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)
    task.status = "pending"
    task.lease_expires_at = None
    session.add(task)
    blog_task = AgentTaskRepository.create(
        session,
        conversation_id=CONVERSATION_A,
        project_id=PROJECT_A,
        owner_id=USER_A,
        task_type="blog_generate",
        state_json={"brief": {"topic": "Data quality"}},
    )
    completed = make_task(session)
    AgentTaskRepository.complete(session, completed, {"ok": True})
    resumed: list[UUID] = []
    monkeypatch.setattr(orchestrator, "get_engine", lambda _url: engine)
    monkeypatch.setattr(orchestrator, "start_task", lambda task_id, *_args: resumed.append(task_id))

    count = orchestrator.recover_stale_tasks(settings_for_tests(), None, None)

    assert count == 1
    assert resumed == [task.id]
    assert blog_task.id not in resumed


def test_run_task_ignores_a_blog_task(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Project(id=PROJECT_A, owner_id=USER_A, name="My workspace"))
        session.add(
            Conversation(
                id=CONVERSATION_A,
                project_id=PROJECT_A,
                owner_id=USER_A,
                title="Blog",
                surface="blog",
            )
        )
        session.commit()
        task = AgentTaskRepository.create(
            session,
            conversation_id=CONVERSATION_A,
            project_id=PROJECT_A,
            owner_id=USER_A,
            task_type="blog_generate",
            state_json={"brief": {"topic": "Data quality"}},
        )

        def forbidden_claim(*_args: Any, **_kwargs: Any) -> bool:
            pytest.fail("the analysis worker must not claim blog tasks")

        monkeypatch.setattr(AgentTaskRepository, "claim", forbidden_claim)

        orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

        messages = list(
            session.scalars(select(Message).where(Message.conversation_id == CONVERSATION_A))
        )
        assert messages == []
    engine.dispose()


def test_default_cleaning_plan_is_valid_and_targets_missing_columns() -> None:
    profile = DatasetProfile(
        row_count=5,
        column_count=2,
        missing_value_count=2,
        missing_value_percent=20.0,
        duplicate_row_count=0,
        columns=[
            ProfileColumn(
                name="order_id",
                position=1,
                inferred_type="integer",
                non_null_count=5,
                missing_count=0,
                missing_percent=0.0,
                distinct_count=5,
            ),
            ProfileColumn(
                name="revenue",
                position=2,
                inferred_type="number",
                non_null_count=3,
                missing_count=2,
                missing_percent=40.0,
                distinct_count=3,
            ),
        ],
    )

    plan = orchestrator._default_cleaning_plan(profile)
    dumped = plan.model_dump(mode="json")

    assert [operation["operation"] for operation in dumped["operations"]] == [
        "normalize_column_names",
        "missing_values",
        "flag_duplicates",
    ]
    assert dumped["operations"][1]["columns"] == ["revenue"]


def test_pre_requested_pause_stops_before_any_stage_and_preserves_state(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session, state_json={"keep": "checkpoint"})
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))
    chat_control.request_pause(task.id)

    try:
        orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)
    finally:
        chat_control.clear(task.id)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert calls == []
    assert refreshed is not None
    assert refreshed.status == "paused"
    assert refreshed.lease_expires_at is None
    assert refreshed.completed_steps == []
    assert refreshed.state_json == {"keep": "checkpoint"}
    assert refreshed.current_step == "Paused by you"
    assert not chat_control.is_pause_requested(task.id)
    assert list(session.scalars(select(Message))) == []


def test_stop_after_checkpoint_ends_at_next_safe_boundary(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)
    calls: list[str] = []

    def stopping_stage(*args: Any, **_kwargs: Any) -> dict[str, Any]:
        stage = args[3]
        calls.append(stage)
        state: dict[str, Any] = args[4]
        state[stage] = "done"
        if stage == "ingest":
            chat_control.request_stop(task.id)
        return state

    monkeypatch.setattr(orchestrator, "_execute_stage", stopping_stage)

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    session.expire_all()
    refreshed = session.get(AgentTask, task.id)
    assert calls == ["ingest"]
    assert refreshed is not None
    assert refreshed.status == "stopped"
    assert refreshed.lease_expires_at is None
    assert refreshed.completed_steps == ["ingest"]
    assert refreshed.step_index == 1
    assert refreshed.state_json["ingest"] == "done"
    assert refreshed.current_step == "Stopped by you"
    assert not chat_control.is_stop_requested(task.id)
    assert list(session.scalars(select(Message))) == []


def test_durable_stopped_task_is_not_reclaimable(
    orchestrator_session: tuple[Session, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, engine = orchestrator_session
    task = make_task(session)
    task.status = "stopped"
    task.lease_expires_at = None
    session.add(task)
    session.commit()
    calls: list[str] = []
    monkeypatch.setattr(orchestrator, "_execute_stage", recording_stage(calls))

    orchestrator.run_task(task.id, settings_for_tests(), None, None, engine=engine)

    assert calls == []
