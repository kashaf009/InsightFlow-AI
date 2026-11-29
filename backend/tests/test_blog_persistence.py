"""Persistence tests for blog documents, sources, images, and surfaces."""

from __future__ import annotations

from datetime import date
from uuid import UUID

import pytest
from app.db.base import Base
from app.db.models import Conversation, Project
from app.db.repositories.blog import (
    BlogDocumentRepository,
    BlogImageRepository,
    BlogSourceRepository,
)
from app.db.repositories.conversations import ConversationRepository
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

OWNER = UUID("11111111-1111-4111-8111-111111111111")
OTHER_OWNER = UUID("22222222-2222-4222-8222-222222222222")


@pytest.fixture()
def session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    project = Project(owner_id=OWNER, name="Blog project")
    with Session(engine) as seed:
        seed.add(project)
        seed.commit()
        project_id = project.id
        seed.expunge(project)
    with Session(engine) as active:
        active.info["project_id"] = project_id
        yield active


def _project_id(session: Session) -> UUID:
    value = session.info["project_id"]
    assert isinstance(value, UUID)
    return value


def _conversation(session: Session, *, surface: str = "blog") -> Conversation:
    return ConversationRepository.create(
        session,
        _project_id(session),
        OWNER,
        title="Blog session",
        surface=surface,
    )


def test_update_draft_keeps_a_partial_article_unpublished(session: Session) -> None:
    conversation = _conversation(session)
    document = BlogDocumentRepository.create(
        session,
        owner_id=OWNER,
        project_id=_project_id(session),
        conversation_id=conversation.id,
        task_id=None,
        version=1,
        brief={"topic": "Live draft"},
    )

    updated = BlogDocumentRepository.update_draft(
        session,
        document,
        title="Live draft",
        markdown="# Live draft\n\n## Introduction\n\n_This section is being written…_\n",
        word_count=9,
        reading_time_minutes=1,
        plan={
            "title": "Live draft",
            "sections": [
                {"id": "introduction", "heading": "Introduction", "target_words": 100},
            ],
        },
    )

    assert updated.status == "generating"
    assert updated.pdf_version == 1
    assert updated.word_count == 9
    assert [row["id"] for row in updated.outline_json] == ["introduction"]

    BlogDocumentRepository.complete(
        session,
        document,
        title="Live draft",
        slug="live-draft",
        mode="direct",
        markdown="# Live draft\n\n## Introduction\n\nA finished introduction.\n",
        word_count=7,
        reading_time_minutes=1,
    )
    ready_markdown = document.content_markdown
    BlogDocumentRepository.update_draft(
        session,
        document,
        title="Overwritten",
        markdown="# Overwritten\n",
        word_count=1,
        reading_time_minutes=1,
    )

    assert document.status == "ready"
    assert document.title == "Live draft"
    assert document.content_markdown == ready_markdown


def test_conversation_surfaces_keep_blog_and_chat_apart(session: Session) -> None:
    chat = _conversation(session, surface="chat")
    blog = _conversation(session, surface="blog")

    chat_rows = ConversationRepository.list_for_owner(
        session, _project_id(session), OWNER, surface="chat"
    )
    blog_rows = ConversationRepository.list_for_owner(
        session, _project_id(session), OWNER, surface="blog"
    )

    assert [row.id for row in chat_rows] == [chat.id]
    assert [row.id for row in blog_rows] == [blog.id]
    assert ConversationRepository.get_for_owner(session, blog.id, OWNER, surface="chat") is None
    assert ConversationRepository.get_for_owner(session, blog.id, OWNER, surface="blog") is not None
    assert ConversationRepository.get_for_owner(session, blog.id, OTHER_OWNER) is None


