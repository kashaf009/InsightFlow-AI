"""Tests for the shared PDF cache warm-up and one-off backfill path.

Everything uses in-memory SQLite and a fake private object store; no network,
real database, or credentials are involved.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from app.blog import pdf_cache
from app.core.errors import StorageWriteError
from app.db.base import Base
from app.db.models import BlogDocument, Project
from app.db.repositories.blog import BlogDocumentRepository
from app.db.repositories.conversations import ConversationRepository
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

OWNER = UUID("11111111-1111-4111-8111-111111111111")


class FakeStorage:
    """Minimal private object store with the adapter's error contract."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        if key not in self.objects:
            raise StorageWriteError()
        return self.objects[key]


@pytest.fixture()
def session() -> Any:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as seed:
        project = Project(owner_id=OWNER, name="Blog project")
        seed.add(project)
        seed.commit()
        project_id = project.id
        seed.expunge(project)
    with Session(engine) as active:
        active.info["project_id"] = project_id
        yield active


def _document(
    session: Session,
    *,
    status: str = "ready",
    pdf_storage_path: str | None = None,
    pdf_version: int = 1,
    version: int = 1,
) -> BlogDocument:
    conversation = ConversationRepository.create(
        session,
        session.info["project_id"],
        OWNER,
        title="Blog session",
        surface="blog",
    )
    document = BlogDocumentRepository.create(
        session,
        owner_id=OWNER,
        project_id=session.info["project_id"],
        conversation_id=conversation.id,
        task_id=None,
        version=version,
        brief={"topic": "Data quality for revenue teams"},
    )
    document.status = status
    document.title = "Data quality for revenue teams"
    document.slug = "data-quality-for-revenue-teams"
    document.mode = "direct"
    document.content_markdown = "# Data quality\n\nTrustworthy records improve forecasting.\n"
    document.word_count = 8
    document.reading_time_minutes = 1
    document.pdf_storage_path = pdf_storage_path
    document.pdf_version = pdf_version
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def test_backfill_is_dry_run_then_warms_only_stale_ready_articles(
    session: Session,
) -> None:
    missing = _document(session)
    stale = _document(
        session,
        pdf_storage_path="blog/owner/old/article-v1.pdf",
        pdf_version=0,
        version=2,
    )
    warm = _document(
        session,
        pdf_storage_path="blog/owner/current/article-v2.pdf",
        pdf_version=2,
        version=2,
    )
    draft = _document(session, status="generating")
    storage = FakeStorage()

    preview = pdf_cache.backfill(session, storage, limit=10)

    assert set(preview.candidates) == {missing.id, stale.id}
    assert preview.warmed == 0
    assert preview.failed == 0
    assert preview.applied is False
    assert storage.objects == {}

    report = pdf_cache.backfill(session, storage, limit=10, apply=True)

    assert report.candidates == preview.candidates
    assert report.warmed == 2
    assert report.failed == 0
    assert report.applied is True
    session.expire_all()
    for document_id in (missing.id, stale.id):
        refreshed = session.get(BlogDocument, document_id)
        assert refreshed is not None
        assert pdf_cache.cached_bytes(storage, refreshed) is not None
    assert warm.id not in report.candidates
    assert draft.id not in report.candidates


def test_backfill_counts_each_failure_without_stopping(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _document(session)
    second = _document(session)
    seen: list[UUID] = []

    def fake_warm(_session: Session, _storage: Any, document: BlogDocument) -> bool:
        seen.append(document.id)
        return document.id != first.id

    monkeypatch.setattr(pdf_cache, "warm", fake_warm)

    report = pdf_cache.backfill(session, FakeStorage(), apply=True)

    assert set(seen) == {first.id, second.id}
    assert report.warmed == 1
    assert report.failed == 1


def test_storage_key_is_version_scoped_and_filename_is_safe() -> None:
    document = _document_sessionless()

    assert pdf_cache.storage_key(document) == (
        f"blog/{document.owner_id}/{document.id}/article-v{document.version}.pdf"
    )
    assert pdf_cache.filename(document) == "data-quality-for-revenue-teams.pdf"


def _document_sessionless() -> BlogDocument:
    return BlogDocument(
        id=uuid4(),
        owner_id=OWNER,
        project_id=uuid4(),
        conversation_id=uuid4(),
        version=3,
        status="ready",
        title="Data Quality!",
        slug="data-quality-for-revenue-teams",
        mode="direct",
        content_markdown="# Test",
    )
