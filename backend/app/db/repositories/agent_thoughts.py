"""Persistence operations for agent thoughts."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AgentThought


class AgentThoughtRepository:
    """Agent thought persistence for streaming."""

    @staticmethod
    def create(
        session: Session,
        task_id: UUID,
        conversation_id: UUID,
        thought_type: str,
        content: str,
        metadata_json: dict | None = None,
    ) -> AgentThought:
        thought = AgentThought(
            task_id=task_id,
            conversation_id=conversation_id,
            thought_type=thought_type,
            content=content,
            metadata_json=metadata_json or {},
        )
        session.add(thought)
        session.commit()
        session.refresh(thought)
        return thought

    @staticmethod
    def list_for_conversation(session: Session, conversation_id: UUID) -> list[AgentThought]:
        statement = (
            select(AgentThought)
            .where(AgentThought.conversation_id == conversation_id)
            .order_by(AgentThought.created_at)
        )
        return list(session.scalars(statement))

    @staticmethod
    def list_for_task(session: Session, task_id: UUID) -> list[AgentThought]:
        statement = (
            select(AgentThought)
            .where(AgentThought.task_id == task_id)
            .order_by(AgentThought.created_at)
        )
        return list(session.scalars(statement))
