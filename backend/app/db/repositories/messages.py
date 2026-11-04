"""Persistence operations for chat messages."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Message


class MessageRepository:
    """Message persistence for conversations."""

    @staticmethod
    def create(
        session: Session,
        conversation_id: UUID,
        role: str,
        content: str,
        content_type: str = "text",
        metadata_json: dict | None = None,
        token_count: int | None = None,
    ) -> Message:
        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            content_type=content_type,
            metadata_json=metadata_json or {},
            token_count=token_count,
        )
        session.add(message)
        session.commit()
        session.refresh(message)
        return message

    @staticmethod
    def list_for_conversation(session: Session, conversation_id: UUID) -> list[Message]:
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
        )
        return list(session.scalars(statement))

    @staticmethod
    def get_recent(session: Session, conversation_id: UUID, limit: int = 20) -> list[Message]:
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        messages = list(session.scalars(statement))
        messages.reverse()
        return messages
