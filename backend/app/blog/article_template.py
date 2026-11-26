"""Deterministic renderer for the required blog article format.

The planner and section writers supply the substance, but the final layout is
owned here: title, metadata, introduction, index, numbered subtopics, practical
tips, conclusion, FAQ, final thoughts, article information, SEO information, and
references. Model drift cannot drop or reorder those parts.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from .media import media_uri
from .schemas import (
    BlogBrief,
    BlogPlan,
    GeneratedImage,
    ResearchBundle,
    SectionPlan,
    SeoMetadata,
    TocEntry,
)

TOC_HEADING = "Table of Contents"
REFERENCES_HEADING = "References"
INTRODUCTION_HEADING = "Introduction"
TIPS_HEADING = "Practical Tips and Recommendations"
CONCLUSION_HEADING = "Conclusion"
FAQ_HEADING = "Frequently Asked Questions (FAQs)"
FINAL_HEADING = "Final Thoughts"
ARTICLE_INFO_HEADING = "Article Information"
SEO_INFO_HEADING = "SEO Information"

PLACEHOLDER = "_Section content unavailable._"

_H1 = re.compile(r"^\s{0,3}#\s+(.+?)\s*$", re.MULTILINE)
_H2 = re.compile(r"^\s{0,3}##\s+(.+?)\s*$", re.MULTILINE)
_NUMBER_PREFIX = re.compile(r"^\s*\d+[.)]\s*")
_SPECIAL_HEADINGS = {
    TOC_HEADING.lower(),
    REFERENCES_HEADING.lower(),
    TIPS_HEADING.lower(),
    CONCLUSION_HEADING.lower(),
    FAQ_HEADING.lower(),
    FINAL_HEADING.lower(),
    ARTICLE_INFO_HEADING.lower(),
    SEO_INFO_HEADING.lower(),
}
_INTRO_HEADINGS = {
    "introduction",
    "intro",
    "overview",
    "executive summary",
    "setting the stage",
}
_CONCLUSION_HINTS = (
    "conclusion",
    "takeaway",
    "final thought",
    "summary",
    "closing",
)


@dataclass(frozen=True)
class ArticleSection:
    """One H2 block parsed from a draft."""

    heading: str
    body: str


@dataclass(frozen=True)
class _Layout:
    intro: SectionPlan | None
    main: list[SectionPlan]
    conclusion: SectionPlan | None


def render_article(
    markdown: str,
    plan: BlogPlan | None,
    research: ResearchBundle | None,
    *,
    brief: BlogBrief | None = None,
    seo: SeoMetadata | None = None,
    images: Sequence[GeneratedImage] | None = None,
    generated_at: datetime | None = None,
) -> tuple[str, list[TocEntry]]:
    """Render one complete article in the required order and return its TOC."""

    title = article_title(markdown, plan)
    now = generated_at or datetime.now(UTC)
    source_sections = extract_sections(markdown)
    layout = _layout(plan, source_sections)
    image_list = list(images or [])

    intro_body = _section_body(layout.intro, source_sections)
    if layout.intro is None:
        intro_body = _generated_intro(plan, brief, title, layout.main)
    elif not intro_body:
        intro_body = PLACEHOLDER

    main_blocks: list[tuple[str, str, list[str]]] = []
    for index, section in enumerate(layout.main, start=1):
        body = _section_body(section, source_sections)
        body = _strip_generated_key_points(body)
        body = _with_inline_images(body, section, image_list)
        display = _NUMBER_PREFIX.sub("", section.heading).strip() or section.heading
        main_blocks.append(
            (
                f"{index}. {display}",
                body or PLACEHOLDER,
                _clean_list(section.key_points),
            )
        )

    conclusion_body = _section_body(layout.conclusion, source_sections)
    if layout.conclusion is None:
        conclusion_body = _generated_conclusion(plan, brief, title, layout.main)
    elif not conclusion_body:
        conclusion_body = PLACEHOLDER

    article_info = _article_information(title, plan, brief, seo, now)
    seo_info = _seo_information(title, plan, brief, seo, image_list)
    references = _references(research)
    tips = _tips(layout.main)
    faqs = _faqs(layout.main, main_blocks, plan, brief, title)

    sections: list[tuple[str, str]] = [(INTRODUCTION_HEADING, intro_body)]
    sections.append((TOC_HEADING, ""))
    for heading, body, key_points in main_blocks:
        text = body.strip()
        if key_points:
            text += "\n\n### Key Points\n\n" + "\n".join(f"- {point}" for point in key_points)
        sections.append((heading, text))
    sections.extend(
        [
            (TIPS_HEADING, tips),
            (CONCLUSION_HEADING, conclusion_body),
            (FAQ_HEADING, faqs),
            (FINAL_HEADING, _final_thoughts(plan, brief, title, layout.main)),
            (ARTICLE_INFO_HEADING, article_info),
            (SEO_INFO_HEADING, seo_info),
        ]
    )
    if references:
        sections.append((REFERENCES_HEADING, references))

    toc = _build_toc(sections)
    sections[1] = (TOC_HEADING, _toc_markdown(toc))

    word_count = sum(len(body.split()) for _heading, body in sections)
    reading_time = max(1, round(word_count / 220))
    byline = _byline(now, plan, brief, seo, reading_time)

    lines: list[str] = [f"# {title}", "", byline]
    cover = _cover_block(image_list)
    if cover:
        lines.extend(["", cover])
    for heading, body in sections:
        lines.extend(["", f"## {heading}", ""])
        if body.strip():
            lines.extend([body.strip(), ""])
    return "\n".join(lines).strip() + "\n", toc


def article_title(markdown: str, plan: BlogPlan | None) -> str:
    """Return the planned title, then the draft H1, then a safe fallback."""

    if plan is not None and plan.title.strip():
        return " ".join(plan.title.split())
    match = _H1.search(markdown)
    if match:
        return " ".join(match.group(1).split())
    return "Untitled"


def extract_sections(markdown: str) -> list[ArticleSection]:
    """Parse H2 sections from Markdown, ignoring the H1 and preamble."""

    sections: list[ArticleSection] = []
    heading: str | None = None
    body: list[str] = []
    for line in markdown.splitlines():
        match = _H2.match(line)
        if match:
            if heading is not None:
                sections.append(ArticleSection(heading=heading, body="\n".join(body).strip()))
            heading = match.group(1).strip()
            body = []
            continue
        if heading is not None:
            body.append(line)
    if heading is not None:
        sections.append(ArticleSection(heading=heading, body="\n".join(body).strip()))
    return sections


def normalize_heading(value: str) -> str:
    """Normalize a heading for matching, including numbered template headings."""

    text = _NUMBER_PREFIX.sub("", value.strip())
    text = re.sub(r"^#+\s*", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def planned_headings(plan: BlogPlan | None, source_markdown: str) -> list[str]:
    """Return normalized planned headings the rendered body must contain."""

    if plan is None:
        return [
            normalize_heading(section.heading)
            for section in extract_sections(source_markdown)
            if not _is_special(section.heading)
        ]

    layout = _layout(plan, extract_sections(source_markdown))
    headings: list[str] = []
    if layout.intro is not None:
        headings.append(INTRODUCTION_HEADING)
    headings.extend(section.heading for section in layout.main)
    if layout.conclusion is not None:
        headings.append(CONCLUSION_HEADING)
    return [normalize_heading(heading) for heading in headings]


def sequence_issues(markdown: str, expected_headings: Sequence[str]) -> list[str]:
    """Report structural reasons an article must not be marked ready."""

    sections = extract_sections(markdown)
    issues: list[str] = []
    if not _H1.search(markdown):
        issues.append("missing title")

    non_placeholder = [
        section
        for section in sections
        if section.body.strip()
        and PLACEHOLDER not in section.body
        and not _is_special(section.heading)
    ]
    if not non_placeholder:
        issues.append("missing body sections")

    expected = [normalize_heading(heading) for heading in expected_headings]
    present_expected: list[str] = []
    for heading in expected:
        found = _find_section(sections, heading)
        if found is None:
            issues.append(f"missing section: {heading}")
            continue
        if PLACEHOLDER in found.body:
            issues.append(f"missing section: {heading}")
            continue
        present_expected.append(heading)
    present_actual = [
        normalize_heading(section.heading)
        for section in sections
        if normalize_heading(section.heading) in expected and PLACEHOLDER not in section.body
    ]
    if present_expected and present_expected != present_actual:
        issues.append("sections out of order")

    intro_index = _heading_index(sections, INTRODUCTION_HEADING)
    toc_index = _heading_index(sections, TOC_HEADING)
    references_index = _heading_index(sections, REFERENCES_HEADING)
    main_indices = [
        index
        for index, section in enumerate(sections)
        if not _is_special(section.heading)
        and normalize_heading(section.heading) != normalize_heading(INTRODUCTION_HEADING)
    ]

    if intro_index is None:
        issues.append("missing introduction")
    if toc_index is None:
        issues.append("missing table of contents")
    if intro_index is not None and toc_index is not None and intro_index > toc_index:
        issues.append("introduction must precede table of contents")
    if main_indices and toc_index is not None and toc_index > main_indices[0]:
        issues.append("table of contents must precede body sections")
    if references_index is not None and main_indices and references_index < main_indices[-1]:
        issues.append("references must follow body sections")
    if references_index is not None and toc_index is not None and references_index < toc_index:
        issues.append("references must follow table of contents")
    return issues


def slugify_heading(value: str) -> str:
    """Build the same stable anchor the preview renderer uses.

    Mirrors ``slugifyHeading`` in ``blog-preview-model.ts`` so the backend TOC
    links point at the ids the frontend assigns to rendered headings.
    """

    normalized = unicodedata.normalize("NFKD", value.lower())
    without_marks = "".join(char for char in normalized if not unicodedata.combining(char))
    kept = re.sub(r"[^a-z0-9\s-]", "", without_marks)
    cleaned = re.sub(r"\s+", "-", kept.strip())
    cleaned = re.sub(r"-+", "-", cleaned)
    return cleaned or "section"


def _layout(plan: BlogPlan | None, sections: list[ArticleSection]) -> _Layout:
    if plan is None:
        source_intro = _source_special(sections, intro=True)
        source_conclusion = _source_special(sections, intro=False)
        intro = _synthetic_section(source_intro, "introduction")
        conclusion = _synthetic_section(source_conclusion, "conclusion")
        main = [
            _synthetic_section(section, f"section-{index}")
            for index, section in enumerate(sections, start=1)
            if section is not source_intro
            and section is not source_conclusion
            and not _is_special(section.heading)
            and not _is_intro(section.heading)
        ]
        return _Layout(intro=intro, main=main, conclusion=conclusion)

    intro_plan = next((section for section in plan.sections if _is_intro(section.heading)), None)
    conclusion_plan = next(
        (section for section in reversed(plan.sections) if _is_conclusion(section.heading)),
        None,
    )
    main = [
        section
        for section in plan.sections
        if section is not intro_plan and section is not conclusion_plan
    ]
    if intro_plan is None:
        intro_plan = _synthetic_section(_source_special(sections, intro=True), "introduction")
    if conclusion_plan is None:
        conclusion_plan = _synthetic_section(_source_special(sections, intro=False), "conclusion")
    return _Layout(intro=intro_plan, main=main, conclusion=conclusion_plan)


def _source_special(sections: list[ArticleSection], *, intro: bool) -> ArticleSection | None:
    if intro:
        return next((section for section in sections if _is_intro(section.heading)), None)
    return next(
        (section for section in reversed(sections) if _is_conclusion(section.heading)),
        None,
    )


def _synthetic_section(section: ArticleSection | None, section_id: str) -> SectionPlan | None:
    if section is None:
        return None
    return SectionPlan(
        id=section_id,
        heading=section.heading,
        purpose="",
        target_words=max(60, len(section.body.split())),
        key_points=[],
        must_cite=False,
        requires_image=False,
    )


def _section_body(section: SectionPlan | None, sections: list[ArticleSection]) -> str:
    if section is None:
        return ""
    candidates = [section.heading]
    if _is_intro(section.heading):
        candidates.append(INTRODUCTION_HEADING)
    if _is_conclusion(section.heading):
        candidates.append(CONCLUSION_HEADING)
    for candidate in candidates:
        found = _find_section(sections, candidate)
        if found is None:
            continue
        body = found.body.strip()
        if not body or PLACEHOLDER in body:
            return ""
        return body
    return ""


def _find_section(sections: list[ArticleSection], heading: str) -> ArticleSection | None:
    wanted = normalize_heading(heading)
    for section in sections:
        if normalize_heading(section.heading) == wanted:
            return section
    return None


def _heading_index(sections: list[ArticleSection], heading: str) -> int | None:
    wanted = normalize_heading(heading)
    for index, section in enumerate(sections):
        if normalize_heading(section.heading) == wanted:
            return index
    return None


def _is_intro(heading: str) -> bool:
    return normalize_heading(heading) in _INTRO_HEADINGS


def _is_conclusion(heading: str) -> bool:
    if _is_intro(heading):
        return False
    normalized = normalize_heading(heading)
    return any(hint in normalized for hint in _CONCLUSION_HINTS)


def _is_special(heading: str) -> bool:
    normalized = normalize_heading(heading)
    return normalized in _SPECIAL_HEADINGS or normalized in _INTRO_HEADINGS


def _generated_intro(
    plan: BlogPlan | None,
    brief: BlogBrief | None,
    title: str,
    main: list[SectionPlan],
) -> str:
    audience = (
        (plan.audience if plan else "") or (brief.audience if brief else "") or "business readers"
    )
    focus = ", ".join(section.heading for section in main[:3])
    parts: list[str] = []
    if plan is not None and plan.thesis.strip():
        parts.append(plan.thesis.strip())
    sentence = f"This article examines {title} for {audience}"
    if focus:
        sentence += f", covering {focus}"
    parts.append(sentence + ".")
    parts.append("It also summarizes practical recommendations and answers common questions.")
    return " ".join(parts)


def _generated_conclusion(
    plan: BlogPlan | None,
    brief: BlogBrief | None,
    title: str,
    main: list[SectionPlan],
) -> str:
    audience = (
        (plan.audience if plan else "") or (brief.audience if brief else "") or "business readers"
    )
    parts: list[str] = []
    if plan is not None and plan.thesis.strip():
        parts.append(plan.thesis.strip())
    parts.append(f"The sections above outline the practical considerations for {title}.")
    parts.append(
        f"For {audience}, the next step is to review the key points, agree on ownership, "
        "and apply the recommendations that fit the organization."
    )
    return " ".join(parts)


def _tips(main: list[SectionPlan]) -> str:
    points: list[str] = []
    for section in main:
        points.extend(section.key_points)
    cleaned = _clean_list(points)
    if not cleaned:
        cleaned = [
            f"Review {section.heading.lower()} with the team and assign clear ownership."
            for section in main[:5]
        ]
    if not cleaned:
        cleaned = ["Review the article's main sections and agree on the next practical step."]
    return "\n".join(f"{index}. {point}" for index, point in enumerate(cleaned[:5], start=1))


def _faqs(
    main: list[SectionPlan],
    blocks: list[tuple[str, str, list[str]]],
    plan: BlogPlan | None,
    brief: BlogBrief | None,
    title: str,
) -> str:
    audience = (
        (plan.audience if plan else "") or (brief.audience if brief else "") or "business readers"
    )
    items: list[tuple[str, str]] = []
    for section, (_heading, body, _points) in zip(main, blocks):
        if PLACEHOLDER in body:
            answer = section.purpose or f"The article explains {section.heading.lower()} above."
        else:
            answer = _first_sentences(body) or section.purpose
        if not answer:
            answer = f"The article explains {section.heading.lower()} above."
        items.append((f"What should {audience} know about {section.heading.lower()}?", answer))
        if len(items) >= 4:
            break

    fillers = [
        (
            f"Why does {title} matter?",
            (
                plan.thesis.strip()
                if plan is not None and plan.thesis.strip()
                else f"The article explains the main considerations for {title} above."
            ),
        ),
        (
            "How can teams apply these recommendations?",
            "Start with the practical tips above, assign ownership, and review progress regularly.",
        ),
        (
            "What is the first step?",
            "Review the main sections, identify the most relevant gaps, and agree on one "
            "next action.",
        ),
        (
            "Where can readers find the sources?",
            "The References section lists the sources used for the researched claims in "
            "this article.",
        ),
    ]
    for question, answer in fillers:
        if len(items) >= 4:
            break
        if all(question != existing for existing, _answer in items):
            items.append((question, answer))

    lines: list[str] = []
    for index, (question, answer) in enumerate(items[:4], start=1):
        lines.extend([f"**{index}. {question}**", "", answer.strip(), ""])
    return "\n".join(lines).strip()


def _final_thoughts(
    plan: BlogPlan | None,
    brief: BlogBrief | None,
    title: str,
    main: list[SectionPlan],
) -> str:
    audience = (plan.audience if plan else "") or (brief.audience if brief else "") or "readers"
    focus = ", ".join(section.heading.lower() for section in main[:3])
    if focus:
        return (
            f"For {audience}, the most useful next step is to revisit {focus} and apply "
            "the recommendations that fit the organization. Share the article with colleagues "
            "who own the relevant decisions, and keep the discussion focused on practical action."
        )
    return (
        f"For {audience}, the most useful next step is to apply the recommendations in this "
        f"article to {title} and review progress with the team."
    )


def _article_information(
    title: str,
    plan: BlogPlan | None,
    brief: BlogBrief | None,
    seo: SeoMetadata | None,
    now: datetime,
) -> str:
    keywords = _keywords(plan, brief, seo)
    category = _category(plan, brief, seo)
    published = now.strftime("%B %d, %Y")
    return "\n".join(
        [
            "* Author: InsightFlow AI",
            "* Reviewed By: InsightFlow AI editorial workflow",
            f"* Published Date: {published}",
            f"* Last Updated: {published}",
            f"* Category: {category}",
            f"* Tags: {', '.join(keywords) if keywords else title}",
        ]
    )


def _seo_information(
    title: str,
    plan: BlogPlan | None,
    brief: BlogBrief | None,
    seo: SeoMetadata | None,
    images: Sequence[GeneratedImage],
) -> str:
    keywords = _keywords(plan, brief, seo)
    primary = keywords[0] if keywords else title
    secondary = ", ".join(keywords[1:]) if len(keywords) > 1 else "Not specified"
    description = (
        (seo.meta_description if seo else "")
        or (plan.meta_description if plan else "")
        or f"A practical guide to {title}."
    )
    slug = (seo.slug if seo else "") or (plan.slug if plan else "") or slugify_heading(title)
    meta_title = (seo.meta_title if seo else "") or title
    alt_text = next(
        (image.alt_text for image in images if image.alt_text),
        f"Editorial illustration for {title}",
    )
    return "\n".join(
        [
            f"* SEO Title: {meta_title}",
            f"* Meta Description: {description}",
            f"* URL Slug: {slug}",
            f"* Primary Keyword: {primary}",
            f"* Secondary Keywords: {secondary}",
            f"* Featured Image Alt Text: {alt_text}",
        ]
    )


def _byline(
    now: datetime,
    plan: BlogPlan | None,
    brief: BlogBrief | None,
    seo: SeoMetadata | None,
    reading_time: int,
) -> str:
    published = now.strftime("%B %d, %Y")
    return (
        f"*Published: {published} · Last Updated: {published} · "
        f"Author: InsightFlow AI · Category: {_category(plan, brief, seo)} · "
        f"Reading Time: {reading_time} min read*"
    )


def _category(plan: BlogPlan | None, brief: BlogBrief | None, seo: SeoMetadata | None) -> str:
    headings = (
        {normalize_heading(section.heading) for section in plan.sections}
        if plan is not None
        else set()
    )
    for keyword in _keywords(plan, brief, seo):
        if normalize_heading(keyword) not in headings:
            return keyword[:80].title()
    return "Business Strategy"


def _keywords(plan: BlogPlan | None, brief: BlogBrief | None, seo: SeoMetadata | None) -> list[str]:
    values: list[str] = []
    for source in (
        seo.keywords if seo else [],
        plan.seo_keywords if plan else [],
        brief.keywords if brief else [],
    ):
        values.extend(source)
    return _clean_list(values)[:8]


def _references(research: ResearchBundle | None) -> str:
    if research is None or not research.sources:
        return ""
    lines: list[str] = []
    for source in research.sources:
        label = " ".join((source.title or source.domain or source.url).split())
        lines.append(f"- **[{source.id}]** {label} — {source.url}")
    return "\n".join(lines)


def _cover_block(images: Sequence[GeneratedImage]) -> str:
    for image in images:
        if image.role == "cover" and image.status == "ready" and image.image_id:
            return _image_block(image)
    return ""


def _with_inline_images(body: str, section: SectionPlan, images: Sequence[GeneratedImage]) -> str:
    text = body.strip()
    for image in images:
        if image.role != "inline" or image.status != "ready" or not image.image_id:
            continue
        if not _image_matches_section(image, section):
            continue
        uri = media_uri(image.image_id)
        if uri in text:
            continue
        block = _image_block(image)
        text = f"{text}\n\n{block}" if text else block
    return text


def _image_matches_section(image: GeneratedImage, section: SectionPlan) -> bool:
    if image.section_id:
        return image.section_id == section.id
    if not image.anchor:
        return False
    anchor = normalize_heading(image.anchor)
    heading = normalize_heading(section.heading)
    return anchor == heading or anchor in heading or heading in anchor


def _image_block(image: GeneratedImage) -> str:
    alt = " ".join((image.alt_text or "Article illustration").split()).replace('"', "'")
    caption = " ".join(image.caption.split()).replace('"', "'")
    block = f"![{alt}]({media_uri(image.image_id or '')}"
    if caption:
        block += f' "{caption}"'
    block += ")"
    if caption:
        block += f"\n\n*{caption}*"
    return block


def _build_toc(sections: Iterable[tuple[str, str]]) -> list[TocEntry]:
    entries: list[TocEntry] = []
    used: set[str] = set()
    for heading, _body in sections:
        if normalize_heading(heading) in {
            normalize_heading(TOC_HEADING),
            normalize_heading(REFERENCES_HEADING),
        }:
            continue
        clean = " ".join(heading.split()).strip()
        if not clean:
            continue
        base = slugify_heading(clean)
        anchor = base
        suffix = 2
        while anchor in used:
            anchor = f"{base}-{suffix}"
            suffix += 1
        used.add(anchor)
        entries.append(TocEntry(level=2, heading=clean, anchor=anchor))
    return entries


def _toc_markdown(toc: list[TocEntry]) -> str:
    lines: list[str] = []
    for index, entry in enumerate(toc, start=1):
        label = _NUMBER_PREFIX.sub("", entry.heading).strip()
        lines.append(f"{index}. [{label}](#{entry.anchor})")
    return "\n".join(lines)


def _strip_generated_key_points(body: str) -> str:
    lines = body.splitlines()
    kept: list[str] = []
    skipping = False
    for line in lines:
        if line.strip().lower() in {"### key points", "### why is it important?", "### benefits"}:
            skipping = True
            continue
        if skipping and line.startswith("### "):
            skipping = False
        if not skipping:
            kept.append(line)
    return "\n".join(kept).strip()


def _first_sentences(text: str, count: int = 2) -> str:
    plain = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    plain = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", plain)
    sentences = re.split(r"(?<=[.!?])\s+", plain.strip())
    answer = " ".join(sentence for sentence in sentences[:count] if sentence).strip()
    return answer[:360].rstrip()


def _clean_list(values: Iterable[str]) -> list[str]:
    cleaned: list[str] = []
    for value in values:
        item = " ".join(str(value).split()).strip()
        if item and item.lower() not in {entry.lower() for entry in cleaned}:
            cleaned.append(item[:240])
    return cleaned


__all__ = [
    "ARTICLE_INFO_HEADING",
    "CONCLUSION_HEADING",
    "FAQ_HEADING",
    "FINAL_HEADING",
    "INTRODUCTION_HEADING",
    "PLACEHOLDER",
    "REFERENCES_HEADING",
    "SEO_INFO_HEADING",
    "TIPS_HEADING",
    "TOC_HEADING",
    "ArticleSection",
    "article_title",
    "extract_sections",
    "normalize_heading",
    "planned_headings",
    "render_article",
    "sequence_issues",
    "slugify_heading",
]
