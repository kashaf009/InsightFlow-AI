"""Persistence operations for agent tasks."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..models import AgentTask


class AgentTaskRepository:
    """Agent task persistence for resumability."""

    @staticmethod
    def create(
        session: Session,
        conversation_id: UUID,
        project_id: UUID,
        owner_id: UUID,
        task_type: str,
        state_json: dict | None = None,
    ) -> AgentTask:
        task = AgentTask(
            conversation_id=conversation_id,
            project_id=project_id,
            owner_id=owner_id,
            task_type=task_type,
            status="pending",
            progress_percent=0,
            state_json=state_json or {},
        )
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def get(session: Session, task_id: UUID) -> AgentTask | None:
        return session.get(AgentTask, task_id)

    @staticmethod
    def get_active_for_conversation(session: Session, conversation_id: UUID) -> AgentTask | None:
        statement = (
            select(AgentTask)
            .where(AgentTask.conversation_id == conversation_id)
            .where(AgentTask.status.in_(["pending", "running", "waiting_human"]))
            .order_by(desc(AgentTask.created_at))
        )
        return session.scalar(statement)

    @staticmethod
    def update_progress(
        session: Session,
        task: AgentTask,
        status: str,
        progress_percent: int,
        current_step: str | None = None,
        state_json: dict | None = None,
    ) -> AgentTask:
        task.status = status
        task.progress_percent = progress_percent
        task.current_step = current_step
        if state_json is not None:
            task.state_json = state_json
        if status == "running" and task.started_at is None:
            task.started_at = datetime.now(UTC)
        if status in ("completed", "failed", "cancelled") and task.completed_at is None:
            task.completed_at = datetime.now(UTC)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def complete(session: Session, task: AgentTask, result_json: dict) -> AgentTask:
        task.status = "completed"
        task.progress_percent = 100
        task.result_json = result_json
        task.completed_at = datetime.now(UTC)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @staticmethod
    def fail(session: Session, task: AgentTask, error_json: dict) -> AgentTask:
        task.status = "failed"
        task.error_json = error_json
        task.completed_at = datetime.now(UTC)
        session.add(task)
        session.commit()
        session.refresh(task)
        return task
