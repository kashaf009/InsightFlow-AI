"""Finalize node: assemble the article, persist it, and refresh blog memory.

This is the last node in the graph. It renders the required article template,
including one table of contents and one references section when research
produced sources; builds the validated :class:`FinalBlog` record; persists the
document, sources, and images through owner-scoped repositories; and refreshes
the blog conversation's short- and long-term memory.

Persistence is best-effort: a missing session, invalid ids, or a database error
records a warning and still returns the finished article so the user can preview
and download it.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from ...db.repositories.blog import (
    BlogDocumentRepository,
    BlogImageRepository,
    BlogSourceRepository,
)
from ...db.repositories.conversations import ConversationRepository
from .. import article_template
from ..memory import refresh_blog_summary, remember_blog_preference
from ..schemas import (
    BlogBrief,
    BlogPlan,
    FinalBlog,
    GeneratedImage,
    ImagePlan,
    MergedDraft,
    ResearchBundle,
    SeoMetadata,
    TocEntry,
    normalize_slug,
)
from ..state import BlogGraphState
from . import BlogNode, BlogRuntime, Thought
from .images import select_cover_image

logger = logging.getLogger(__name__)

FINALIZE_NOT_PERSISTED = "finalize_not_persisted"
ARTICLE_SEQUENCE_INCOMPLETE = "article_sequence_incomplete"
_TOC_HEADING = "Table of Contents"
_REFERENCES_HEADING = "References"
_H2 = re.compile(r"^\s{0,3}##\s+(.+?)\s*$", re.MULTILINE)
_MAX_SLUG_LENGTH = 80
_SLUG_CONFLICT_ATTEMPTS = 5


class _SlugConflict(Exception):
    """Another writer claimed this slug; finalize retries with the next one."""


def build_finalize_node(runtime: BlogRuntime) -> BlogNode:
    """Return the finalize node bound to one run's runtime."""

    def finalize_node(state: BlogGraphState) -> dict[str, Any]:
        runtime.trace.emit(
            Thought(node="finalize", status="running", message="Finalizing the article.")
        )
        merged = _merged(state)
        plan = _plan(state)
        brief = _brief(state)
        research = _research(state)
        seo = _seo(state)
        quality = state.get("quality") if isinstance(state.get("quality"), dict) else None
        image_plan = _image_plan(state)
        images = _images(state)
        mode = str(state.get("mode") or "direct")
        generated_at = datetime.now(UTC)

        expected = planned_body_headings(plan, merged.markdown)
        base_warnings = list(state.get("warnings") or [])
        cover = select_cover_image(images)
        base_seo = seo or SeoMetadata()
        base_slug = base_seo.slug if seo is not None else (plan.slug if plan else "untitled")
        document_id = _uuid(state.get("document_id"))

        final: FinalBlog | None = None
        toc: list[TocEntry] = []
        sequence_issues: list[str] = []
        persistence_warnings: list[str] = [FINALIZE_NOT_PERSISTED]
        for _attempt in range(_SLUG_CONFLICT_ATTEMPTS):
            slug = _available_slug(runtime.session, state, base_slug, document_id)
            render_seo = base_seo.model_copy(update={"slug": slug})
            markdown, toc = assemble_markdown(
                merged.markdown,
                plan,
                research,
                brief=brief,
                seo=render_seo,
                images=images,
                generated_at=generated_at,
            )
            sequence_issues = article_sequence_issues(markdown, expected)
            warnings = list(base_warnings)
            if sequence_issues:
                warnings.append(ARTICLE_SEQUENCE_INCOMPLETE)
            cited_sources = article_template.resolve_cited_sources(merged.markdown, research)
            final = FinalBlog(
                title=(plan.title if plan else merged.title),
                slug=slug,
                markdown=markdown,
                toc=toc,
                sources=cited_sources,
                images=[image for image in images if image.status == "ready" and image.image_id],
                seo=render_seo,
                meta_description=render_seo.meta_description,
                mode=mode,  # type: ignore[arg-type]
                warnings=warnings,
                generated_at=generated_at,
            )
            try:
                persistence_warnings = _persist(
                    runtime,
                    state,
                    final,
                    plan,
                    research,
                    image_plan,
                    images,
                    cover,
                    quality,
                    sequence_ok=not sequence_issues,
                )
            except _SlugConflict:
                continue
            warnings.extend(persistence_warnings)
            if persistence_warnings:
                final = final.model_copy(update={"warnings": warnings})
            break
        else:
            assert final is not None
            warnings = list(base_warnings)
            if sequence_issues:
                warnings.append(ARTICLE_SEQUENCE_INCOMPLETE)
            warnings.append(FINALIZE_NOT_PERSISTED)
            final = final.model_copy(update={"warnings": warnings})
            persistence_warnings = [FINALIZE_NOT_PERSISTED]

        assert final is not None
        metadata: dict[str, Any] = {
            "event": "done",
            "word_count": final.word_count,
            "reading_time_minutes": final.reading_time_minutes,
            "toc_entries": len(toc),
            "references": len(research.sources) if research else 0,
            "images": len(final.images),
            "document_id": str(state.get("document_id") or ""),
            "warnings": warnings,
        }
        incomplete = bool(sequence_issues)
        runtime.trace.emit(
            Thought(
                node="finalize",
                status="warning" if persistence_warnings or incomplete else "completed",
                message=(
                    "Article is incomplete; some planned sections are missing."
                    if incomplete
                    else (
                        "Article finalized and ready for preview."
                        if not persistence_warnings
                        else "Article finalized but could not be saved."
                    )
                ),
                metadata=metadata,
            )
        )
        return {"final": final.model_dump(mode="json"), "warnings": warnings}

    return finalize_node


