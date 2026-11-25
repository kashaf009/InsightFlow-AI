"""Tests for the offline blog-recovery repair script (SQLite only)."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from app.config.settings import Settings
from app.db.base import Base
from app.db.models import AgentTask, Conversation, Message, Project
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "repair_blog_recovery.py"
SPEC = importlib.util.spec_from_file_location("repair_blog_recovery", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
repair_blog_recovery = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = repair_blog_recovery
SPEC.loader.exec_module(repair_blog_recovery)

OWNER = UUID("11111111-1111-4111-8111-111111111111")
PROJECT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
CONVERSATION = UUID("c0c0c0c0-0000-4000-8000-000000000001")


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = Session(engine)
    db.add(Project(id=PROJECT, owner_id=OWNER, name="My workspace"))
    db.add(
        Conversation(
            id=CONVERSATION,
            project_id=PROJECT,
            owner_id=OWNER,
            title="Blog",
            surface="blog",
        )
    )
    db.commit()
    yield db
    db.close()
    engine.dispose()


def add_task(
    session: Session,
    *,
    task_type: str = "blog_generate",
    status: str = "failed",
    state_json: dict[str, Any] | None = None,
    error_json: dict[str, Any] | None = None,
    created_at: datetime | None = None,
) -> AgentTask:
    task = AgentTask(
        conversation_id=CONVERSATION,
        project_id=PROJECT,
        owner_id=OWNER,
        task_type=task_type,
        status=status,
        progress_percent=100,
        current_step="Failed",
        state_json=state_json
        or {"brief": {"topic": "Data quality"}, "document_id": str(UUID(int=9))},
        error_json=error_json
        or {
            "code": "NO_FILE",
            "message": "There is no file to analyze in this request.",
        },
        step_index=5,
        completed_steps=["router", "write_section"],
        attempts=1,
        lease_expires_at=datetime.now(UTC),
        completed_at=datetime.now(UTC),
    )
    if created_at is not None:
        task.created_at = created_at
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def add_error_message(session: Session) -> Message:
    message = Message(
        conversation_id=CONVERSATION,
        role="assistant",
        content=repair_blog_recovery.MISROUTED_MESSAGE,
        content_type="text",
        metadata_json={"error": {"code": "NO_FILE"}},
    )
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def test_dry_run_reports_but_does_not_change_rows(session: Session) -> None:
    task = add_task(session)
    message = add_error_message(session)

    report = repair_blog_recovery.repair_misrouted_blog_tasks(
        session, apply=False, remove_error_messages=True
    )

    assert len(report.candidates) == 1
    assert report.candidates[0].task_id == task.id
    assert report.candidates[0].action == "requeue"
    assert report.candidates[0].message_ids == (message.id,)
    assert report.messages_removed == 0
    session.refresh(task)
    assert task.status == "failed"
    assert task.error_json is not None
    assert session.get(Message, message.id) is not None


def test_apply_requeues_the_task_and_can_remove_the_message(session: Session) -> None:
    task = add_task(session)
    message = add_error_message(session)

    report = repair_blog_recovery.repair_misrouted_blog_tasks(
        session, apply=True, remove_error_messages=True
    )

    session.refresh(task)
    assert report.messages_removed == 1
    assert task.status == "pending"
    assert task.error_json is None
    assert task.lease_expires_at is None
    assert task.completed_at is None
    assert task.current_step == "Queued"
    assert task.completed_steps == ["router", "write_section"]
    assert session.get(Message, message.id) is None


def test_apply_preserves_the_message_by_default(session: Session) -> None:
    task = add_task(session)
    message = add_error_message(session)

    report = repair_blog_recovery.repair_misrouted_blog_tasks(session, apply=True)

    assert report.candidates[0].message_ids == (message.id,)
    assert report.messages_removed == 0
    session.refresh(task)
    assert task.status == "pending"
    assert session.get(Message, message.id) is not None


def test_superseded_task_is_cancelled_instead_of_requeued(session: Session) -> None:
    older = add_task(session, created_at=datetime(2026, 11, 25, 10, tzinfo=UTC))
    add_task(
        session,
        status="running",
        created_at=datetime(2026, 11, 25, 13, tzinfo=UTC),
    )

    report = repair_blog_recovery.repair_misrouted_blog_tasks(session, apply=True)

    assert report.candidates[0].action == "cancel_superseded"
    assert report.candidates[0].successor_task_id is not None
    session.refresh(older)
    assert older.status == "cancelled"
    assert older.completed_at is not None


def test_analysis_tasks_and_ordinary_blog_failures_are_ignored(session: Session) -> None:
    add_task(session, task_type="upload_process")
    add_task(
        session,
        state_json={
            "brief": {"topic": "Data quality"},
            "document_id": str(UUID(int=9)),
            "upload_ids": [str(UUID(int=8))],
        },
    )
    add_task(
        session,
        error_json={"code": "LLM_ERROR", "message": "Provider unavailable."},
    )

    report = repair_blog_recovery.repair_misrouted_blog_tasks(session, apply=True)

    assert report.candidates == ()
    tasks = list(session.scalars(select(AgentTask)))
    assert all(task.status == "failed" for task in tasks)


def test_settings_read_the_backend_env_file_without_printing_it() -> None:
    settings = Settings(_env_file=str(repair_blog_recovery.BACKEND / ".env"))

    assert settings.app_version
    assert settings.resolved_database_url is not None
