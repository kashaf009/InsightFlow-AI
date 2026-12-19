"""Tests for the blog finalize node.

Persistence uses in-memory SQLite and every other dependency is a fake, so
these tests never touch a real database, Euri, Tavily, or the network.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.blog.nodes import BlogRuntime, Thought
from app.blog.nodes.finalize import (
    ARTICLE_SEQUENCE_INCOMPLETE,
    FINALIZE_NOT_PERSISTED,
    article_sequence_issues,
    assemble_markdown,
    build_finalize_node,
    build_toc,
    planned_body_headings,
    render_references,
)
from app.blog.schemas import BlogBrief, FinalBlog, SourceRecord
from app.config.settings import Settings
from app.db.base import Base
from app.db.models import AgentMemory, Conversation, Project
from app.db.repositories.blog import (
    BlogDocumentRepository,
    BlogImageRepository,
    BlogSourceRepository,
)
from app.db.repositories.conversations import ConversationRepository
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

OWNER = UUID("11111111-1111-4111-8111-111111111111")

_FULL_TOC_HEADINGS = [
    "Introduction",
    "1. Why It Matters",
    "Practical Tips and Recommendations",
    "Conclusion",
    "Frequently Asked Questions (FAQs)",
    "Final Thoughts",
    "Article Information",
    "SEO Information",
]


@pytest.fixture()
def session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    # The production migration enforces one ready article per slug per project.
    # create_all() does not include raw-SQL indexes, so mirror it here.
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE UNIQUE INDEX uq_blog_documents_project_slug_ready "
                "ON blog_documents (project_id, slug) "
                "WHERE status = 'ready' AND slug <> ''"
            )
        )
    with Session(engine) as seed:
        project = Project(owner_id=OWNER, name="Blog project")
        seed.add(project)
        seed.commit()
        project_id = project.id
        seed.expunge(project)
    with Session(engine) as active:
        active.info["project_id"] = project_id
        yield active


class RecordingSink:
    def __init__(self) -> None:
        self.thoughts: list[Thought] = []

    def emit(self, thought: Thought) -> None:
        self.thoughts.append(thought)


class FakeModel:
    model_name = "fake-finalize"


def _settings() -> Settings:
    return Settings(_env_file=None)


def _runtime(session: Session | None = None) -> tuple[BlogRuntime, RecordingSink]:
    sink = RecordingSink()
    return (
        BlogRuntime(
            settings=_settings(),
            model=FakeModel(),
            trace=sink,
            session=session,
        ),
        sink,
    )


def _project_id(session: Session) -> UUID:
    value = session.info["project_id"]
    assert isinstance(value, UUID)
    return value


def _source(source_id: str = "S1") -> dict[str, Any]:
    return {
        "id": source_id,
        "url": "https://example.com/report",
        "title": "Example report",
        "domain": "example.com",
        "snippet": "A concise finding.",
        "score": 0.82,
        "credibility": "high",
    }


def _research(sources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "queries": ["data quality"],
        "summary": "Data quality matters.",
        "sources": sources if sources is not None else [_source()],
    }


def _brief(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "topic": "Data quality for revenue teams",
        "audience": "revenue leaders",
        "tone": "analytical",
        "keywords": ["data quality", "revenue operations"],
    }
    values.update(overrides)
    return values


def _plan(**overrides: Any) -> dict[str, Any]:
    from app.blog.schemas import BlogPlan

    values: dict[str, Any] = {
        "title": "Data Quality for Revenue Teams",
        "slug": "data-quality-for-revenue-teams",
        "audience": "revenue leaders",
        "tone": "analytical",
        "target_word_count": 600,
        "sections": [
            {
                "id": "introduction",
                "heading": "Introduction",
                "purpose": "Set context.",
                "target_words": 120,
                "key_points": ["Context"],
            },
            {
                "id": "why-it-matters",
                "heading": "Why It Matters",
                "purpose": "Explain impact.",
                "target_words": 200,
                "key_points": ["Impact"],
            },
            {
                "id": "conclusion",
                "heading": "Conclusion",
                "purpose": "Close.",
                "target_words": 200,
                "key_points": ["Takeaways"],
            },
        ],
    }
    values.update(overrides)
    return BlogPlan.model_validate(values).model_dump(mode="json")


_MARKDOWN = (
    "# Data Quality for Revenue Teams\n\n"
    "## Introduction\n\nRevenue teams rely on trustworthy information every single day.\n\n"
    "## Why It Matters\n\nPoor records slow handoffs and reduce confidence in reporting.\n\n"
    "## Conclusion\n\nClear ownership keeps improvements sustainable over time.\n"
)


def _merged(markdown: str = _MARKDOWN) -> dict[str, Any]:
    from app.blog.schemas import MergedDraft

    return MergedDraft(
        title="Data Quality for Revenue Teams",
        markdown=markdown,
        section_ids=["introduction", "why-it-matters", "conclusion"],
    ).model_dump(mode="json")


def _image(
    spec_id: str = "img-1",
    *,
    role: str = "inline",
    status: str = "ready",
    section_id: str | None = "why-it-matters",
) -> dict[str, Any]:
    from app.blog.schemas import GeneratedImage

    image_id = str(uuid4()) if status == "ready" else None
    return GeneratedImage(
        spec_id=spec_id,
        role=role,  # type: ignore[arg-type]
        section_id=section_id,
        anchor="## Why It Matters" if role == "inline" else None,
        alt_text="Abstract data illustration",
        caption="Clean data supports confident decisions.",
        provider="euri",
        model="euri-image-fast",
        size="1024x1024",
        storage_path=f"blog/images/{image_id}.png" if image_id else None,
        status=status,  # type: ignore[arg-type]
        error="IMAGE_FAILED" if status == "failed" else None,
        image_id=image_id,
    ).model_dump(mode="json")


def _image_plan() -> dict[str, Any]:
    from app.blog.schemas import ImagePlan, ImageSpec

    return ImagePlan(
        required=True,
        rationale="A cover and one inline image help readers.",
        images=[
            ImageSpec(
                id="img-cover",
                role="cover",
                prompt="An abstract editorial cover illustration about data quality",
                alt_text="Editorial cover",
                caption="Overview",
            ),
            ImageSpec(
                id="img-1",
                role="inline",
                section_id="why-it-matters",
                prompt="An abstract editorial illustration about data flow",
                alt_text="Data flow",
                caption="Why data matters",
            ),
        ],
    ).model_dump(mode="json")


def _state(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "task_id": str(uuid4()),
        "conversation_id": str(uuid4()),
        "project_id": str(uuid4()),
        "owner_id": str(OWNER),
        "document_id": str(uuid4()),
        "version": 1,
        "brief": _brief(),
        "plan": _plan(),
        "merged": _merged(),
        "research": _research(),
        "seo": {
            "slug": "data-quality-for-revenue-teams",
            "meta_description": "A practical guide to data quality for revenue teams.",
            "keywords": ["data quality"],
        },
        "quality": {"passed": True, "score": 0.9, "issues": []},
        "image_plan": _image_plan(),
        "images": [_image("img-cover", role="cover", section_id=None), _image("img-1")],
        "mode": "research",
        "warnings": ["One source was low credibility."],
    }
    values.update(overrides)
    return values


def _seed_document(session: Session, state: dict[str, Any]) -> Conversation:
    conversation = ConversationRepository.create(
        session,
        _project_id(session),
        OWNER,
        title="Blog session",
        surface="blog",
    )
    document = BlogDocumentRepository.create(
        session,
        owner_id=OWNER,
        project_id=_project_id(session),
        conversation_id=conversation.id,
        task_id=UUID(state["task_id"]),
        version=int(state["version"]),
        brief=state["brief"],
    )
    state["project_id"] = str(_project_id(session))
    state["document_id"] = str(document.id)
    return conversation


def _document_for(session: Session, state: dict[str, Any]):
    return BlogDocumentRepository.get_for_owner(session, UUID(state["document_id"]), OWNER)


# ---------------------------------------------------------------------------
# TOC / references assembly
# ---------------------------------------------------------------------------


def test_build_toc_is_stable_and_deduplicates_anchors() -> None:
    plan = _plan(
        sections=[
            {"id": "a", "heading": "Same Heading", "purpose": "A", "target_words": 100},
            {"id": "b", "heading": "Same Heading", "purpose": "B", "target_words": 100},
            {"id": "c", "heading": "Another Section", "purpose": "C", "target_words": 100},
        ]
    )
    from app.blog.schemas import BlogPlan

    toc = build_toc(_MARKDOWN, BlogPlan.model_validate(plan))
    assert [entry.anchor for entry in toc] == ["same-heading", "same-heading-2", "another-section"]
    assert [entry.heading for entry in toc] == ["Same Heading", "Same Heading", "Another Section"]
    assert all(entry.level == 2 for entry in toc)


def test_assemble_markdown_adds_one_toc_and_one_references_section() -> None:
    from app.blog.schemas import BlogPlan, ResearchBundle

    markdown, toc = assemble_markdown(
        _MARKDOWN, BlogPlan.model_validate(_plan()), ResearchBundle.model_validate(_research())
    )
    assert markdown.count("## Table of Contents") == 1
    assert markdown.count("## References") == 1
    assert "1. [Introduction](#introduction)" in markdown
    assert "- **[S1]** Example report — https://example.com/report" in markdown
    assert [entry.heading for entry in toc] == _FULL_TOC_HEADINGS

    again, toc_again = assemble_markdown(
        markdown, BlogPlan.model_validate(_plan()), ResearchBundle.model_validate(_research())
    )
    assert again == markdown
    assert toc_again == toc


def test_article_template_matches_the_required_format() -> None:
    from app.blog.schemas import BlogPlan, ResearchBundle, SeoMetadata

    plan = BlogPlan.model_validate(_plan())
    markdown, toc = assemble_markdown(
        _MARKDOWN,
        plan,
        ResearchBundle.model_validate(_research()),
        brief=BlogBrief.model_validate(_brief()),
        seo=SeoMetadata(slug="data-quality-for-revenue-teams"),
    )
    headings = [line for line in markdown.splitlines() if line.startswith("#")]

    assert headings[0] == "# Data Quality for Revenue Teams"
    assert headings[1] == "## Introduction"
    assert headings[2] == "## Table of Contents"
    assert headings[3] == "## 1. Why It Matters"
    assert headings[-1] == "## References"
    # Metadata block follows the H1 before the introduction.
    body_before_intro = markdown.split("## Introduction", 1)[0]
    assert "Category:" in body_before_intro
    assert "Published:" in body_before_intro
    assert "Author: InsightFlow AI" in body_before_intro
    # The requested extra sections are present in the required order.
    for heading in _FULL_TOC_HEADINGS[2:]:
        assert f"## {heading}" in markdown
    assert "## Article Information" in markdown
    assert "## SEO Information" in markdown
    assert "URL Slug: data-quality-for-revenue-teams" in markdown
    assert article_sequence_issues(markdown, planned_body_headings(plan, _MARKDOWN)) == []


def test_partial_article_shows_the_plan_toc_and_completed_sections() -> None:
    from app.blog.article_template import PARTIAL_PLACEHOLDER, render_partial_article
    from app.blog.schemas import BlogPlan, ResearchBundle

    plan = BlogPlan.model_validate(_plan())
    research = ResearchBundle.model_validate(_research())
    worker_outputs = [
        {
            "section_id": "introduction",
            "heading": "Introduction",
            "markdown": ("## Introduction\n\nRevenue teams need records they can trust [S1]."),
        }
    ]

    markdown = render_partial_article(
        plan,
        research,
        worker_outputs,
        brief=BlogBrief.model_validate(_brief()),
        stage_label="Writing sections",
    )
    headings = [line for line in markdown.splitlines() if line.startswith("#")]

    assert headings[0] == "# Data Quality for Revenue Teams"
    assert headings[1] == "## Introduction"
    assert headings[2] == "## Table of Contents"
    assert headings[3] == "## 1. Why It Matters"
    assert headings[-1] == "## References"
    assert "Revenue teams need records they can trust" in markdown
    assert markdown.count(PARTIAL_PLACEHOLDER) >= 1
    assert "1. [Introduction](#introduction)" in markdown
    assert "2. [Why It Matters](#1-why-it-matters)" in markdown
    assert "- **[S1]** Example report — https://example.com/report" in markdown
    assert "Live build · Writing sections" in markdown


def test_partial_article_hides_references_until_a_section_cites() -> None:
    from app.blog.article_template import PARTIAL_INTRO_PLACEHOLDER, render_partial_article
    from app.blog.schemas import BlogPlan, ResearchBundle

    markdown = render_partial_article(
        BlogPlan.model_validate(_plan()),
        ResearchBundle.model_validate(_research()),
        [],
        brief=BlogBrief.model_validate(_brief()),
    )

    assert PARTIAL_INTRO_PLACEHOLDER in markdown
    assert "## References" not in markdown
    assert "1. [Introduction](#introduction)" in markdown


def test_partial_article_reserves_reader_safe_slots_for_planned_images() -> None:
    from app.blog.article_template import (
        PENDING_COVER_IMAGE,
        PENDING_INLINE_IMAGE,
        render_partial_article,
    )
    from app.blog.schemas import BlogPlan, GeneratedImage, ImagePlan, ImageSpec, ResearchBundle

    plan = BlogPlan.model_validate(_plan())
    image_plan = ImagePlan(
        required=True,
        rationale="Images add value.",
        images=[
            ImageSpec(
                id="img-cover",
                role="cover",
                prompt="SECRET RAW COVER PROMPT",
                alt_text="Article cover",
            ),
            ImageSpec(
                id="img-1",
                role="inline",
                section_id="why-it-matters",
                prompt="SECRET RAW INLINE PROMPT",
                alt_text="Data flow",
            ),
        ],
    )
    rendered = render_partial_article(
        plan,
        ResearchBundle.model_validate(_research()),
        [],
        brief=BlogBrief.model_validate(_brief()),
        image_plan=image_plan,
    )

    assert PENDING_COVER_IMAGE in rendered
    assert PENDING_INLINE_IMAGE in rendered
    assert "SECRET RAW" not in rendered

    ready_images = [
        GeneratedImage(
            spec_id="img-cover",
            role="cover",
            status="ready",
            image_id="11111111-1111-4111-8111-111111111111",
            storage_path="media/cover.png",
            alt_text="Article cover",
        ),
        GeneratedImage(
            spec_id="img-1",
            role="inline",
            section_id="why-it-matters",
            status="ready",
            image_id="22222222-2222-4222-8222-222222222222",
            storage_path="media/inline.png",
            alt_text="Data flow",
        ),
    ]
    rendered_with_images = render_partial_article(
        plan,
        ResearchBundle.model_validate(_research()),
        [],
        brief=BlogBrief.model_validate(_brief()),
        images=ready_images,
        image_plan=image_plan,
    )

    assert PENDING_COVER_IMAGE not in rendered_with_images
    assert PENDING_INLINE_IMAGE not in rendered_with_images
    assert "blog-media://11111111-1111-4111-8111-111111111111" in rendered_with_images
    assert "blog-media://22222222-2222-4222-8222-222222222222" in rendered_with_images


def test_assemble_markdown_enforces_the_required_article_sequence() -> None:
    from app.blog.schemas import BlogPlan, ResearchBundle

    plan = BlogPlan.model_validate(_plan())
    markdown, toc = assemble_markdown(_MARKDOWN, plan, ResearchBundle.model_validate(_research()))
    headings = [line for line in markdown.splitlines() if line.startswith("#")]

    assert headings[0] == "# Data Quality for Revenue Teams"
    assert headings[1] == "## Introduction"
    assert headings[2] == "## Table of Contents"
    assert headings[3] == "## 1. Why It Matters"
    assert headings[-1] == "## References"
    assert [entry.heading for entry in toc] == _FULL_TOC_HEADINGS
    assert article_sequence_issues(markdown, planned_body_headings(plan, _MARKDOWN)) == []


def test_partial_draft_reports_missing_body_sections() -> None:
    from app.blog.schemas import BlogPlan

    plan = BlogPlan.model_validate(_plan())
    partial = (
        "# Data Quality for Revenue Teams\n\n"
        "## Introduction\n\nOnly the introduction survived.\n\n"
        "## Why It Matters\n\nOnly part of the article survived.\n"
    )
    markdown, toc = assemble_markdown(partial, plan, None)

    assert article_sequence_issues(markdown, planned_body_headings(plan, partial)) == [
        "missing section: conclusion"
    ]
    # The TOC still covers the full required template, not just what survived.
    assert [entry.heading for entry in toc] == _FULL_TOC_HEADINGS


def test_empty_draft_reports_missing_body_sections() -> None:
    from app.blog.schemas import BlogPlan

    plan = BlogPlan.model_validate(_plan())
    markdown, toc = assemble_markdown("", plan, None)

    assert article_sequence_issues(markdown, planned_body_headings(plan, "")) == [
        "missing body sections",
        "missing section: introduction",
        "missing section: why it matters",
        "missing section: conclusion",
    ]
    assert markdown.startswith("# Data Quality for Revenue Teams")
    assert len(toc) == len(_FULL_TOC_HEADINGS)


def test_assemble_markdown_rebuilds_misplaced_toc_and_references() -> None:
    from app.blog.schemas import BlogPlan, ResearchBundle

    plan = BlogPlan.model_validate(_plan())
    messy = (
        "## References\n\n- stale source\n\n"
        "# Wrong Title\n\n"
        "## Table of Contents\n\n- stale entry\n\n"
        "## Introduction\n\nBody text about data quality.\n\n"
        "## Why It Matters\n\nMore text about revenue teams.\n\n"
        "## Conclusion\n\nClosing thoughts on ownership.\n"
    )
    markdown, _ = assemble_markdown(messy, plan, ResearchBundle.model_validate(_research()))

    assert markdown.count("## Table of Contents") == 1
    assert markdown.count("## References") == 1
    assert article_sequence_issues(markdown, planned_body_headings(plan, messy)) == []


def test_render_references_skips_when_no_sources_or_existing_heading() -> None:
    from app.blog.schemas import ResearchBundle

    assert render_references(_MARKDOWN, None) == _MARKDOWN
    assert render_references(_MARKDOWN, ResearchBundle(sources=[])) == _MARKDOWN

    with_heading = _MARKDOWN + "\n## References\n\nAlready present.\n"
    research = ResearchBundle.model_validate(_research())
    assert render_references(with_heading, research) == with_heading


def test_finalizer_is_the_single_reference_writer() -> None:
    # Workers never add references; the finalizer writes exactly one section.
    from app.blog.schemas import ResearchBundle

    source = SourceRecord.model_validate(_source())
    research = ResearchBundle.model_validate(_research([source.model_dump(mode="json")]))
    once = render_references(_MARKDOWN, research)
    twice = render_references(once, research)
    assert once == twice
    assert once.count("## References") == 1


def test_only_cited_sources_render_and_record_their_sections() -> None:
    from app.blog.article_template import resolve_cited_sources
    from app.blog.schemas import BlogPlan, ResearchBundle, SourceRecord

    plan = BlogPlan.model_validate(_plan())
    research = ResearchBundle(
        queries=["data quality"],
        sources=[
            SourceRecord(id="s1", url="https://example.com/a", title="Source A"),
            SourceRecord(id="s2", url="https://example.org/b", title="Source B"),
            SourceRecord(id="s3", url="https://example.net/c", title="Source C"),
        ],
    )
    markdown = (
        "# Data Quality for Revenue Teams\n\n"
        "## Introduction\n\nIntro cites the first source [s1].\n\n"
        "## Why It Matters\n\nBody cites the second source [s2].\n\n"
        "## Conclusion\n\nClosing returns to the first source [s1].\n"
    )

    resolved = resolve_cited_sources(markdown, research)

    assert [source.id for source in resolved] == ["s1", "s2"]
    assert resolved[0].used_in_sections == ["Introduction", "Conclusion"]
    assert resolved[1].used_in_sections == ["Why It Matters"]

    rendered, _toc = assemble_markdown(markdown, plan, research)
    assert "[s1](#references)" in rendered
    assert "[s2](#references)" in rendered
    assert "- **[s1]** Source A — https://example.com/a" in rendered
    assert "- **[s2]** Source B — https://example.org/b" in rendered
    # The uncited third source is omitted from the reference list.
    assert "https://example.net/c" not in rendered


def test_uncited_research_keeps_every_source_without_usage() -> None:
    from app.blog.article_template import resolve_cited_sources
    from app.blog.schemas import ResearchBundle, SourceRecord

    research = ResearchBundle(
        sources=[
            SourceRecord(id="s1", url="https://example.com/a", title="Source A"),
            SourceRecord(id="s2", url="https://example.org/b", title="Source B"),
            SourceRecord(id="s3", url="https://example.net/c", title="Source C"),
        ]
    )

    resolved = resolve_cited_sources(_MARKDOWN, research)

    assert [source.id for source in resolved] == ["s1", "s2", "s3"]
    assert all(source.used_in_sections == [] for source in resolved)


# ---------------------------------------------------------------------------
# FinalBlog derivation
# ---------------------------------------------------------------------------


def test_final_blog_derives_counts_ready_images_and_metadata() -> None:
    state = _state(
        images=[
            _image("img-cover", role="cover", section_id=None),
            _image("img-1"),
            _image("img-failed", status="failed"),
        ]
    )
    runtime, _ = _runtime()

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])

    assert final.word_count > 0
    assert final.reading_time_minutes >= 1
    assert final.meta_description == "A practical guide to data quality for revenue teams."
    assert final.slug == "data-quality-for-revenue-teams"
    assert final.mode == "research"
    assert len(final.images) == 2
    assert all(image.status == "ready" for image in final.images)
    assert len(final.sources) == 1
    assert len(final.toc) == len(_FULL_TOC_HEADINGS)
    assert "One source was low credibility." in final.warnings
    assert FINALIZE_NOT_PERSISTED in final.warnings


def test_final_blog_works_without_sources_or_plan() -> None:
    state = _state(research=_research([]), plan=None, seo=None, images=[])
    runtime, _ = _runtime()

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])

    assert "## References" not in final.markdown
    assert final.sources == []
    assert final.images == []
    assert final.seo.slug == "untitled"
    assert final.mode == "research"


# ---------------------------------------------------------------------------
# Persistence + memory + trace
# ---------------------------------------------------------------------------


def test_finalize_persists_document_sources_images_cover_and_memory(session: Session) -> None:
    state = _state()
    conversation = _seed_document(session, state)
    # The seeded conversation id must match the state for memory refresh.
    state["conversation_id"] = str(conversation.id)
    runtime, sink = _runtime(session)

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])

    document = _document_for(session, state)
    assert document is not None
    assert document.status == "ready"
    assert document.title == final.title
    assert document.slug == final.slug
    assert document.content_markdown == final.markdown
    assert document.word_count == final.word_count
    assert document.seo_json["slug"] == final.slug
    assert document.quality_json == state["quality"]
    assert document.warnings_json == ["One source was low credibility."]  # no persistence warning
    assert document.cover_image_id is not None
    assert document.pdf_version == 2

    sources = BlogSourceRepository.list_for_blog(session, document.id)
    assert [row.source_key for row in sources] == ["S1"]
    images = BlogImageRepository.list_for_blog(session, document.id)
    assert {row.role for row in images} == {"cover", "inline"}
    assert all(row.status == "ready" for row in images)
    # Media URIs and cover references use the generated ids; the rows must too.
    generated_ids = {UUID(str(image["image_id"])) for image in state["images"]}
    assert {row.id for row in images} == generated_ids
    cover_id = next(str(image["image_id"]) for image in state["images"] if image["role"] == "cover")
    assert str(document.cover_image_id) == cover_id

    session.refresh(conversation)
    blog_meta = conversation.metadata_json["blog"]
    assert blog_meta["last_document_id"] == str(document.id)
    assert blog_meta["last_title"] == final.title
    assert blog_meta["last_mode"] == "research"
    memories = list(session.scalars(select(AgentMemory)))
    assert any("revenue leaders" in memory.content for memory in memories)

    done_lines = [thought for thought in sink.thoughts if thought.metadata.get("event") == "done"]
    assert len(done_lines) == 1
    assert any(
        thought.node == "finalize" and thought.status == "completed" for thought in sink.thoughts
    )
    assert FINALIZE_NOT_PERSISTED not in final.warnings


def test_finalize_does_not_mark_partial_draft_ready(session: Session) -> None:
    state = _state(
        merged=_merged(
            "# Data Quality for Revenue Teams\n\n"
            "## Introduction\n\nOnly the introduction survived this draft.\n"
        )
    )
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, sink = _runtime(session)

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])
    document = _document_for(session, state)

    assert ARTICLE_SEQUENCE_INCOMPLETE in final.warnings
    assert document is not None
    assert document.status != "ready"
    assert document.content_markdown == final.markdown
    assert any(
        thought.node == "finalize" and thought.status == "warning" for thought in sink.thoughts
    )


def test_finalize_failed_images_are_persisted_but_excluded_from_final(session: Session) -> None:
    state = _state(
        images=[
            _image("img-cover", role="cover", section_id=None),
            _image("img-failed", status="failed"),
        ]
    )
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, _ = _runtime(session)

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])

    document = _document_for(session, state)
    assert document is not None
    image_rows = BlogImageRepository.list_for_blog(session, document.id)
    assert len(image_rows) == 2
    assert {row.status for row in image_rows} == {"ready", "failed"}
    assert len(final.images) == 1
    assert final.images[0].role == "cover"


def test_finalize_warns_without_session_and_still_returns_article() -> None:
    state = _state()
    runtime, sink = _runtime(session=None)

    result = build_finalize_node(runtime)(state)

    assert result["warnings"] == ["One source was low credibility.", FINALIZE_NOT_PERSISTED]
    assert result["final"]["markdown"]
    assert any(thought.status == "warning" for thought in sink.thoughts)


def test_finalize_warns_when_document_is_missing(session: Session) -> None:
    state = _state()
    runtime, _ = _runtime(session)
    # No seeded document -> owner-scoped lookup returns None.

    result = build_finalize_node(runtime)(state)

    assert FINALIZE_NOT_PERSISTED in result["warnings"]


def test_finalize_warns_when_ids_are_invalid(session: Session) -> None:
    state = _state(document_id="not-a-uuid")
    runtime, _ = _runtime(session)

    result = build_finalize_node(runtime)(state)

    assert FINALIZE_NOT_PERSISTED in result["warnings"]


def test_finalize_payload_is_json_safe(session: Session) -> None:
    state = _state()
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, _ = _runtime(session)

    result = build_finalize_node(runtime)(state)

    assert json.loads(json.dumps(result))["final"]["title"] == state["plan"]["title"]


def _seed_ready_document(
    session: Session,
    *,
    slug: str,
    project_id: UUID | None = None,
    title: str = "Prior article",
):
    project_id = project_id or _project_id(session)
    conversation = ConversationRepository.create(
        session, project_id, OWNER, title="Prior session", surface="blog"
    )
    document = BlogDocumentRepository.create(
        session,
        owner_id=OWNER,
        project_id=project_id,
        conversation_id=conversation.id,
        task_id=None,
        version=1,
        brief={"topic": title},
    )
    BlogDocumentRepository.complete(
        session,
        document,
        title=title,
        slug=slug,
        mode="direct",
        markdown=f"# {title}\n",
        word_count=2,
        reading_time_minutes=1,
    )
    return document


def test_finalize_deduplicates_slug_within_project(session: Session) -> None:
    prior = _seed_ready_document(session, slug="data-quality-for-revenue-teams")
    state = _state()
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, _ = _runtime(session)

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])
    document = _document_for(session, state)

    assert FINALIZE_NOT_PERSISTED not in result["warnings"]
    assert document is not None
    assert document.status == "ready"
    assert final.slug == "data-quality-for-revenue-teams-2"
    assert document.slug == final.slug
    assert document.seo_json["slug"] == final.slug
    assert f"URL Slug: {final.slug}" in document.content_markdown
    session.refresh(prior)
    assert prior.status == "ready"
    assert prior.slug == "data-quality-for-revenue-teams"


def test_finalize_keeps_slug_used_only_by_another_project(session: Session) -> None:
    other = Project(owner_id=OWNER, name="Other project")
    session.add(other)
    session.commit()
    session.refresh(other)
    _seed_ready_document(session, slug="data-quality-for-revenue-teams", project_id=other.id)

    state = _state()
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, _ = _runtime(session)

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])

    assert FINALIZE_NOT_PERSISTED not in result["warnings"]
    assert final.slug == "data-quality-for-revenue-teams"


def test_finalize_truncates_long_slug_before_adding_suffix(session: Session) -> None:
    long_slug = "a" * 80
    _seed_ready_document(session, slug=long_slug)
    state = _state(
        seo={
            "slug": long_slug,
            "meta_description": "A practical guide to data quality for revenue teams.",
            "keywords": ["data quality"],
        }
    )
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, _ = _runtime(session)

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])

    assert FINALIZE_NOT_PERSISTED not in result["warnings"]
    assert len(final.slug) <= 80
    assert final.slug == ("a" * 78) + "-2"


def test_finalize_retries_after_concurrent_slug_conflict(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state()
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, _ = _runtime(session)
    original = BlogDocumentRepository.complete
    calls = {"count": 0}

    def racing_complete(sess: Session, document, **kwargs):
        if calls["count"] == 0:
            rival_conversation = ConversationRepository.create(
                sess, _project_id(session), OWNER, title="Rival", surface="blog"
            )
            rival = BlogDocumentRepository.create(
                sess,
                owner_id=OWNER,
                project_id=_project_id(session),
                conversation_id=rival_conversation.id,
                task_id=None,
                version=1,
                brief={"topic": "Rival"},
            )
            original(
                sess,
                rival,
                title="Rival",
                slug=kwargs["slug"],
                mode="direct",
                markdown="# Rival\n",
                word_count=2,
                reading_time_minutes=1,
            )
        calls["count"] += 1
        return original(sess, document, **kwargs)

    monkeypatch.setattr(BlogDocumentRepository, "complete", staticmethod(racing_complete))

    result = build_finalize_node(runtime)(state)
    final = FinalBlog.model_validate(result["final"])
    document = _document_for(session, state)

    assert FINALIZE_NOT_PERSISTED not in result["warnings"]
    assert calls["count"] == 2
    assert document is not None
    assert document.status == "ready"
    assert final.slug == "data-quality-for-revenue-teams-2"
    assert document.slug == final.slug


def test_finalize_exhausted_slug_conflicts_leave_session_usable(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state()
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, _ = _runtime(session)
    original = BlogDocumentRepository.complete
    calls = {"count": 0}

    def always_racing(sess: Session, document, **kwargs):
        calls["count"] += 1
        rival_conversation = ConversationRepository.create(
            sess, _project_id(session), OWNER, title=f"Rival {calls['count']}", surface="blog"
        )
        rival = BlogDocumentRepository.create(
            sess,
            owner_id=OWNER,
            project_id=_project_id(session),
            conversation_id=rival_conversation.id,
            task_id=None,
            version=1,
            brief={"topic": "Rival"},
        )
        original(
            sess,
            rival,
            title="Rival",
            slug=kwargs["slug"],
            mode="direct",
            markdown="# Rival\n",
            word_count=2,
            reading_time_minutes=1,
        )
        return original(sess, document, **kwargs)

    monkeypatch.setattr(BlogDocumentRepository, "complete", staticmethod(always_racing))

    result = build_finalize_node(runtime)(state)

    assert FINALIZE_NOT_PERSISTED in result["warnings"]
    assert calls["count"] == 5
    # The failed transaction was rolled back, so the session still works.
    assert session.execute(select(Project.name)).all()


def test_finalize_is_idempotent_for_images_on_retry(session: Session) -> None:
    state = _state()
    conversation = _seed_document(session, state)
    state["conversation_id"] = str(conversation.id)
    runtime, _ = _runtime(session)

    first = build_finalize_node(runtime)(state)
    second = build_finalize_node(runtime)(state)
    document = _document_for(session, state)

    assert FINALIZE_NOT_PERSISTED not in first["warnings"]
    assert FINALIZE_NOT_PERSISTED not in second["warnings"]
    assert document is not None
    assert len(BlogImageRepository.list_for_blog(session, document.id)) == 2
