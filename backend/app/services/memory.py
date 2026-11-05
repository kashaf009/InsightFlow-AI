"""Short-term conversation context and long-term PostgreSQL memory.

The two layers have different jobs:

* short-term memory is a bounded window of the current conversation plus a
  rolling deterministic summary stored on the conversation row;
* long-term memory is a small set of durable, scored facts that can be
  retrieved in later conversations.

No message is copied into long-term memory automatically. Callers must decide
that a fact is durable, which keeps the memory table small and relevant.
"""

from __future__ import annotations

import hashlib
import math
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config.settings import get_settings
from ..db.models import AgentMemory, Conversation, Message
from ..db.repositories.conversations import ConversationRepository
from ..db.types import MEMORY_EMBEDDING_DIMENSIONS

_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{2,}")
_SHORT_TERM_TTL = timedelta(days=14)
_MAX_SUMMARY_CHARS = 1200


def _tokens(value: str) -> set[str]:
    return {token.lower() for token in _TOKEN.findall(value)}


def embed_text(text: str, *, dimensions: int = MEMORY_EMBEDDING_DIMENSIONS) -> list[float]:
    """Build a deterministic, normalized hashing embedding.

    This keeps semantic retrieval fully offline and reproducible. Swap in a
    provider-backed embedder later without changing the storage contract.
    """

    vector = [0.0] * dimensions
    for token in _tokens(text):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % dimensions
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(component * component for component in vector))
    if norm == 0.0:
        return vector
    return [component / norm for component in vector]


def cosine_similarity(left: list[float] | None, right: list[float] | None) -> float:
    """Return cosine similarity clamped to ``[0, 1]`` for scoring."""

    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (left_norm * right_norm)))


def summarize_messages(messages: list[Message]) -> str:
    """Build a compact deterministic summary of a conversation window."""

    user_points: list[str] = []
    assistant_points: list[str] = []
    for message in messages:
        content = " ".join(message.content.split())
        if not content:
            continue
        point = content[:220]
        if message.role == "user":
            if point not in user_points:
                user_points.append(point)
        elif message.role == "assistant":
            if point not in assistant_points:
                assistant_points.append(point)
    parts: list[str] = []
    if user_points:
        parts.append("User asked: " + " | ".join(user_points[-4:]))
    if assistant_points:
        parts.append("Assistant reported: " + " | ".join(assistant_points[-3:]))
    summary = " ".join(parts)
    return summary[:_MAX_SUMMARY_CHARS]


def refresh_short_term_summary(session: Session, conversation: Conversation) -> str:
    """Store a rolling summary on the conversation without touching messages."""

    messages = list(
        session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(30)
        )
    )
    messages.reverse()
    summary = summarize_messages(messages)
    metadata = dict(conversation.metadata_json or {})
    metadata["summary"] = summary
    metadata["summary_updated_at"] = datetime.now(UTC).isoformat()
    metadata["summary_message_count"] = len(messages)
    ConversationRepository.update_metadata(session, conversation, metadata)
    return summary


def short_term_context(
    session: Session,
    conversation: Conversation,
    *,
    limit: int = 12,
) -> dict[str, Any]:
    """Return the bounded context the agent should carry into a new turn."""

    messages = list(
        session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
    )
    messages.reverse()
    metadata = conversation.metadata_json if isinstance(conversation.metadata_json, dict) else {}
    return {
        "summary": metadata.get("summary"),
        "messages": [
            {"role": message.role, "content": message.content[:500]} for message in messages
        ],
        "uploads": metadata.get("uploads", []),
        "pending_action": metadata.get("pending_action"),
        "last_analysis": metadata.get("last_analysis"),
    }


def remember(
    session: Session,
    *,
    owner_id: UUID,
    project_id: UUID | None,
    conversation_id: UUID | None,
    memory_type: str,
    content: str,
    importance_score: float = 0.5,
    metadata_json: dict[str, Any] | None = None,
    expires_at: datetime | None = None,
    commit: bool = True,
) -> AgentMemory:
    """Create one durable memory, keeping the score inside its valid range."""

    cleaned = content.strip()[:4000]
    embedding = embed_text(cleaned) if get_settings().memory_embeddings_enabled else None
    memory = AgentMemory(
        owner_id=owner_id,
        project_id=project_id,
        conversation_id=conversation_id,
        memory_type=memory_type,
        content=cleaned,
        importance_score=max(0.0, min(1.0, importance_score)),
        embedding=embedding,
        metadata_json=metadata_json or {},
        expires_at=expires_at,
    )
    session.add(memory)
    if commit:
        session.commit()
        session.refresh(memory)
    else:
        session.flush()
    return memory


def remember_short_term(
    session: Session,
    *,
    owner_id: UUID,
    project_id: UUID | None,
    conversation_id: UUID,
    content: str,
    metadata_json: dict[str, Any] | None = None,
) -> AgentMemory:
    return remember(
        session,
        owner_id=owner_id,
        project_id=project_id,
        conversation_id=conversation_id,
        memory_type="short_term",
        content=content,
        importance_score=0.3,
        metadata_json=metadata_json,
        expires_at=datetime.now(UTC) + _SHORT_TERM_TTL,
    )


