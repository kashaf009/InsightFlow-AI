"""Embedding-backed long-term memory tests (pgvector type + hashing embedder)."""

from __future__ import annotations

from uuid import UUID

import pytest
from app.db.base import Base
from app.db.models import Conversation, Project
from app.db.types import MEMORY_EMBEDDING_DIMENSIONS, VectorType
from app.services.memory import (
    cosine_similarity,
    embed_text,
    remember,
    retrieve,
    score_memory,
    update_memory,
)
from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from tests.test_memory_service import CONVERSATION_A, PROJECT_A, USER_A

USER_B = UUID("22222222-2222-4222-8222-222222222222")


@pytest.fixture
def memory_session() -> Session:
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


def test_embed_text_is_deterministic_and_normalized() -> None:
    vector = embed_text("Revenue grew in the north region")

    assert len(vector) == MEMORY_EMBEDDING_DIMENSIONS
    assert sum(component * component for component in vector) == pytest.approx(1.0)
    assert embed_text("Revenue grew in the north region") == vector


def test_embed_text_returns_zero_vector_for_blank_text() -> None:
    assert embed_text("   ") == [0.0] * MEMORY_EMBEDDING_DIMENSIONS


def test_cosine_similarity_handles_empty_and_mismatched_vectors() -> None:
    assert cosine_similarity(None, [0.0] * MEMORY_EMBEDDING_DIMENSIONS) == 0.0
    assert (
        cosine_similarity([0.0] * MEMORY_EMBEDDING_DIMENSIONS, [0.0] * MEMORY_EMBEDDING_DIMENSIONS)
        == 0.0
    )
    assert cosine_similarity([0.0] * 3, [0.0] * 3) == 0.0


def test_vector_type_uses_json_on_sqlite_and_vector_on_postgres() -> None:
    assert str(VectorType().compile(dialect=sqlite.dialect())) == "JSON"
    assert "vector(384)" in str(VectorType().compile(dialect=postgresql.dialect())).lower()


def test_remember_stores_an_embedding(memory_session: Session) -> None:
    memory = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Revenue grew in the north region.",
        importance_score=0.8,
    )

    assert memory.embedding is not None
    assert len(memory.embedding) == MEMORY_EMBEDDING_DIMENSIONS
    assert sum(component * component for component in memory.embedding) == pytest.approx(1.0)


def test_score_memory_prefers_semantic_similarity_over_lexical(memory_session: Session) -> None:
    strong = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Revenue grew strongly in the north region.",
        importance_score=0.9,
    )
    weak = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Churn increased in the western region.",
        importance_score=0.9,
    )
    query_embedding = embed_text("north revenue growth")
    tokens = {"north", "revenue", "growth"}

    assert score_memory(strong, tokens, query_embedding=query_embedding) > score_memory(
        weak, tokens, query_embedding=query_embedding
    )
    # Without an embedding the lexical fallback still separates the two facts.
    assert score_memory(strong, tokens) > score_memory(weak, tokens)


def test_retrieve_returns_scored_memories_for_the_query(memory_session: Session) -> None:
    related = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Revenue grew strongly in the north region.",
        importance_score=0.8,
    )
    retrieve(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        query="north revenue growth",
        limit=2,
    )

    results = retrieve(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        query="north revenue growth",
        limit=2,
    )

    assert related.id in [memory.id for memory in results]


def test_update_memory_recomputes_the_embedding(memory_session: Session) -> None:
    memory = remember(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Revenue grew in the north region.",
        importance_score=0.8,
    )
    before = list(memory.embedding or [])

    updated = update_memory(
        memory_session,
        memory,
        content="Revenue grew in the southern region.",
        importance_score=0.8,
    )

    assert updated.content == "Revenue grew in the southern region."
    assert updated.embedding is not None
    assert list(updated.embedding) != before
    assert sum(component * component for component in updated.embedding) == pytest.approx(1.0)


def test_retrieve_is_owner_scoped_without_embeddings(memory_session: Session) -> None:
    remember(
        memory_session,
        owner_id=USER_B,
        project_id=PROJECT_A,
        conversation_id=CONVERSATION_A,
        memory_type="insight",
        content="Revenue grew in the north region.",
        importance_score=0.8,
    )

    results = retrieve(
        memory_session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        query="revenue",
        limit=3,
    )

    assert results == []