def assemble_markdown(
    markdown: str,
    plan: BlogPlan | None,
    research: ResearchBundle | None,
    *,
    brief: BlogBrief | None = None,
    seo: SeoMetadata | None = None,
    images: list[GeneratedImage] | None = None,
    generated_at: datetime | None = None,
) -> tuple[str, list[TocEntry]]:
    """Render the strict article template and return its table of contents."""

    return article_template.render_article(
        markdown,
        plan,
        research,
        brief=brief,
        seo=seo,
        images=images,
        generated_at=generated_at,
    )


def planned_body_headings(plan: BlogPlan | None, source_markdown: str) -> list[str]:
    """Normalized planned headings the finished article must contain, in order."""

    return article_template.planned_headings(plan, source_markdown)


def article_sequence_issues(markdown: str, expected_headings: list[str]) -> list[str]:
    """Report why an assembled article must not be marked ready."""

    return article_template.sequence_issues(markdown, expected_headings)


def build_toc(markdown: str, plan: BlogPlan | None) -> list[TocEntry]:
    """Build stable, uniquely-anchored entries for planned body headings only."""

    if plan is not None and plan.sections:
        headings = [(2, section.heading) for section in plan.sections]
    else:
        headings = [
            (2, match.group(1))
            for match in _H2.finditer(markdown)
            if not _is_special(match.group(1))
        ]

    entries: list[TocEntry] = []
    used: set[str] = set()
    for level, heading in headings:
        clean = " ".join(heading.split()).strip()
        if not clean:
            continue
        base = _slugify(clean)
        anchor = base
        suffix = 2
        while anchor in used:
            anchor = f"{base}-{suffix}"
            suffix += 1
        used.add(anchor)
        entries.append(TocEntry(level=level, heading=clean, anchor=anchor))
    return entries


def render_references(markdown: str, research: ResearchBundle | None) -> str:
    """Append one references section when research produced sources."""

    if research is None or not research.sources:
        return markdown
    if _has_heading(markdown, _REFERENCES_HEADING):
        return markdown

    lines = [f"## {_REFERENCES_HEADING}", ""]
    for source in research.sources:
        label = " ".join((source.title or source.domain or source.url).split())
        lines.append(f"- **[{source.id}]** {label} — {source.url}")
    return markdown.rstrip() + "\n\n" + "\n".join(lines).strip() + "\n"


def _has_heading(markdown: str, heading: str) -> bool:
    wanted = heading.strip().lower()
    return any(match.group(1).strip().lower() == wanted for match in _H2.finditer(markdown))


def _normalize_heading(heading: str) -> str:
    return re.sub(r"\s+", " ", heading.strip().lower())