def test_document_versions_sources_images_and_pdf_state(session: Session) -> None:
    conversation = _conversation(session)

    first = BlogDocumentRepository.create(
        session,
        owner_id=OWNER,
        project_id=_project_id(session),
        conversation_id=conversation.id,
        task_id=None,
        version=BlogDocumentRepository.next_version(session, conversation.id),
        brief={
            "topic": "How AI changes analytics",
            "audience": "data leaders",
            "tone": "analytical",
            "language": "en",
            "target_word_count": 900,
        },
    )
    assert first.version == 1
    assert first.status == "generating"
    assert first.title == "How AI changes analytics"
    assert first.target_word_count == 900

    BlogDocumentRepository.update_plan(
        session,
        first,
        {
            "title": "How AI changes analytics",
            "sections": [
                {"id": "intro", "heading": "Intro", "target_words": 150},
                {"id": "body", "heading": "Body", "target_words": 600, "requires_image": True},
            ],
        },
    )
    assert [row["id"] for row in first.outline_json] == ["intro", "body"]

    second = BlogDocumentRepository.create(
        session,
        owner_id=OWNER,
        project_id=_project_id(session),
        conversation_id=conversation.id,
        task_id=None,
        version=BlogDocumentRepository.next_version(session, conversation.id),
        supersedes_id=first.id,
    )
    assert second.version == 2
    assert second.supersedes_id == first.id
    assert (
        BlogDocumentRepository.get_latest_for_conversation(session, conversation.id, OWNER)
        == second
    )
    assert [
        row.version
        for row in BlogDocumentRepository.list_for_conversation(session, conversation.id, OWNER)
    ] == [2, 1]

    sources = BlogSourceRepository.replace_for_blog(
        session,
        first.id,
        [
            {
                "id": "S1",
                "url": "https://example.com/report",
                "title": "Example report",
                "snippet": "A concise finding.",
                "published_at": "2026-01-20",
                "credibility": "high",
                "score": 0.82,
                "used_in_sections": ["intro"],
            }
        ],
    )
    assert len(sources) == 1
    assert sources[0].published_at == date(2026, 1, 20)
    assert sources[0].used_in_sections == ["intro"]

    # Replacing is idempotent and owns the full citation list for the version.
    replaced = BlogSourceRepository.replace_for_blog(
        session, first.id, [{"id": "S2", "url": "https://example.org/a"}]
    )
    assert [row.source_key for row in replaced] == ["S2"]
    assert [row.source_key for row in BlogSourceRepository.list_for_blog(session, first.id)] == [
        "S2"
    ]

    generated_image_id = UUID("33333333-3333-4333-8333-333333333333")
    image = BlogImageRepository.create(
        session,
        blog_id=first.id,
        owner_id=OWNER,
        image_id=generated_image_id,
        role="cover",
        section_id=None,
        anchor=None,
        prompt="Editorial cover about analytics",
        negative_prompt=None,
        alt_text="Analytics cover",
        caption="Cover",
        provider="euri",
        model="euri-image-fast",
        size="1024x1024",
        storage_path="blog/first/cover.png",
        width=1024,
        height=1024,
        byte_count=2048,
    )
    assert image.id == generated_image_id
    assert BlogImageRepository.get_for_owner(session, image.id, OWNER) == image
    assert BlogImageRepository.get_for_owner(session, image.id, OTHER_OWNER) is None
    assert BlogImageRepository.list_for_blog(session, first.id) == [image]

    BlogDocumentRepository.set_cover(session, first, image.id)
    assert first.cover_image_id == image.id

    BlogDocumentRepository.complete(
        session,
        first,
        title="How AI changes analytics",
        slug="how-ai-changes-analytics",
        mode="research",
        markdown="# How AI changes analytics\n\nA body with enough words to count.",
        word_count=10,
        reading_time_minutes=1,
        seo={"slug": "how-ai-changes-analytics"},
        quality={"passed": True},
        warnings=["One source was low credibility."],
    )
    assert first.status == "ready"
    assert first.pdf_version == 2
    assert first.warnings_json == ["One source was low credibility."]

    BlogDocumentRepository.update_pdf(session, first, "blog/first/article.pdf", 3)
    assert first.pdf_storage_path == "blog/first/article.pdf"
    assert first.pdf_version == 3

    BlogDocumentRepository.delete(session, second)
    assert BlogDocumentRepository.list_for_conversation(session, conversation.id, OWNER) == [first]
