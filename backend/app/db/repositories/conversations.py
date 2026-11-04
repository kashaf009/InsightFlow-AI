"""Persistence operations for chat conversations."""

from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..models import Conversation


class ConversationRepository:
    """Conversation persistence scoped to owners."""

    @staticmethod
    def create(
        session: Session, project_id: UUID, owner_id: UUID, title: str | None = None
    ) -> Conversation:
        conversation = Conversation(project_id=project_id, owner_id=owner_id, title=title)
        session.add(conversation)
        session.commit()
        session.refresh(conversation)
        return conversation

    @staticmethod
    def list_for_owner(session: Session, project_id: UUID, owner_id: UUID) -> list[Conversation]:
        statement = (
            select(Conversation)
            .where(Conversation.project_id == project_id, Conversation.owner_id == owner_id)
            .order_by(desc(Conversation.updated_at), Conversation.id)
        )
        return list(session.scalars(statement))

    @staticmethod
    def get_for_owner(
        session: Session, conversation_id: UUID, owner_id: UUID
    ) -> Conversation | None:
        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.owner_id == owner_id,
        )
        return session.scalar(statement)

    @staticmethod
    def update_title(session: Session, conversation: Conversation, title: str) -> Conversation:
        conversation.title = title
        session.add(conversation)
        session.commit()
        session.refresh(conversation)
        return conversation