def _is_special(heading: str) -> bool:
    return _normalize_heading(heading) in {
        _normalize_heading(_TOC_HEADING),
        _normalize_heading(_REFERENCES_HEADING),
    }


def _slugify(value: str) -> str:
    cleaned = "".join(char.lower() if char.isalnum() else "-" for char in value.strip())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    return cleaned[:80] or "section"


def _available_slug(
    session: Any,
    state: BlogGraphState,
    base_slug: str,
    document_id: UUID | None,
) -> str:
    """Pick a project-unique slug before rendering the article template."""

    base = normalize_slug(base_slug)
    if session is None:
        return base
    project_id = _uuid(state.get("project_id"))
    if project_id is None:
        return base
    taken = BlogDocumentRepository.list_ready_slugs(
        session, project_id, exclude_document_id=document_id
    )
    return _unique_slug(base, taken)


def _unique_slug(base: str, taken: set[str]) -> str:
    """Return ``base`` or the first free ``base-N`` suffix within 80 chars."""

    candidate = base
    suffix_number = 2
    while candidate in taken:
        suffix = f"-{suffix_number}"
        limit = max(1, _MAX_SLUG_LENGTH - len(suffix))
        stem = base[:limit].rstrip("-") or "untitled"
        candidate = f"{stem[:limit]}{suffix}"
        suffix_number += 1
    return candidate


def _is_slug_conflict(exc: IntegrityError) -> bool:
    """Detect the project/slug unique-index violation across SQLite and Postgres."""

    original = getattr(exc, "orig", None)
    diagnostic = getattr(original, "diag", None)
    constraint = getattr(diagnostic, "constraint_name", None) or ""
    message = f"{constraint} {original or exc}".lower()
    return "uq_blog_documents_project_slug_ready" in message or (
        "unique" in message and "slug" in message
    )


def _persist(
    runtime: BlogRuntime,
    state: BlogGraphState,
    final: FinalBlog,
    plan: BlogPlan | None,
    research: ResearchBundle | None,
    image_plan: ImagePlan,
    images: list[GeneratedImage],
    cover: GeneratedImage | None,
    quality: dict[str, Any] | None,
    *,
    sequence_ok: bool = True,
) -> list[str]:
    session = runtime.session
    if session is None:
        return [FINALIZE_NOT_PERSISTED]

    document_id = _uuid(state.get("document_id"))
    owner_id = _uuid(state.get("owner_id"))
    if document_id is None or owner_id is None:
        return [FINALIZE_NOT_PERSISTED]

    try:
        document = BlogDocumentRepository.get_for_owner(session, document_id, owner_id)
        if document is None:
            return [FINALIZE_NOT_PERSISTED]

        try:
            BlogDocumentRepository.complete(
                session,
                document,
                title=final.title,
                slug=final.slug,
                mode=final.mode,
                markdown=final.markdown,
                word_count=final.word_count,
                reading_time_minutes=final.reading_time_minutes,
                plan=(plan.model_dump(mode="json") if plan else None),
                research=(research.model_dump(mode="json") if research else None),
                seo=final.seo.model_dump(mode="json"),
                quality=quality,
                warnings=final.warnings,
            )
        except IntegrityError as exc:
            session.rollback()
            if _is_slug_conflict(exc):
                raise _SlugConflict from None
            logger.warning(
                "blog finalize persistence failed document_id=%s",
                document_id,
                exc_info=True,
            )
            return [FINALIZE_NOT_PERSISTED]
        if not sequence_ok:
            # Store the partial draft for debugging, but never expose it as ready.
            BlogDocumentRepository.update_status(session, document, "generating")
        if final.sources:
            BlogSourceRepository.replace_for_blog(
                session,
                document_id,
                [source.model_dump(mode="json") for source in final.sources],
            )

        # Finalize can be retried after a partial failure; replacing the image
        # rows avoids primary-key collisions on the generated image ids.
        BlogImageRepository.delete_for_blog(session, document_id)
        specs = {spec.id: spec for spec in image_plan.images}
        for image in images:
            spec = specs.get(image.spec_id)
            BlogImageRepository.create(
                session,
                blog_id=document_id,
                owner_id=owner_id,
                image_id=_uuid(image.image_id),
                role=image.role,
                section_id=image.section_id,
                anchor=image.anchor,
                prompt=(spec.prompt if spec else image.alt_text) or "Article illustration",
                negative_prompt=(spec.negative_prompt if spec else None),
                alt_text=image.alt_text,
                caption=image.caption,
                provider=image.provider,
                model=image.model,
                size=image.size,
                storage_path=image.storage_path,
                width=image.width,
                height=image.height,
                byte_count=image.bytes,
                status=image.status,
                error_code=image.error,
            )

        if cover is not None and cover.image_id:
            cover_id = _uuid(cover.image_id)
            if cover_id is not None:
                BlogDocumentRepository.set_cover(session, document, cover_id)

        _refresh_memory(runtime, state, final, document_id, owner_id)
    except _SlugConflict:
        raise
    except Exception:  # a database failure must not hide the finished article
        # Roll back first: an aborted transaction otherwise poisons every later
        # write on this session (including marking the task complete).
        session.rollback()
        logger.warning(
            "blog finalize persistence failed document_id=%s",
            document_id,
            exc_info=True,
        )
        return [FINALIZE_NOT_PERSISTED]
    return []


