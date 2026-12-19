"""Persistence operations for blog documents, sources, and images."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..models import BlogDocument, BlogImage, BlogSource


class BlogDocumentRepository:
    """Owner-scoped article versions with a revision chain."""

    @staticmethod
    def create(
        session: Session,
        *,
        owner_id: UUID,
        project_id: UUID,
        conversation_id: UUID,
        task_id: UUID | None,
        version: int,
        supersedes_id: UUID | None = None,
        brief: dict[str, Any] | None = None,
        status: str = "generating",
    ) -> BlogDocument:
        brief_json = brief or {}
        document = BlogDocument(
            owner_id=owner_id,
            project_id=project_id,
            conversation_id=conversation_id,
            task_id=task_id,
            version=version,
            supersedes_id=supersedes_id,
            status=status,
            brief_json=brief_json,
            title=str(brief_json.get("topic") or "")[:200],
            audience=str(brief_json.get("audience") or "")[:200],
            tone=str(brief_json.get("tone") or "")[:60],
            language=str(brief_json.get("language") or "en")[:10],
            target_word_count=int(brief_json.get("target_word_count") or 1200),
        )
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    @staticmethod
    def get_for_owner(session: Session, document_id: UUID, owner_id: UUID) -> BlogDocument | None:
        return session.scalar(
            select(BlogDocument).where(
                BlogDocument.id == document_id,
                BlogDocument.owner_id == owner_id,
            )
        )

    @staticmethod
    def list_for_conversation(
        session: Session, conversation_id: UUID, owner_id: UUID
    ) -> list[BlogDocument]:
        statement = (
            select(BlogDocument)
            .where(
                BlogDocument.conversation_id == conversation_id,
                BlogDocument.owner_id == owner_id,
            )
            .order_by(desc(BlogDocument.version), BlogDocument.id)
        )
        return list(session.scalars(statement))

    @staticmethod
    def resource_counts(session: Session, document_ids: list[UUID]) -> dict[UUID, tuple[int, int]]:
        """Return ``(source_count, image_count)`` for many documents in two reads."""

        counts: dict[UUID, list[int]] = {document_id: [0, 0] for document_id in document_ids}
        if not counts:
            return {}
        for document_id, total in session.execute(
            select(BlogSource.blog_id, func.count())
            .where(BlogSource.blog_id.in_(document_ids))
            .group_by(BlogSource.blog_id)
        ):
            counts[document_id][0] = int(total)
        for document_id, total in session.execute(
            select(BlogImage.blog_id, func.count())
            .where(BlogImage.blog_id.in_(document_ids))
            .group_by(BlogImage.blog_id)
        ):
            counts[document_id][1] = int(total)
        return {document_id: (values[0], values[1]) for document_id, values in counts.items()}

    @staticmethod
    def get_latest_for_conversation(
        session: Session, conversation_id: UUID, owner_id: UUID
    ) -> BlogDocument | None:
        statement = (
            select(BlogDocument)
            .where(
                BlogDocument.conversation_id == conversation_id,
                BlogDocument.owner_id == owner_id,
            )
            .order_by(desc(BlogDocument.version), BlogDocument.id)
            .limit(1)
        )
        return session.scalar(statement)

    @staticmethod
    def list_ready_slugs(
        session: Session,
        project_id: UUID,
        *,
        exclude_document_id: UUID | None = None,
    ) -> set[str]:
        """Return slugs already published in one project.

        Mirrors the partial unique index ``uq_blog_documents_project_slug_ready``
        so finalize can allocate a collision-free slug before rendering.
        """

        statement = select(BlogDocument.slug).where(
            BlogDocument.project_id == project_id,
            BlogDocument.status == "ready",
            BlogDocument.slug != "",
        )
        if exclude_document_id is not None:
            statement = statement.where(BlogDocument.id != exclude_document_id)
        return set(session.scalars(statement))

    @staticmethod
    def next_version(session: Session, conversation_id: UUID) -> int:
        current = session.scalar(
            select(func.max(BlogDocument.version)).where(
                BlogDocument.conversation_id == conversation_id
            )
        )
        return int(current or 0) + 1

    @staticmethod
    def update_status(
        session: Session,
        document: BlogDocument,
        status: str,
        *,
        task_id: UUID | None = None,
    ) -> BlogDocument:
        document.status = status
        if task_id is not None:
            document.task_id = task_id
        document.updated_at = datetime.now(UTC)
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    @staticmethod
    def attach_task(session: Session, document: BlogDocument, task_id: UUID) -> BlogDocument:
        document.task_id = task_id
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    @staticmethod
    def update_plan(session: Session, document: BlogDocument, plan: dict[str, Any]) -> BlogDocument:
        document.plan_json = plan
        document.outline_json = [
            {
                "id": section.get("id"),
                "heading": section.get("heading"),
                "target_words": section.get("target_words"),
                "requires_image": section.get("requires_image", False),
            }
            for section in plan.get("sections", [])
            if isinstance(section, dict)
        ]
        document.updated_at = datetime.now(UTC)
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    @staticmethod
    def update_draft(
        session: Session,
        document: BlogDocument,
        *,
        title: str,
        markdown: str,
        word_count: int,
        reading_time_minutes: int,
        plan: dict[str, Any] | None = None,
        research: dict[str, Any] | None = None,
    ) -> BlogDocument:
        """Persist a live, partial article without marking the document ready."""

        if document.status == "ready":
            return document
        document.title = title[:200]
        document.content_markdown = markdown
        document.word_count = word_count
        document.reading_time_minutes = reading_time_minutes
        if plan is not None:
            document.plan_json = plan
            document.outline_json = [
                {
                    "id": section.get("id"),
                    "heading": section.get("heading"),
                    "target_words": section.get("target_words"),
                    "requires_image": section.get("requires_image", False),
                }
                for section in plan.get("sections", [])
                if isinstance(section, dict)
            ]
        if research is not None:
            document.research_json = research
        document.updated_at = datetime.now(UTC)
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    @staticmethod
    def complete(
        session: Session,
        document: BlogDocument,
        *,
        title: str,
        slug: str,
        mode: str,
        markdown: str,
        word_count: int,
        reading_time_minutes: int,
        plan: dict[str, Any] | None = None,
        research: dict[str, Any] | None = None,
        seo: dict[str, Any] | None = None,
        quality: dict[str, Any] | None = None,
        warnings: list[str] | None = None,
    ) -> BlogDocument:
        document.status = "ready"
        document.title = title[:200]
        document.slug = slug[:80]
        document.mode = mode
        document.content_markdown = markdown
        document.word_count = word_count
        document.reading_time_minutes = reading_time_minutes
        if plan is not None:
            document.plan_json = plan
        if research is not None:
            document.research_json = research
        if seo is not None:
            document.seo_json = seo
        if quality is not None:
            document.quality_json = quality
        document.warnings_json = warnings or []
        # Any content change invalidates a previously rendered PDF.
        document.pdf_version = int(document.pdf_version or 1) + 1
        document.updated_at = datetime.now(UTC)
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    @staticmethod
    def set_cover(session: Session, document: BlogDocument, image_id: UUID | None) -> BlogDocument:
        document.cover_image_id = image_id
        document.updated_at = datetime.now(UTC)
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    @staticmethod
    def update_pdf(
        session: Session, document: BlogDocument, storage_path: str, pdf_version: int
    ) -> BlogDocument:
        document.pdf_storage_path = storage_path
        document.pdf_version = pdf_version
        document.updated_at = datetime.now(UTC)
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    @staticmethod
    def delete(session: Session, document: BlogDocument) -> None:
        session.delete(document)
        session.commit()


class BlogSourceRepository:
    """Replace the complete citation list for one article version."""

    @staticmethod
    def replace_for_blog(
        session: Session,
        blog_id: UUID,
        sources: list[dict[str, Any]],
    ) -> list[BlogSource]:
        for existing in session.scalars(select(BlogSource).where(BlogSource.blog_id == blog_id)):
            session.delete(existing)
        session.flush()
        rows: list[BlogSource] = []
        for item in sources:
            published_at: date | None = item.get("published_at")
            if isinstance(published_at, str):
                try:
                    published_at = date.fromisoformat(published_at[:10])
                except ValueError:
                    published_at = None
            row = BlogSource(
                blog_id=blog_id,
                source_key=str(item.get("id") or item.get("source_key") or "")[:20],
                url=str(item.get("url") or "")[:2000],
                title=str(item.get("title") or "")[:300],
                domain=str(item.get("domain") or "")[:200],
                snippet=str(item.get("snippet") or "")[:1500],
                published_at=published_at,
                credibility=str(item.get("credibility") or "medium")[:20],
                score=float(item.get("score") or 0.0),
                used_in_sections=list(item.get("used_in_sections") or []),
            )
            session.add(row)
            rows.append(row)
        session.commit()
        for row in rows:
            session.refresh(row)
        return rows

    @staticmethod
    def list_for_blog(session: Session, blog_id: UUID) -> list[BlogSource]:
        statement = (
            select(BlogSource).where(BlogSource.blog_id == blog_id).order_by(BlogSource.source_key)
        )
        return list(session.scalars(statement))


class BlogImageRepository:
    """Generated image rows scoped to an article and owner."""

    @staticmethod
    def create(
        session: Session,
        *,
        blog_id: UUID,
        owner_id: UUID,
        image_id: UUID | None = None,
        role: str,
        section_id: str | None,
        anchor: str | None,
        prompt: str,
        negative_prompt: str | None,
        alt_text: str,
        caption: str,
        provider: str,
        model: str,
        size: str,
        storage_path: str | None,
        width: int | None,
        height: int | None,
        byte_count: int | None,
        status: str = "ready",
        error_code: str | None = None,
    ) -> BlogImage:
        values: dict[str, Any] = {
            "blog_id": blog_id,
            "owner_id": owner_id,
            "role": role,
            "section_id": section_id,
            "anchor": anchor,
            "prompt": prompt,
            "negative_prompt": negative_prompt,
            "alt_text": alt_text[:300],
            "caption": caption[:300],
            "provider": provider,
            "model": model,
            "size": size,
            "storage_path": storage_path,
            "width": width,
            "height": height,
            "bytes": byte_count,
            "status": status,
            "error_code": error_code,
        }
        # Generated media URIs and storage keys carry this id, so the row must
        # keep it too; otherwise the cover FK and signed media URLs break.
        if image_id is not None:
            values["id"] = image_id
        image = BlogImage(**values)
        session.add(image)
        session.commit()
        session.refresh(image)
        return image

    @staticmethod
    def list_for_blog(session: Session, blog_id: UUID) -> list[BlogImage]:
        statement = (
            select(BlogImage)
            .where(BlogImage.blog_id == blog_id)
            .order_by(BlogImage.created_at, BlogImage.id)
        )
        return list(session.scalars(statement))

    @staticmethod
    def get_for_owner(session: Session, image_id: UUID, owner_id: UUID) -> BlogImage | None:
        return session.scalar(
            select(BlogImage).where(
                BlogImage.id == image_id,
                BlogImage.owner_id == owner_id,
            )
        )

    @staticmethod
    def delete_for_blog(session: Session, blog_id: UUID) -> None:
        for image in session.scalars(select(BlogImage).where(BlogImage.blog_id == blog_id)):
            session.delete(image)
        session.commit()
