"""Persistence operations for chat conversations."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..models import Conversation


class ConversationRepository:
    """Conversation persistence scoped to owners and workspace surfaces."""

    @staticmethod
    def create(
        session: Session,
        project_id: UUID,
        owner_id: UUID,
        title: str | None = None,
        *,
        surface: str = "chat",
    ) -> Conversation:
        conversation = Conversation(
            project_id=project_id,
            owner_id=owner_id,
            title=title,
            surface=surface,
        )
        session.add(conversation)
        session.commit()
        session.refresh(conversation)
        return conversation

    @staticmethod
    def list_for_owner(
        session: Session,
        project_id: UUID,
        owner_id: UUID,
        *,
        surface: str = "chat",
    ) -> list[Conversation]:
        statement = (
            select(Conversation)
            .where(
                Conversation.project_id == project_id,
                Conversation.owner_id == owner_id,
                Conversation.surface == surface,
            )
            .order_by(desc(Conversation.updated_at), Conversation.id)
        )
        return list(session.scalars(statement))

    @staticmethod
    def get_for_owner(
        session: Session,
        conversation_id: UUID,
        owner_id: UUID,
        *,
        surface: str | None = None,
    ) -> Conversation | None:
        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.owner_id == owner_id,
        )
        if surface is not None:
            statement = statement.where(Conversation.surface == surface)
        return session.scalar(statement)

    @staticmethod
    def update_title(session: Session, conversation: Conversation, title: str) -> Conversation:
        conversation.title = title
        session.add(conversation)
        session.commit()
        session.refresh(conversation)
        return conversation

    @staticmethod
    def touch(session: Session, conversation: Conversation, *, commit: bool = True) -> Conversation:
        conversation.updated_at = datetime.now(UTC)
        session.add(conversation)
        if commit:
            session.commit()
            session.refresh(conversation)
        return conversation

    @staticmethod
    def update_metadata(
        session: Session,
        conversation: Conversation,
        metadata_json: dict,
        *,
        commit: bool = True,
    ) -> Conversation:
        conversation.metadata_json = metadata_json
        conversation.updated_at = datetime.now(UTC)
        session.add(conversation)
        if commit:
            session.commit()
            session.refresh(conversation)
        return conversation

    @staticmethod
    def delete(session: Session, conversation: Conversation) -> None:
        session.delete(conversation)
        session.commit()