def _refresh_memory(
    runtime: BlogRuntime,
    state: BlogGraphState,
    final: FinalBlog,
    document_id: UUID,
    owner_id: UUID,
) -> None:
    session = runtime.session
    if session is None:
        return
    conversation_id = _uuid(state.get("conversation_id"))
    if conversation_id is None:
        return
    conversation = ConversationRepository.get_for_owner(
        session, conversation_id, owner_id, surface="blog"
    )
    if conversation is None:
        return

    version = state.get("version")
    refresh_blog_summary(
        session,
        conversation,
        document_id=document_id,
        title=final.title,
        mode=final.mode,
        version=(int(version) if isinstance(version, int) else None),
    )
    brief = _brief(state)
    if brief is None or not (brief.audience or brief.keywords):
        return
    keywords = ", ".join(brief.keywords)
    content = f"Audience: {brief.audience}. Tone: {brief.tone}."
    if keywords:
        content += f" Keywords: {keywords}."
    remember_blog_preference(
        session,
        owner_id=owner_id,
        project_id=_uuid(state.get("project_id")),
        conversation_id=conversation_id,
        content=content,
        metadata={"source": "blog_finalize", "document_id": str(document_id)},
    )


def _uuid(value: Any) -> UUID | None:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _merged(state: BlogGraphState) -> MergedDraft:
    payload = state.get("merged")
    if isinstance(payload, dict):
        return MergedDraft.model_validate(payload)
    return MergedDraft(title="Untitled", markdown="# Untitled\n", section_ids=[])


def _plan(state: BlogGraphState) -> BlogPlan | None:
    payload = state.get("plan")
    if not isinstance(payload, dict):
        return None
    try:
        return BlogPlan.model_validate(payload)
    except Exception:
        return None


def _research(state: BlogGraphState) -> ResearchBundle | None:
    payload = state.get("research")
    if not isinstance(payload, dict):
        return None
    try:
        return ResearchBundle.model_validate(payload)
    except Exception:
        return None


def _seo(state: BlogGraphState) -> SeoMetadata | None:
    payload = state.get("seo")
    if not isinstance(payload, dict):
        return None
    try:
        return SeoMetadata.model_validate(payload)
    except Exception:
        return None


def _brief(state: BlogGraphState) -> BlogBrief | None:
    payload = state.get("brief")
    if not isinstance(payload, dict):
        return None
    try:
        return BlogBrief.model_validate(payload)
    except Exception:
        return None


def _image_plan(state: BlogGraphState) -> ImagePlan:
    payload = state.get("image_plan")
    if isinstance(payload, dict):
        return ImagePlan.model_validate(payload)
    return ImagePlan(required=False)


def _images(state: BlogGraphState) -> list[GeneratedImage]:
    images: list[GeneratedImage] = []
    for payload in state.get("images") or []:
        if not isinstance(payload, dict):
            continue
        try:
            images.append(GeneratedImage.model_validate(payload))
        except Exception:
            continue
    return images


__all__ = [
    "FINALIZE_NOT_PERSISTED",
    "assemble_markdown",
    "build_finalize_node",
    "build_toc",
    "render_references",
]