def remember_analysis(
    session: Session,
    *,
    owner_id: UUID,
    project_id: UUID,
    conversation_id: UUID,
    analysis_run_id: UUID,
    dataset_name: str,
    summary: dict[str, Any],
    commit: bool = True,
) -> AgentMemory | None:
    """Store one deduplicated long-term memory for a completed analysis."""

    existing_rows = session.scalars(
        select(AgentMemory).where(
            AgentMemory.owner_id == owner_id,
            AgentMemory.memory_type == "insight",
        )
    )
    for existing in existing_rows:
        metadata = existing.metadata_json if isinstance(existing.metadata_json, dict) else {}
        if str(metadata.get("analysis_run_id")) == str(analysis_run_id):
            return existing
    observations = summary.get("observations") or []
    headline = summary.get("headline") or "Analysis completed."
    content = f"Dataset {dataset_name}: {headline}"
    if observations:
        content += " " + " ".join(str(item) for item in observations[:4])
    return remember(
        session,
        owner_id=owner_id,
        project_id=project_id,
        conversation_id=conversation_id,
        memory_type="insight",
        content=content,
        importance_score=0.75,
        metadata_json={
            "analysis_run_id": str(analysis_run_id),
            "dataset_name": dataset_name,
            "kind": summary.get("kind"),
        },
        commit=commit,
    )


def score_memory(
    memory: AgentMemory,
    query_tokens: set[str],
    *,
    now: datetime | None = None,
    query_embedding: list[float] | None = None,
) -> float:
    """Score importance, recency, and semantic or lexical relevance."""

    active_now = now or datetime.now(UTC)
    created = memory.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    age_days = max(0.0, (active_now - created).total_seconds() / 86_400)
    recency = max(0.0, 1.0 - min(age_days / 90.0, 1.0))
    if query_embedding is not None and memory.embedding:
        similarity = cosine_similarity(query_embedding, memory.embedding)
    else:
        similarity = 0.0
        if query_tokens:
            content_tokens = _tokens(memory.content)
            if content_tokens:
                similarity = len(query_tokens & content_tokens) / len(query_tokens)
    access = min(memory.access_count / 10.0, 1.0)
    return round(
        0.45 * float(memory.importance_score) + 0.25 * recency + 0.20 * similarity + 0.10 * access,
        4,
    )


def retrieve(
    session: Session,
    *,
    owner_id: UUID,
    project_id: UUID | None,
    query: str,
    limit: int = 5,
) -> list[AgentMemory]:
    """Return the highest-scoring active memories for this owner and project.

    PostgreSQL with pgvector orders candidates by cosine distance before the
    bounded Python rescoring; other dialects rank portable JSON vectors.
    """

    now = datetime.now(UTC)
    statement = select(AgentMemory).where(
        AgentMemory.owner_id == owner_id,
        AgentMemory.memory_type != "short_term",
    )
    if project_id is not None:
        statement = statement.where(AgentMemory.project_id == project_id)
    query_embedding = embed_text(query) if get_settings().memory_embeddings_enabled else None
    if query_embedding is not None and session.get_bind().dialect.name == "postgresql":
        statement = (
            statement.where(AgentMemory.embedding.is_not(None))
            .order_by(AgentMemory.embedding.op("<=>")(query_embedding))
            .limit(max(limit * 5, 20))
        )
    rows = list(session.scalars(statement))
    query_tokens = _tokens(query)
    ranked = sorted(
        (
            (
                score_memory(memory, query_tokens, now=now, query_embedding=query_embedding),
                memory,
            )
            for memory in rows
            if memory.expires_at is None or _as_aware(memory.expires_at) > now
        ),
        key=lambda item: (item[0], item[1].created_at),
        reverse=True,
    )
    selected = [memory for score, memory in ranked[:limit] if score > 0]
    for memory in selected:
        memory.access_count += 1
        memory.last_accessed_at = now
        session.add(memory)
    if selected:
        session.commit()
    return selected


def update_memory(
    session: Session,
    memory: AgentMemory,
    *,
    content: str | None = None,
    importance_score: float | None = None,
    metadata_json: dict[str, Any] | None = None,
    expires_at: datetime | None = None,
) -> AgentMemory:
    if content is not None:
        memory.content = content.strip()[:4000]
        if get_settings().memory_embeddings_enabled:
            memory.embedding = embed_text(memory.content)
    if importance_score is not None:
        memory.importance_score = max(0.0, min(1.0, importance_score))
    if metadata_json is not None:
        memory.metadata_json = metadata_json
    if expires_at is not None:
        memory.expires_at = expires_at
    session.add(memory)
    session.commit()
    session.refresh(memory)
    return memory


def expire(session: Session) -> int:
    """Delete expired temporary memories and return how many were removed."""

    now = datetime.now(UTC)
    rows = list(
        session.scalars(
            select(AgentMemory).where(
                AgentMemory.expires_at.is_not(None),
                AgentMemory.expires_at < now,
            )
        )
    )
    for memory in rows:
        session.delete(memory)
    if rows:
        session.commit()
    return len(rows)


def _as_aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
