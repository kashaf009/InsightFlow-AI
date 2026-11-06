"""Tests for short-term and long-term agent memory."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from app.db.base import Base
from app.db.models import AgentMemory, Conversation, Project
from app.db.repositories.messages import MessageRepository
from app.services.memory import (
    expire,
    refresh_short_term_summary,
    remember,
    remember_analysis,
    remember_short_term,
    retrieve,
    score_memory,
    short_term_context,
    summarize_messages,
    update_memory,
)
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
CONVERSATION_A = UUID("c0c0c0c0-0000-4000-8000-000000000001")


@pytest.fixture
def memory_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add(Project(id=PROJECT_A, owner_id=USER_A, name="My workspace"))
    session.add(
        Conversation(
            id=CONVERSATION_A,
            project_id=PROJECT_A,
            owner_id=USER_A,
            title="New analysis",
        )
    )
    session.commit()
    yield session
    session.close()
    engine.dispose()


def test_summarize_messages_is_deterministic_and_bounded(memory_session: Session) -> None:
    messages = [
        MessageRepository.create(memory_session, CONVERSATION_A, "user", "Analyze revenue"),
        MessageRepository.create(memory_session, CONVERSATION_A, "assistant", "Revenue is 865.50"),
        MessageRepository.create(memory_session, CONVERSATION_A, "user", "Analyze revenue"),
    ]

    summary = summarize_messages(messages)

    assert "User asked: Analyze revenue" in summary
    assert "Assistant reported: Revenue is 865.50" in summary
    assert summary.count("Analyze revenue") == 1
    assert len(summary) <= 1200


def test_refresh_short_term_summary_stores_metadata(memory_session: Session) -> None:
    conversation = memory_session.get(Conversation, CONVERSATION_A)
    assert conversation is not None
    MessageRepository.create(memory_session, CONVERSATION_A, "user", "Show the trend")
    MessageRepository.create(memory_session, CONVERSATION_A, "assistant", "The trend rose")

    summary = refresh_short_term_summary(memory_session, conversation)

    memory_session.expire_all()
    refreshed = memory_session.get(Conversation, CONVERSATION_A)
    assert refreshed is not None
    assert summary == refreshed.metadata_json["summary"]
    assert refreshed.metadata_json["summary_message_count"] == 2
    assert "Show the trend" in summary


def test_short_term_context_returns_the_bounded_window(memory_session: Session) -> None:
    conversation = memory_session.get(Conversation, CONVERSATION_A)
    assert conversation is not None
    first = MessageRepository.create(memory_session, CONVERSATION_A, "user", "First question")
    first.created_at = datetime(2026, 1, 1, 0, 0, 0)
    second = MessageRepository.create(memory_session, CONVERSATION_A, "assistant", "First answer")
    second.created_at = datetime(2026, 1, 1, 0, 0, 1)
    memory_session.add_all([first, second])
    memory_session.commit()
    refresh_short_term_summary(memory_session, conversation)

    context = short_term_context(memory_session, conversation, limit=1)

    assert context["summary"]
    assert context["messages"] == [{"role": "assistant", "content": "First answer"}]
    assert context["uploads"] == []
    assert context["pending_action"] is None


def test_remember_clamps_score_and_trims_content(memory_session: Session) -> None:
    memory = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="preference",
        content="  Prefer monthly granularity.  ",
        importance_score=4.0,
    )

    assert memory.content == "Prefer monthly granularity."
    assert memory.importance_score == 1.0


def test_remember_analysis_deduplicates_by_run(memory_session: Session) -> None:
    run_id = UUID("b1111111-1111-4111-8111-111111111111")
    summary = {
        "kind": "tabular",
        "headline": "Revenue grew.",
        "observations": ["Revenue grew 18%."],
    }

    first = remember_analysis(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        analysis_run_id=run_id,
        dataset_name="Sales data",
        summary=summary,
    )
    second = remember_analysis(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        analysis_run_id=run_id,
        dataset_name="Sales data",
        summary=summary,
    )

    assert first is not None
    assert second is not None
    assert first.id == second.id
    rows = list(memory_session.scalars(select(AgentMemory).where(AgentMemory.owner_id == USER_A)))
    assert len(rows) == 1
    assert rows[0].memory_type == "insight"


def test_retrieve_ranks_by_relevance_and_records_access(memory_session: Session) -> None:
    revenue = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Revenue increased in the northern region.",
        importance_score=0.9,
    )
    remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Inventory is low for product A.",
        importance_score=0.2,
    )

    results = retrieve(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        query="revenue north",
        limit=1,
    )

    assert [memory.id for memory in results] == [revenue.id]
    memory_session.expire_all()
    refreshed = memory_session.get(AgentMemory, revenue.id)
    assert refreshed is not None
    assert refreshed.access_count == 1
    assert refreshed.last_accessed_at is not None


def test_retrieve_excludes_short_term_and_expired_memories(memory_session: Session) -> None:
    remember_short_term(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        content="Temporary revenue note.",
    )
    remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Expired revenue note.",
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )
    active = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Active revenue note.",
    )

    results = retrieve(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        query="revenue",
    )

    assert [memory.id for memory in results] == [active.id]


def test_retrieve_is_owner_scoped(memory_session: Session) -> None:
    remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Owner A revenue note.",
    )

    results = retrieve(
        memory_session,
        owner_id=USER_B,
        project_id=PROJECT_A,
        query="revenue",
    )

    assert results == []


def test_update_memory_changes_content_and_score(memory_session: Session) -> None:
    memory = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="preference",
        content="Use weekly data.",
        importance_score=0.4,
    )

    updated = update_memory(
        memory_session,
        memory,
        content="Use monthly data.",
        importance_score=0.8,
    )

    assert updated.content == "Use monthly data."
    assert updated.importance_score == 0.8


def test_expire_removes_only_expired_memories(memory_session: Session) -> None:
    expired = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="short_term",
        content="Old note.",
        expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    kept = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Kept note.",
    )

    removed = expire(memory_session)

    assert removed == 1
    remaining = list(
        memory_session.scalars(select(AgentMemory).where(AgentMemory.owner_id == USER_A))
    )
    assert [memory.id for memory in remaining] == [kept.id]
    assert memory_session.get(AgentMemory, expired.id) is None


def test_score_memory_rewards_overlap_and_importance(memory_session: Session) -> None:
    strong = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Revenue grew in the north.",
        importance_score=0.9,
    )
    weak = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Inventory is low.",
        importance_score=0.1,
    )

    strong_score = score_memory(strong, {"revenue", "north"})
    weak_score = score_memory(weak, {"revenue", "north"})

    assert strong_score > weak_score
    assert 0 <= weak_score <= 1
    assert 0 <= strong_score <= 1


def test_retrieve_finds_memory_across_conversations_for_same_owner(
    memory_session: Session,
) -> None:
    """Scenario 7: durable memory from conversation A is retrievable in B."""
    conversation_b = UUID("c0c0c0c0-0000-4000-8000-000000000002")
    memory_session.add(
        Conversation(
            id=conversation_b,
            project_id=PROJECT_A,
            owner_id=USER_A,
            title="Follow-up analysis",
        )
    )
    memory_session.commit()

    stored = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Q1 revenue grew 18% in the northern region.",
        importance_score=0.9,
    )

    results = retrieve(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        query="northern region revenue growth",
        limit=3,
    )

    assert [memory.id for memory in results] == [stored.id]
    assert results[0].conversation_id == CONVERSATION_A


def test_retrieve_cross_conversation_is_owner_isolated(memory_session: Session) -> None:
    conversation_b = UUID("c0c0c0c0-0000-4000-8000-000000000003")
    memory_session.add(
        Conversation(
            id=conversation_b,
            project_id=PROJECT_A,
            owner_id=USER_B,
            title="Other user",
        )
    )
    memory_session.commit()

    remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Confidential revenue insight for owner A.",
        importance_score=0.9,
    )

    results = retrieve(
        memory_session,
        owner_id=USER_B,
        project_id=PROJECT_A,
        query="revenue insight",
    )

    assert results == []
