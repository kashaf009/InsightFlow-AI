"""Tests for the blog-scoped short- and long-term memory adapter."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from app.blog.memory import (
    SURFACE,
    blog_long_term,
    blog_short_term,
    refresh_blog_summary,
    remember_blog_pattern,
    remember_blog_preference,
)
from app.config.settings import Settings
from app.db.base import Base
from app.db.models import AgentMemory, Conversation, Project
from app.db.repositories.conversations import ConversationRepository
from app.db.repositories.messages import MessageRepository
from app.services.memory import remember
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

OWNER_A = UUID("11111111-1111-4111-8111-111111111111")
OWNER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PROJECT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
CONVERSATION_A = UUID("c0c0c0c0-0000-4000-8000-000000000001")
DOCUMENT_A = UUID("d0d0d0d0-0000-4000-8000-000000000001")


@pytest.fixture()
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as seed:
        seed.add_all(
            [
                Project(id=PROJECT_A, owner_id=OWNER_A, name="Blog project"),
                Project(id=PROJECT_B, owner_id=OWNER_B, name="Other project"),
                Conversation(
                    id=CONVERSATION_A,
                    project_id=PROJECT_A,
                    owner_id=OWNER_A,
                    title="Blog session",
                    surface="blog",
                ),
            ]
        )
        seed.commit()
    with Session(engine) as active:
        yield active


def _conversation(session: Session) -> Conversation:
    conversation = session.get(Conversation, CONVERSATION_A)
    assert conversation is not None
    return conversation


def _disable_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(_env_file=None, memory_embeddings_enabled=False)
    monkeypatch.setattr("app.blog.memory.get_settings", lambda: settings)


def _preference(
    session: Session,
    content: str,
    *,
    owner_id: UUID = OWNER_A,
    project_id: UUID = PROJECT_A,
) -> AgentMemory:
    return remember_blog_preference(
        session,
        owner_id=owner_id,
        project_id=project_id,
        conversation_id=CONVERSATION_A,
        content=content,
    )


def test_blog_short_term_carries_summary_messages_and_blog_metadata(session: Session) -> None:
    conversation = _conversation(session)
    ConversationRepository.update_metadata(
        session,
        conversation,
        {
            "summary": "Earlier blog work.",
            "uploads": [{"id": "upload-1"}],
            "blog": {"last_title": "Prior draft", "last_version": 2},
            "last_analysis": {"headline": "Unrelated analysis"},
        },
    )
    first = MessageRepository.create(session, conversation.id, "user", "First blog question")
    first.created_at = datetime(2026, 1, 1, 0, 0, 0)
    second = MessageRepository.create(session, conversation.id, "assistant", "First blog answer")
    second.created_at = datetime(2026, 1, 1, 0, 0, 1)
    session.add_all([first, second])
    session.commit()

    context = blog_short_term(session, conversation, limit=1)

    assert context["surface"] == SURFACE
    assert context["summary"] == "Earlier blog work."
    assert context["messages"] == [{"role": "assistant", "content": "First blog answer"}]
    assert context["uploads"] == [{"id": "upload-1"}]
    assert context["blog"] == {"last_title": "Prior draft", "last_version": 2}


def test_long_term_is_isolated_to_blog_surface(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _disable_embeddings(monkeypatch)
    blog = _preference(session, "Prefers a direct, practical tone.")
    remember(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Analysis insight about revenue.",
    )
    remember(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="preference",
        content="Chat preference about revenue.",
        metadata_json={"surface": "chat"},
    )
    remember(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="short_term",
        content="Temporary blog note about revenue.",
        metadata_json={"surface": SURFACE},
    )

    results = blog_long_term(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        query="practical tone revenue",
    )

    assert [result["id"] for result in results] == [str(blog.id)]
    assert results[0]["memory_type"] == "preference"
    assert results[0]["metadata"]["surface"] == SURFACE


def test_long_term_is_owner_and_project_scoped(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _disable_embeddings(monkeypatch)
    mine = _preference(session, "Prefers a direct tone.")
    _preference(session, "Prefers a direct tone.", owner_id=OWNER_B, project_id=PROJECT_B)

    own_results = blog_long_term(
        session, owner_id=OWNER_A, project_id=PROJECT_A, query="direct tone"
    )
    other_results = blog_long_term(
        session, owner_id=OWNER_B, project_id=PROJECT_B, query="direct tone"
    )

    assert [result["id"] for result in own_results] == [str(mine.id)]
    assert len(other_results) == 1
    assert other_results[0]["id"] != str(mine.id)


def test_long_term_orders_by_relevance_and_records_access(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _disable_embeddings(monkeypatch)
    relevant = remember_blog_pattern(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        content="Revenue operations dashboards improve forecasting.",
    )
    remember_blog_preference(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        content="Inventory policy favors weekly reviews.",
    )

    results = blog_long_term(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        query="revenue forecasting",
        limit=1,
    )

    assert [result["id"] for result in results] == [str(relevant.id)]
    session.expire_all()
    refreshed = session.get(AgentMemory, relevant.id)
    assert refreshed is not None
    assert refreshed.access_count == 1
    assert refreshed.last_accessed_at is not None


def test_long_term_skips_expired_memories(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _disable_embeddings(monkeypatch)
    remember(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Expired blog insight.",
        metadata_json={"surface": SURFACE},
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )

    assert (
        blog_long_term(session, owner_id=OWNER_A, project_id=PROJECT_A, query="expired insight")
        == []
    )


def test_long_term_returns_nothing_for_a_blank_query(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _disable_embeddings(monkeypatch)
    _preference(session, "Prefers a direct tone.")

    assert blog_long_term(session, owner_id=OWNER_A, project_id=PROJECT_A, query="   ") == []


def test_preference_and_pattern_store_their_type_and_score(session: Session) -> None:
    preference = _preference(session, "Prefers a direct, practical tone.")
    pattern = remember_blog_pattern(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        content="Publishes about revenue data quality.",
    )

    assert preference.memory_type == "preference"
    assert preference.importance_score == 0.75
    assert preference.metadata_json == {"surface": SURFACE, "kind": "preference"}
    assert pattern.memory_type == "pattern"
    assert pattern.importance_score == 0.65
    assert pattern.metadata_json == {"surface": SURFACE, "kind": "pattern"}


def test_preference_deduplicates_normalized_content_within_seven_days(session: Session) -> None:
    first = _preference(session, "  Prefer   a direct, practical tone. ")
    second = _preference(session, "prefer a direct, practical tone.")

    assert second.id == first.id
    assert first.content == "Prefer a direct, practical tone."
    assert len(list(session.scalars(select(AgentMemory)))) == 1


def test_preference_dedupe_window_expires(session: Session) -> None:
    first = _preference(session, "Avoid hype and game-changer language.")
    first.created_at = datetime.now(UTC) - timedelta(days=8)
    session.add(first)
    session.commit()

    second = _preference(session, "Avoid hype and game-changer language.")

    assert second.id != first.id
    assert len(list(session.scalars(select(AgentMemory)))) == 2


def test_preference_dedupe_is_scoped_by_type(session: Session) -> None:
    preference = _preference(session, "Avoid hype.")
    pattern = remember_blog_pattern(
        session,
        owner_id=OWNER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        content="Avoid hype.",
    )

    assert pattern.id != preference.id


def test_blank_preference_is_rejected(session: Session) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        _preference(session, "   ")


def test_refresh_blog_summary_preserves_non_blog_metadata(session: Session) -> None:
    conversation = _conversation(session)
    ConversationRepository.update_metadata(
        session,
        conversation,
        {
            "uploads": [{"id": "upload-1"}],
            "last_analysis": {"headline": "Unrelated analysis"},
            "pending_action": {"kind": "none"},
            "custom": {"keep": True},
        },
    )
    MessageRepository.create(session, conversation.id, "user", "Draft a governance piece")
    MessageRepository.create(session, conversation.id, "assistant", "Here is the outline")

    summary = refresh_blog_summary(
        session,
        conversation,
        document_id=DOCUMENT_A,
        title="A governance piece",
        mode="research",
        version=2,
    )

    session.expire_all()
    refreshed = _conversation(session)
    metadata = refreshed.metadata_json
    assert summary == metadata["summary"]
    assert "Draft a governance piece" in summary
    assert metadata["uploads"] == [{"id": "upload-1"}]
    assert metadata["last_analysis"] == {"headline": "Unrelated analysis"}
    assert metadata["pending_action"] == {"kind": "none"}
    assert metadata["custom"] == {"keep": True}
    assert metadata["surface"] == SURFACE
    assert metadata["blog"]["last_document_id"] == str(DOCUMENT_A)
    assert metadata["blog"]["last_title"] == "A governance piece"
    assert metadata["blog"]["last_mode"] == "research"
    assert metadata["blog"]["last_version"] == 2
    assert metadata["blog"]["updated_at"]


def test_refresh_blog_summary_keeps_previous_blog_values_when_omitted(session: Session) -> None:
    conversation = _conversation(session)
    MessageRepository.create(session, conversation.id, "user", "First topic")
    refresh_blog_summary(
        session,
        conversation,
        document_id=DOCUMENT_A,
        title="First title",
        mode="research",
        version=1,
    )

    refresh_blog_summary(
        session,
        conversation,
        document_id=None,
        title=None,
        mode=None,
        version=None,
    )

    session.expire_all()
    blog = _conversation(session).metadata_json["blog"]
    assert blog["last_document_id"] == str(DOCUMENT_A)
    assert blog["last_title"] == "First title"
    assert blog["last_mode"] == "research"
    assert blog["last_version"] == 1
