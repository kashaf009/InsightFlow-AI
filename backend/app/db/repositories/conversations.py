"""Persistence operations for chat conversations."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import column, delete, desc, insert, select, table, update
from sqlalchemy.orm import Session, defer
from sqlalchemy.orm.attributes import set_committed_value

from ...core.errors import DatabaseMigrationRequiredError
from ..models import Conversation
from ..readiness import conversations_support_surface

_LEGACY_COLUMNS = (
    "id",
    "project_id",
    "owner_id",
    "title",
    "status",
    "metadata_json",
    "created_at",
    "updated_at",
)
_LEGACY_CONVERSATIONS = table(
    "conversations",
    *(column(name, Conversation.__table__.c[name].type) for name in _LEGACY_COLUMNS),
)


def _legacy_requested(surface: str | None) -> bool:
    """Return True when a request targets the chat surface or any surface."""

    return surface in {None, "chat"}


def _base_values(
    project_id: UUID,
    owner_id: UUID,
    title: str | None,
    *,
    conversation_id: UUID | None = None,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    return {
        "id": conversation_id or uuid4(),
        "project_id": project_id,
        "owner_id": owner_id,
        "title": title,
        "status": "active",
        "metadata_json": {},
        "created_at": now,
        "updated_at": now,
    }


class ConversationRepository:
    """Conversation persistence scoped to owners and workspace surfaces."""

    @staticmethod
    def _hydrate_legacy(conversation: Conversation | None) -> Conversation | None:
        if conversation is not None:
            set_committed_value(conversation, "surface", "chat")
        return conversation

    @staticmethod
    def _load(session: Session, conversation_id: UUID, *, legacy: bool) -> Conversation | None:
        statement = select(Conversation).where(Conversation.id == conversation_id)
        if legacy:
            statement = statement.options(defer(Conversation.surface))
        conversation = session.scalar(statement)
        if legacy:
            return ConversationRepository._hydrate_legacy(conversation)
        return conversation

    @staticmethod
    def create(
        session: Session,
        project_id: UUID,
        owner_id: UUID,
        title: str | None = None,
        *,
        surface: str = "chat",
    ) -> Conversation:
        if not conversations_support_surface(session):
            if surface != "chat":
                raise DatabaseMigrationRequiredError()
            values = _base_values(project_id, owner_id, title)
            session.execute(insert(_LEGACY_CONVERSATIONS).values(**values))
            session.commit()
            conversation = ConversationRepository._load(session, values["id"], legacy=True)
            if conversation is None:  # pragma: no cover - defensive
                raise DatabaseMigrationRequiredError()
            return conversation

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
        supported = conversations_support_surface(session)
        if not supported and surface != "chat":
            return []

        statement = select(Conversation).where(
            Conversation.project_id == project_id,
            Conversation.owner_id == owner_id,
        )
        if supported:
            statement = statement.where(Conversation.surface == surface)
        else:
            statement = statement.options(defer(Conversation.surface))
        statement = statement.order_by(desc(Conversation.updated_at), Conversation.id)
        conversations = list(session.scalars(statement))
        if not supported:
            for conversation in conversations:
                ConversationRepository._hydrate_legacy(conversation)
        return conversations

    @staticmethod
    def get_for_owner(
        session: Session,
        conversation_id: UUID,
        owner_id: UUID,
        *,
        surface: str | None = None,
    ) -> Conversation | None:
        supported = conversations_support_surface(session)
        if not supported and not _legacy_requested(surface):
            return None

        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.owner_id == owner_id,
        )
        if supported and surface is not None:
            statement = statement.where(Conversation.surface == surface)
        if not supported:
            statement = statement.options(defer(Conversation.surface))
        conversation = session.scalar(statement)
        if not supported:
            return ConversationRepository._hydrate_legacy(conversation)
        return conversation

    @staticmethod
    def update_title(session: Session, conversation: Conversation, title: str) -> Conversation:
        if not conversations_support_surface(session):
            session.execute(
                update(_LEGACY_CONVERSATIONS)
                .where(_LEGACY_CONVERSATIONS.c.id == conversation.id)
                .values(title=title, updated_at=datetime.now(UTC))
            )
            session.commit()
            refreshed = ConversationRepository._load(session, conversation.id, legacy=True)
            if refreshed is None:  # pragma: no cover - defensive
                raise DatabaseMigrationRequiredError()
            return refreshed

        conversation.title = title
        session.add(conversation)
        session.commit()
        session.refresh(conversation)
        return conversation

    @staticmethod
    def touch(session: Session, conversation: Conversation, *, commit: bool = True) -> Conversation:
        if not conversations_support_surface(session):
            values = {"updated_at": datetime.now(UTC)}
            if commit:
                session.execute(
                    update(_LEGACY_CONVERSATIONS)
                    .where(_LEGACY_CONVERSATIONS.c.id == conversation.id)
                    .values(**values)
                )
                session.commit()
                refreshed = ConversationRepository._load(session, conversation.id, legacy=True)
                if refreshed is None:  # pragma: no cover - defensive
                    raise DatabaseMigrationRequiredError()
                return refreshed
            conversation.updated_at = values["updated_at"]
            return conversation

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
        if not conversations_support_surface(session):
            values = {"metadata_json": metadata_json, "updated_at": datetime.now(UTC)}
            if commit:
                session.execute(
                    update(_LEGACY_CONVERSATIONS)
                    .where(_LEGACY_CONVERSATIONS.c.id == conversation.id)
                    .values(**values)
                )
                session.commit()
                refreshed = ConversationRepository._load(session, conversation.id, legacy=True)
                if refreshed is None:  # pragma: no cover - defensive
                    raise DatabaseMigrationRequiredError()
                return refreshed
            conversation.metadata_json = metadata_json
            conversation.updated_at = values["updated_at"]
            return conversation

        conversation.metadata_json = metadata_json
        conversation.updated_at = datetime.now(UTC)
        session.add(conversation)
        if commit:
            session.commit()
            session.refresh(conversation)
        return conversation

    @staticmethod
    def delete(session: Session, conversation: Conversation) -> None:
        if not conversations_support_surface(session):
            session.execute(
                delete(_LEGACY_CONVERSATIONS).where(_LEGACY_CONVERSATIONS.c.id == conversation.id)
            )
            session.commit()
            return
        session.delete(conversation)
        session.commit()
