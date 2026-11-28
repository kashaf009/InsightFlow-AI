"""Contract tests for blog graph and API schemas."""

from __future__ import annotations

import pytest
from app.blog.schemas import (
    BlogBrief,
    BlogPlan,
    FinalBlog,
    GeneratedImage,
    ImageSpec,
    QualityIssue,
    QualityReport,
    QueryPlan,
    SectionDraft,
    SectionPlan,
    SourceRecord,
    normalize_image_size,
)
from app.schemas.blog import BlogBriefInput, BlogControlRequest, BlogPauseAccepted
from pydantic import ValidationError


def _section(section_id: str, *, words: int = 200, image: bool = False) -> SectionPlan:
    return SectionPlan(
        id=section_id,
        heading=f"Heading {section_id}",
        target_words=words,
        requires_image=image,
    )


def test_brief_cleans_and_deduplicates_lists() -> None:
    brief = BlogBrief(
        topic="How AI is changing analytics",
        keywords=[" AI ", "ai", "Governance", ""],
        must_include=["ROI", "roi"],
        must_avoid=["  hype  ", "hype"],
    )

    assert brief.keywords == ["AI", "Governance"]
    assert brief.must_include == ["ROI"]
    assert brief.must_avoid == ["hype"]
    assert brief.target_word_count == 1200


def test_brief_rejects_short_or_oversized_inputs() -> None:
    with pytest.raises(ValidationError):
        BlogBrief(topic="AI")
    with pytest.raises(ValidationError):
        BlogBrief(topic="A valid topic", target_word_count=100)
    with pytest.raises(ValidationError):
        BlogBrief(topic="A valid topic", language="e")


def test_query_plan_requires_and_deduplicates_queries() -> None:
    plan = QueryPlan(queries=["ai analytics", " AI analytics ", "governance"])
    assert plan.queries == ["ai analytics", "governance"]

    with pytest.raises(ValidationError):
        QueryPlan(queries=["   "])


def test_sources_only_accept_absolute_http_urls_and_derive_domain() -> None:
    source = SourceRecord(id="S1", url="https://www.example.com/report")
    assert source.domain == "example.com"

    for bad in ("ftp://example.com/a", "not-a-url", "javascript:alert(1)"):
        with pytest.raises(ValidationError):
            SourceRecord(id="S1", url=bad)


def test_plan_normalizes_slug_and_rejects_duplicate_sections() -> None:
    plan = BlogPlan(
        title="Analytics in 2026",
        slug="Analytics In 2026!",
        sections=[_section("intro"), _section("body"), _section("close")],
    )
    assert plan.slug == "analytics-in-2026"

    with pytest.raises(ValidationError):
        BlogPlan(
            title="Analytics in 2026",
            sections=[_section("intro"), _section("intro"), _section("close")],
        )


def test_plan_requires_at_least_three_sections() -> None:
    with pytest.raises(ValidationError):
        BlogPlan(title="Too short", sections=[_section("only")])


def test_image_policy_controls_section_and_cover_flags() -> None:
    none = BlogPlan(
        title="Text only",
        image_policy="none",
        sections=[_section("a", image=True), _section("b", image=True), _section("c")],
    )
    assert none.image_required is False
    assert all(section.requires_image is False for section in none.sections)

    cover = BlogPlan(
        title="Cover only",
        image_policy="cover",
        sections=[_section("a"), _section("b"), _section("c")],
    )
    assert cover.image_required is True

    inline = BlogPlan(
        title="Inline only",
        image_policy="inline",
        sections=[_section("a", image=True), _section("b"), _section("c")],
    )
    assert inline.image_required is False
    assert inline.sections[0].requires_image is True


def test_image_size_normalizes_ratios_and_unknown_values() -> None:
    assert normalize_image_size("16:9") == "1344x768"
    assert normalize_image_size("9:16") == "768x1344"
    assert normalize_image_size("1:1") == "1024x1024"
    assert normalize_image_size("1024x1024") == "1024x1024"
    assert normalize_image_size("1920x1080") == "1024x1024"
    assert normalize_image_size(None) == "1024x1024"

    spec = ImageSpec(
        id="img-1",
        prompt="An abstract editorial illustration about data flow",
        size="16:9",
    )
    assert spec.size == "1344x768"

    generated = GeneratedImage(spec_id="img-1", size="9:16")
    assert generated.size == "768x1344"


def test_draft_counts_its_own_words() -> None:
    draft = SectionDraft(
        section_id="intro",
        heading="Intro",
        markdown="A short but valid section body for the article.",
    )
    assert draft.word_count == 9


def test_quality_report_reports_blocking_sections_once() -> None:
    report = QualityReport(
        passed=False,
        issues=[
            QualityIssue(
                code="TOO_SHORT",
                severity="blocking",
                message="Section is under budget.",
                section_id="body",
            ),
            QualityIssue(
                code="NO_CITATION",
                severity="blocking",
                message="A claim needs a source.",
                section_id="body",
            ),
            QualityIssue(
                code="STYLE",
                severity="warning",
                message="Sentence is long.",
                section_id="intro",
            ),
        ],
    )

    assert report.blocking_section_ids() == ["body"]


def test_final_blog_derives_counts_and_falls_back_for_meta() -> None:
    final = FinalBlog(
        title="Final",
        markdown=" ".join(["word"] * 440),
        meta_description="",
    )

    assert final.word_count == 440
    assert final.reading_time_minutes == 2
    assert final.meta_description


def test_api_brief_input_round_trips_to_graph_brief() -> None:
    payload = BlogBriefInput(
        audience="founders",
        tone="practical",
        target_word_count=900,
        keywords=["growth"],
    )
    brief = payload.to_brief("Building a data culture")

    assert isinstance(brief, BlogBrief)
    assert brief.topic == "Building a data culture"
    assert brief.audience == "founders"
    assert brief.tone == "practical"
    assert brief.target_word_count == 900


def test_blog_pause_control_schema_accepts_only_paused_or_idle() -> None:
    paused = BlogPauseAccepted(task_id=None, status="paused", message="Paused by you.")
    idle = BlogPauseAccepted(task_id=None, status="idle", message="Nothing running.")

    assert BlogControlRequest().task_id is None
    assert paused.status == "paused"
    assert idle.status == "idle"
    with pytest.raises(ValidationError):
        BlogPauseAccepted(task_id=None, status="cancelled", message="Stopped by you.")
