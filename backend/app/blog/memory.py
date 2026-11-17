"""Blog-scoped adapters over the existing short- and long-term memory."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config.settings import get_settings
from ..db.models import AgentMemory, Conversation
from ..db.repositories.conversations import ConversationRepository
from ..services.memory import (
    embed_text,
    refresh_short_term_summary,
    remember,
    score_memory,
    short_term_context,
)

SURFACE = "blog"
_DEDUPE_WINDOW = timedelta(days=7)
_DEDUPE_TYPES = frozenset({"preference", "pattern", "insight"})


def blog_short_term(
    session: Session,
    conversation: Conversation,
    *,
    limit: int = 12,
) -> dict[str, Any]:
    """Return the bounded context a blog follow-up should carry."""

    context = short_term_context(session, conversation, limit=limit)
    metadata = conversation.metadata_json if isinstance(conversation.metadata_json, dict) else {}
    context["blog"] = metadata.get("blog") or {}
    context["surface"] = SURFACE
    return context


def blog_long_term(
    session: Session,
    *,
    owner_id: UUID,
    project_id: UUID | None,
    query: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve only blog memories, using the existing hybrid scoring."""

    if not query.strip():
        return []
    now = datetime.now(UTC)
    statement = select(AgentMemory).where(
        AgentMemory.owner_id == owner_id,
        AgentMemory.memory_type.in_(sorted(_DEDUPE_TYPES)),
        AgentMemory.metadata_json["surface"].as_string() == SURFACE,
    )
    if project_id is not None:
        statement = statement.where(AgentMemory.project_id == project_id)
    rows = list(session.scalars(statement))
    query_embedding = embed_text(query) if get_settings().memory_embeddings_enabled else None
    ranked = sorted(
        (
            (
                score_memory(memory, _tokens(query), now=now, query_embedding=query_embedding),
                memory,
            )
            for memory in rows
            if memory.expires_at is None or _aware(memory.expires_at) > now
        ),
        key=lambda item: (item[0], item[1].created_at),
        reverse=True,
    )
    selected = [(score, memory) for score, memory in ranked[:limit] if score > 0]
    for _, memory in selected:
        memory.access_count += 1
        memory.last_accessed_at = now
        session.add(memory)
    if selected:
        session.commit()
    return [
        {
            "id": str(memory.id),
            "memory_type": memory.memory_type,
            "content": memory.content,
            "score": score,
            "metadata": memory.metadata_json,
        }
        for score, memory in selected
    ]


def remember_blog_preference(
    session: Session,
    *,
    owner_id: UUID,
    project_id: UUID | None,
    conversation_id: UUID | None,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> AgentMemory:
    """Store a durable voice, audience, or vocabulary preference."""

    return _remember_blog_fact(
        session,
        owner_id=owner_id,
        project_id=project_id,
        conversation_id=conversation_id,
        memory_type="preference",
        content=content,
        importance_score=0.75,
        metadata=metadata,
    )


def remember_blog_pattern(
    session: Session,
    *,
    owner_id: UUID,
    project_id: UUID | None,
    conversation_id: UUID | None,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> AgentMemory:
    """Store a durable recurring topic or outline pattern."""

    return _remember_blog_fact(
        session,
        owner_id=owner_id,
        project_id=project_id,
        conversation_id=conversation_id,
        memory_type="pattern",
        content=content,
        importance_score=0.65,
        metadata=metadata,
    )


def refresh_blog_summary(
    session: Session,
    conversation: Conversation,
    *,
    document_id: UUID | str | None,
    title: str | None,
    mode: str | None,
    version: int | None,
) -> str:
    """Refresh the rolling summary without overwriting other metadata."""

    summary = refresh_short_term_summary(session, conversation)
    metadata = dict(conversation.metadata_json or {})
    blog = dict(metadata.get("blog") or {})
    blog.update(
        {
            "last_document_id": str(document_id) if document_id else blog.get("last_document_id"),
            "last_title": (title or "")[:200] or blog.get("last_title"),
            "last_mode": mode or blog.get("last_mode"),
            "last_version": version or blog.get("last_version"),
            "updated_at": datetime.now(UTC).isoformat(),
        }
    )
    metadata["surface"] = SURFACE
    metadata["blog"] = blog
    ConversationRepository.update_metadata(session, conversation, metadata)
    return summary


def _remember_blog_fact(
    session: Session,
    *,
    owner_id: UUID,
    project_id: UUID | None,
    conversation_id: UUID | None,
    memory_type: str,
    content: str,
    importance_score: float,
    metadata: dict[str, Any] | None,
) -> AgentMemory:
    cleaned = " ".join(content.split()).strip()[:1000]
    if not cleaned:
        raise ValueError("A blog memory needs non-empty content.")
    normalized = cleaned.lower()
    cutoff = datetime.now(UTC) - _DEDUPE_WINDOW
    existing_rows = session.scalars(
        select(AgentMemory).where(
            AgentMemory.owner_id == owner_id,
            AgentMemory.memory_type == memory_type,
            AgentMemory.metadata_json["surface"].as_string() == SURFACE,
        )
    )
    for existing in existing_rows:
        created = _aware(existing.created_at)
        if created >= cutoff and " ".join(existing.content.split()).lower() == normalized:
            return existing

    payload = dict(metadata or {})
    payload["surface"] = SURFACE
    payload["kind"] = memory_type
    return remember(
        session,
        owner_id=owner_id,
        project_id=project_id,
        conversation_id=conversation_id,
        memory_type=memory_type,
        content=cleaned,
        importance_score=importance_score,
        metadata_json=payload,
    )


def _tokens(value: str) -> set[str]:
    return {token.lower() for token in value.split() if len(token) > 2}


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


__all__ = (
    "blog_long_term",
    "blog_short_term",
    "refresh_blog_summary",
    "remember_blog_pattern",
    "remember_blog_preference",
)
