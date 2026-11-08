"""Persistence operations for agent thoughts."""

from uuid import UUID

from sqlalchemy import desc, select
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
    def list_for_conversation(
        session: Session,
        conversation_id: UUID,
        *,
        limit: int | None = None,
    ) -> list[AgentThought]:
        """Return thoughts oldest-first; ``limit`` keeps only the newest rows.

        Long conversations can accumulate thousands of activity rows, so callers
        that only render recent activity should pass a bound. The limited query
        reads newest-first (hitting the conversation/time index) and then reverses
        the page so the result stays chronological.
        """

        if limit is None:
            statement = (
                select(AgentThought)
                .where(AgentThought.conversation_id == conversation_id)
                .order_by(AgentThought.created_at, AgentThought.id)
            )
            return list(session.scalars(statement))

        statement = (
            select(AgentThought)
            .where(AgentThought.conversation_id == conversation_id)
            .order_by(desc(AgentThought.created_at), desc(AgentThought.id))
            .limit(limit)
        )
        thoughts = list(session.scalars(statement))
        thoughts.reverse()
        return thoughts

    @staticmethod
    def list_for_task(session: Session, task_id: UUID) -> list[AgentThought]:
        statement = (
            select(AgentThought)
            .where(AgentThought.task_id == task_id)
            .order_by(AgentThought.created_at)
        )
        return list(session.scalars(statement))
