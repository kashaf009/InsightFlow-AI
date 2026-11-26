"""Persistence operations for resumable agent tasks.

A task is the durable execution record behind one chat request. The orchestrator
claims a lease before doing work, writes a checkpoint after every stage, and
releases the lease when it finishes. Recovery can therefore resume a task from
the first stage that is not in ``completed_steps`` without repeating work.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.orm import Session

from ..models import AgentTask

# Paused tasks stay visible to state/replay but claim and recovery deliberately
# ignore them until a later commit resumes the checkpoint.
ACTIVE_STATUSES = ("pending", "running", "waiting_human", "paused")
TERMINAL_STATUSES = ("completed", "failed", "cancelled", "stopped")
DEFAULT_LEASE_SECONDS = 180

# Both agents persist runs in agent_tasks. Recovery must never hand one agent's
# task to the other worker: the analysis pipeline would treat a blog brief as a
# missing upload, and the blog graph would reject a chat dataset reference.
ANALYSIS_TASK_TYPES = frozenset({"analyze", "analysis", "upload_process"})
BLOG_TASK_TYPES = frozenset({"blog_generate", "blog_revise"})


class AgentTaskRepository:
    """Agent task persistence with checkpoint and lease semantics."""

    @staticmethod
    def create(
        session: Session,
        conversation_id: UUID,
        project_id: UUID,
        owner_id: UUID,
        task_type: str,
        state_json: dict[str, Any] | None = None,
        *,
        current_step: str | None = "Queued",
    ) -> AgentTask:
        task = AgentTask(
            conversation_id=conversation_id,
            project_id=project_id,
            owner_id=owner_id,
            task_type=task_type,
            status="pending",
            progress_percent=0,
            current_step=current_step,
            state_json=state_json or {},
            step_index=0,
            completed_steps=[],
            attempts=0,
        )
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def get(session: Session, task_id: UUID) -> AgentTask | None:
        return session.get(AgentTask, task_id)

    @staticmethod
    def get_for_owner(session: Session, task_id: UUID, owner_id: UUID) -> AgentTask | None:
        return session.scalar(
            select(AgentTask).where(AgentTask.id == task_id, AgentTask.owner_id == owner_id)
        )

    @staticmethod
    def get_active_for_conversation(session: Session, conversation_id: UUID) -> AgentTask | None:
        statement = (
            select(AgentTask)
            .where(AgentTask.conversation_id == conversation_id)
            .where(AgentTask.status.in_(ACTIVE_STATUSES))
            .order_by(desc(AgentTask.created_at))
        )
        return session.scalars(statement).first()

    @staticmethod
    def get_latest_for_conversation(session: Session, conversation_id: UUID) -> AgentTask | None:
        statement = (
            select(AgentTask)
            .where(AgentTask.conversation_id == conversation_id)
            .order_by(desc(AgentTask.created_at))
        )
        return session.scalars(statement).first()

    @staticmethod
    def claim(
        session: Session,
        task_id: UUID,
        *,
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
    ) -> bool:
        """Atomically claim an unleased or expired task.

        Returns ``True`` only when this caller owns the lease, which is what
        prevents two workers from executing the same task after a restart.
        """

        now = datetime.now(UTC)
        statement = (
            update(AgentTask)
            .where(AgentTask.id == task_id)
            .where(AgentTask.status.in_(("pending", "running")))
            .where(
                or_(
                    AgentTask.lease_expires_at.is_(None),
                    AgentTask.lease_expires_at < now,
                )
            )
            .values(
                status="running",
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                attempts=AgentTask.attempts + 1,
                started_at=func.coalesce(AgentTask.started_at, now),
                updated_at=now,
            )
        )
        result = session.execute(statement.execution_options(synchronize_session=False))
        session.commit()
        return result.rowcount == 1

    @staticmethod
    def renew_lease(
        session: Session,
        task: AgentTask,
        *,
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
    ) -> None:
        task.lease_expires_at = datetime.now(UTC) + timedelta(seconds=lease_seconds)
        session.add(task)
        session.commit()

    @staticmethod
    def checkpoint(
        session: Session,
        task: AgentTask,
        *,
        step_index: int,
        completed_steps: list[str],
        progress_percent: int,
        current_step: str | None,
        state_json: dict[str, Any] | None = None,
        status: str = "running",
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
    ) -> AgentTask:
        task.step_index = step_index
        task.completed_steps = list(completed_steps)
        task.progress_percent = max(0, min(100, progress_percent))
        task.current_step = current_step
        task.status = status
        if state_json is not None:
            task.state_json = state_json
        task.lease_expires_at = datetime.now(UTC) + timedelta(seconds=lease_seconds)
        if status == "running" and task.started_at is None:
            task.started_at = datetime.now(UTC)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def set_state(
        session: Session,
        task: AgentTask,
        state_json: dict[str, Any],
        *,
        commit: bool = True,
    ) -> AgentTask:
        task.state_json = state_json
        session.add(task)
        if commit:
            session.commit()
            session.refresh(task)
        return task

    @staticmethod
    def waiting_human(
        session: Session,
        task: AgentTask,
        *,
        progress_percent: int,
        current_step: str,
        state_json: dict[str, Any] | None = None,
    ) -> AgentTask:
        task.status = "waiting_human"
        task.progress_percent = max(0, min(100, progress_percent))
        task.current_step = current_step
        task.lease_expires_at = None
        if state_json is not None:
            task.state_json = state_json
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def complete(
        session: Session,
        task: AgentTask,
        result_json: dict[str, Any],
        *,
        state_json: dict[str, Any] | None = None,
    ) -> AgentTask:
        task.status = "completed"
        task.progress_percent = 100
        task.current_step = "Completed"
        task.result_json = result_json
        task.lease_expires_at = None
        task.completed_at = datetime.now(UTC)
        if state_json is not None:
            task.state_json = state_json
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def cancel(session: Session, task: AgentTask) -> AgentTask:
        """Mark a task cancelled and release its lease immediately."""

        task.status = "cancelled"
        task.lease_expires_at = None
        task.updated_at = datetime.now(UTC)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def pause(
        session: Session,
        task: AgentTask,
        *,
        current_step: str = "Paused by you",
        state_json: dict[str, Any] | None = None,
        completed_steps: list[str] | None = None,
        step_index: int | None = None,
        progress_percent: int | None = None,
    ) -> AgentTask:
        """Pause a task while preserving its checkpoint, files, and artifacts."""

        if state_json is not None:
            task.state_json = state_json
        if completed_steps is not None:
            task.completed_steps = list(completed_steps)
        if step_index is not None:
            task.step_index = step_index
        if progress_percent is not None:
            task.progress_percent = max(0, min(100, progress_percent))
        task.status = "paused"
        task.current_step = current_step
        task.lease_expires_at = None
        task.updated_at = datetime.now(UTC)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def resume(
        session: Session,
        task: AgentTask,
        *,
        current_step: str = "Resuming from checkpoint",
    ) -> AgentTask:
        """Requeue a paused task with its checkpoint intact and no lease held."""

        task.status = "pending"
        task.current_step = current_step
        task.lease_expires_at = None
        task.updated_at = datetime.now(UTC)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def stop(
        session: Session,
        task: AgentTask,
        *,
        current_step: str = "Stopped by you",
    ) -> AgentTask:
        """End the current run without deleting chat history or artifacts."""

        task.status = "stopped"
        task.current_step = current_step
        task.lease_expires_at = None
        task.completed_at = datetime.now(UTC)
        task.updated_at = datetime.now(UTC)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def fail(
        session: Session,
        task: AgentTask,
        error_json: dict[str, Any],
        *,
        state_json: dict[str, Any] | None = None,
    ) -> AgentTask:
        task.status = "failed"
        task.error_json = error_json
        task.lease_expires_at = None
        task.completed_at = datetime.now(UTC)
        if state_json is not None:
            task.state_json = state_json
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def set_action(
        session: Session,
        task: AgentTask,
        action: str,
        *,
        state_json: dict[str, Any],
    ) -> AgentTask:
        """Record the HITL decision and return the task to the queue."""

        task.state_json = state_json
        task.status = "pending"
        task.lease_expires_at = None
        task.completed_at = None
        task.error_json = None
        task.progress_percent = max(task.progress_percent, 70)
        task.current_step = "Resuming from your decision"
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def list_recoverable(
        session: Session,
        *,
        now: datetime | None = None,
        task_types: Iterable[str] | None = None,
    ) -> list[AgentTask]:
        """Return tasks that should be resumed after a crash or restart."""

        active_now = now or datetime.now(UTC)
        statement = (
            select(AgentTask)
            .where(AgentTask.status.in_(("pending", "running")))
            .where(
                or_(
                    AgentTask.lease_expires_at.is_(None),
                    AgentTask.lease_expires_at < active_now,
                )
            )
            .order_by(AgentTask.created_at)
        )
        if task_types is not None:
            statement = statement.where(AgentTask.task_type.in_(tuple(task_types)))
        return list(session.scalars(statement))

    @staticmethod
    def list_active_for_owner(session: Session, owner_id: UUID) -> list[AgentTask]:
        statement = (
            select(AgentTask)
            .where(AgentTask.owner_id == owner_id)
            .where(AgentTask.status.in_(ACTIVE_STATUSES))
            .order_by(desc(AgentTask.updated_at))
        )
        return list(session.scalars(statement))
