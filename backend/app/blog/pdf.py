"""Deterministic Markdown-to-PDF renderer for generated blog articles.

The analysis exports use a Helvetica-only writer that cannot embed images or
non-Latin text. Blog PDFs need a cover, table of contents, clickable references,
and generated illustrations, so this module renders with fpdf2 and the bundled
DejaVu fonts.
"""

from __future__ import annotations

import io
import logging
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.errors import FPDFException
from fpdf.fonts import FontFace
from PIL import Image

logger = logging.getLogger(__name__)

FONT_FAMILY = "DejaVu"
MONO_FONT_FAMILY = "DejaVuMono"
FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_FONT_FILES = {
    "": "DejaVuSans.ttf",
    "B": "DejaVuSans-Bold.ttf",
    "I": "DejaVuSans-Oblique.ttf",
    "BI": "DejaVuSans-BoldOblique.ttf",
}
_MONO_FONT_FILE = "DejaVuSansMono.ttf"
_PAGE_WIDTH = 210.0
_PAGE_HEIGHT = 297.0
_MARGIN = 20.0
_CONTENT_WIDTH = _PAGE_WIDTH - 2 * _MARGIN
_FALLBACK_DATE = datetime(2024, 1, 1, tzinfo=UTC)
_MAX_IMAGE_HEIGHT = 150.0
_HEADING_PATTERN = re.compile(r"^(#{1,4})\s+(.+)$")
_IMAGE_PATTERN = re.compile(r"^!\[(.*?)\]\((\S+?)(?:\s+\"[^\"]*\")?\)\s*$")
_BULLET_PATTERN = re.compile(r"^\s*[-*+]\s+(.+)$")
_ORDERED_PATTERN = re.compile(r"^\s*\d+[.)]\s+(.+)$")
_QUOTE_PATTERN = re.compile(r"^\s*>\s?(.*)$")
_RULE_PATTERN = re.compile(r"^\s*([-*_])\1{2,}\s*$")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_INTERNAL_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\((#[^)]*)\)")
_SINGLE_STAR_EMPHASIS = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_SINGLE_UNDERSCORE_EMPHASIS = re.compile(r"(?<![_\w])_(?!_)(.+?)(?<!_)_(?![_\w])")
_INLINE_CODE = re.compile(r"`([^`]+)`")
_CONTROL_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class BlogPdfError(RuntimeError):
    """The blog PDF cannot be rendered from the current installation."""


@dataclass
class Block:
    """One parsed Markdown block."""

    kind: str
    text: str = ""
    level: int = 0
    items: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    alt: str = ""
    uri: str = ""


@dataclass(frozen=True)
class TocEntry:
    level: int
    heading: str
    page: int


def build_blog_pdf(
    document: Any,
    sources: Iterable[Any] | None = None,
    images: Iterable[Any] | None = None,
    image_bytes_resolver: Callable[[str], bytes | None] | None = None,
    *,
    author: str = "InsightFlow AI",
) -> bytes:
    """Render a finished blog into a private PDF."""

    title = _text(_get(document, "title")) or "Untitled article"
    markdown = _text(_get(document, "markdown"))
    meta_description = _text(_get(document, "meta_description")) or _text(
        _get(_get(document, "seo"), "meta_description")
    )
    mode = _text(_get(document, "mode")) or "direct"
    word_count = _int(_get(document, "word_count"))
    reading_time = _int(_get(document, "reading_time_minutes"))
    generated_at = _datetime(_get(document, "generated_at"))

    image_rows = list(images or [])
    source_rows = list(sources or [])
    blocks = _drop_repeated_title(parse_markdown(markdown), title)
    blocks = _drop_toc_blocks(blocks)
    if source_rows:
        # The renderer below owns the References section, so drop the Markdown
        # copy to avoid printing the list twice.
        blocks = _drop_references_blocks(blocks)
    cover = _cover_image(image_rows)
    resolver = image_bytes_resolver or (lambda _key: None)

    def compose(pdf: _BlogPdf, toc: list[TocEntry], *, collect: bool) -> None:
        _render_cover(
            pdf,
            title=title,
            subtitle=meta_description,
            mode=mode,
            word_count=word_count,
            reading_time=reading_time,
            generated_at=generated_at,
            cover=cover,
            resolver=resolver,
        )
        if toc:
            _render_toc(pdf, toc)
            pdf.add_page()
        for block in blocks:
            _render_block(pdf, block, resolver, collect_headings=collect)
        _render_references(pdf, source_rows)

    # Pass 1 mirrors the final document exactly — cover, contents and
    # references included — so the page numbers it records already account for
    # running headers, page breaks and the TOC's own pages.
    toc_stub = [
        TocEntry(level=block.level, heading=block.text, page=0)
        for block in blocks
        if block.kind == "heading" and block.level <= 3
    ]
    probe = _new_pdf(title, author, generated_at)
    compose(probe, toc_stub, collect=True)
    collected = list(probe.headings)

    pdf = _new_pdf(title, author, generated_at)
    compose(pdf, collected or toc_stub, collect=False)
    pdf.alias_nb_pages()
    return bytes(pdf.output())


def parse_markdown(markdown: str) -> list[Block]:
    """Parse the Markdown subset the article writer is allowed to produce."""

    lines = _CONTROL_PATTERN.sub("", (markdown or "").replace("\r\n", "\n")).split("\n")
    blocks: list[Block] = []
    paragraph: list[str] = []
    index = 0

    def flush_paragraph() -> None:
        if paragraph:
            text = " ".join(part.strip() for part in paragraph if part.strip())
            if text:
                blocks.append(Block(kind="paragraph", text=_inline_text(text)))
            paragraph.clear()

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if stripped.startswith("```"):
            flush_paragraph()
            fence: list[str] = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                fence.append(lines[index])
                index += 1
            while fence and not fence[-1].strip():
                fence.pop()
            blocks.append(Block(kind="code", text="\n".join(fence)))
            index += 1
            continue

        if not stripped:
            flush_paragraph()
            index += 1
            continue

        heading = _HEADING_PATTERN.match(stripped)
        if heading:
            flush_paragraph()
            blocks.append(
                Block(
                    kind="heading",
                    text=_inline_text(heading.group(2).strip()),
                    level=len(heading.group(1)),
                )
            )
            index += 1
            continue

        image = _IMAGE_PATTERN.match(stripped)
        if image:
            flush_paragraph()
            blocks.append(
                Block(kind="image", alt=image.group(1).strip(), uri=image.group(2).strip())
            )
            index += 1
            continue

        if _RULE_PATTERN.match(stripped):
            flush_paragraph()
            blocks.append(Block(kind="rule"))
            index += 1
            continue

        if (
            stripped.startswith("|")
            and index + 1 < len(lines)
            and _TABLE_SEPARATOR.match(lines[index + 1])
        ):
            flush_paragraph()
            rows: list[list[str]] = [_split_row(stripped)]
            index += 2
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append(_split_row(lines[index].strip()))
                index += 1
            blocks.append(Block(kind="table", rows=rows))
            continue

        quote = _QUOTE_PATTERN.match(line)
        if quote:
            flush_paragraph()
            quote_lines: list[str] = [quote.group(1).strip()]
            index += 1
            while index < len(lines):
                follow = _QUOTE_PATTERN.match(lines[index])
                if not follow:
                    break
                quote_lines.append(follow.group(1).strip())
                index += 1
            blocks.append(Block(kind="quote", text=_inline_text(" ".join(quote_lines))))
            continue

        bullet = _BULLET_PATTERN.match(line)
        if bullet:
            flush_paragraph()
            items: list[str] = [bullet.group(1).strip()]
            index += 1
            while index < len(lines):
                follow = _BULLET_PATTERN.match(lines[index])
                if not follow:
                    break
                items.append(follow.group(1).strip())
                index += 1
            blocks.append(Block(kind="bullets", items=[_inline_text(item) for item in items]))
            continue

        ordered = _ORDERED_PATTERN.match(line)
        if ordered:
            flush_paragraph()
            items = [ordered.group(1).strip()]
            index += 1
            while index < len(lines):
                follow = _ORDERED_PATTERN.match(lines[index])
                if not follow:
                    break
                items.append(follow.group(1).strip())
                index += 1
            blocks.append(Block(kind="ordered", items=[_inline_text(item) for item in items]))
            continue

        paragraph.append(stripped)
        index += 1

    flush_paragraph()
    return blocks


class _BlogPdf(FPDF):
    """FPDF subclass with blog metadata, headings, header and footer."""

    def __init__(self, title: str, author: str, created: datetime) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.blog_title = title
        self.headings: list[TocEntry] = []
        self.set_margins(_MARGIN, _MARGIN, _MARGIN)
        self.set_auto_page_break(auto=True, margin=_MARGIN)
        self.set_title(title)
        self.set_author(author)
        self.set_creator("InsightFlow AI Blog")
        self.set_producer("InsightFlow AI")
        self.set_creation_date(created)
        for filename in (*_FONT_FILES.values(), _MONO_FONT_FILE):
            if not (FONT_DIR / filename).is_file():
                raise BlogPdfError(f"Blog PDF font is missing: {filename}")
        for style, filename in _FONT_FILES.items():
            self.add_font(FONT_FAMILY, style, str(FONT_DIR / filename))
        self.add_font(MONO_FONT_FAMILY, "", str(FONT_DIR / _MONO_FONT_FILE))

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font(FONT_FAMILY, "", 8)
        self.set_text_color(130, 130, 130)
        self.cell(0, 6, _clip(self.blog_title, 90), align="R")
        self.ln(8)
        self.set_text_color(0, 0, 0)

    def footer(self) -> None:
        if self.page_no() == 1:
            return
        self.set_y(-14)
        self.set_font(FONT_FAMILY, "", 8)
        self.set_text_color(130, 130, 130)
        self.cell(0, 6, f"InsightFlow AI  ·  Page {self.page_no()} of {{nb}}", align="C")
        self.set_text_color(0, 0, 0)


def _new_pdf(title: str, author: str, created: datetime) -> _BlogPdf:
    return _BlogPdf(title, author, created)


def _render_cover(
    pdf: _BlogPdf,
    *,
    title: str,
    subtitle: str,
    mode: str,
    word_count: int,
    reading_time: int,
    generated_at: datetime,
    cover: Any | None,
    resolver: Callable[[str], bytes | None],
) -> None:
    pdf.add_page()
    pdf.set_y(_MARGIN + 6)
    pdf.set_font(FONT_FAMILY, "B", 9)
    pdf.set_text_color(94, 108, 132)
    pdf.cell(0, 6, "INSIGHTFLOW AI  ·  BLOG")
    pdf.ln(16)

    pdf.set_text_color(20, 24, 32)
    pdf.set_font(FONT_FAMILY, "B", 26)
    pdf.multi_cell(0, 12, title, align="LEFT")
    pdf.ln(4)

    if subtitle:
        pdf.set_font(FONT_FAMILY, "", 11.5)
        pdf.set_text_color(82, 88, 100)
        pdf.multi_cell(0, 6.4, subtitle, align="LEFT")
        pdf.ln(6)

    content = _image_bytes(cover, resolver) if cover is not None else None
    if content:
        available = max(40.0, _PAGE_HEIGHT - _MARGIN - 58 - pdf.get_y())
        _draw_image(
            pdf,
            content,
            caption=_text(_get(cover, "caption")),
            max_height=min(105.0, available),
        )
        pdf.ln(4)

    pdf.set_y(max(pdf.get_y() + 6, _PAGE_HEIGHT - 58))
    pdf.set_draw_color(210, 214, 222)
    pdf.line(_MARGIN, pdf.get_y(), _PAGE_WIDTH - _MARGIN, pdf.get_y())
    pdf.ln(6)
    pdf.set_font(FONT_FAMILY, "", 9.5)
    pdf.set_text_color(110, 116, 128)
    descriptor = " · ".join(
        part
        for part in (
            "Research-backed" if mode == "research" else "Editorial",
            f"{word_count:,} words" if word_count else "",
            f"{reading_time} min read" if reading_time else "",
            generated_at.strftime("%B %d, %Y"),
        )
        if part
    )
    pdf.multi_cell(0, 5.5, descriptor, align="LEFT")


def _render_toc(pdf: _BlogPdf, entries: list[TocEntry]) -> None:
    pdf.add_page()
    pdf.set_font(FONT_FAMILY, "B", 18)
    pdf.set_text_color(20, 24, 32)
    pdf.cell(0, 10, "Contents")
    pdf.ln(14)
    pdf.set_font(FONT_FAMILY, "", 10.5)
    pdf.set_text_color(40, 44, 52)
    for entry in entries:
        indent = max(0, entry.level - 1) * 7.0
        pdf.set_x(_MARGIN + indent)
        available = _CONTENT_WIDTH - indent - 16
        pdf.cell(available, 7.2, _clip(entry.heading, 92))
        pdf.cell(16, 7.2, str(entry.page), align="R")
        pdf.ln(7.2)


def _render_block(
    pdf: _BlogPdf,
    block: Block,
    resolver: Callable[[str], bytes | None],
    *,
    collect_headings: bool,
) -> None:
    if block.kind == "heading":
        _render_heading(pdf, block, collect_headings=collect_headings)
    elif block.kind == "paragraph":
        _paragraph(pdf, block.text)
    elif block.kind in {"bullets", "ordered"}:
        _render_list(pdf, block)
    elif block.kind == "quote":
        _render_quote(pdf, block.text)
    elif block.kind == "code":
        _render_code(pdf, block.text)
    elif block.kind == "table":
        _render_table(pdf, block.rows)
    elif block.kind == "rule":
        _render_rule(pdf)
    elif block.kind == "image":
        content = _resolve_image(resolver, block.uri)
        if content:
            _draw_image(pdf, content, caption=block.alt)
        else:
            logger.warning("blog pdf skipped missing image uri=%s", block.uri[:80])


def _render_heading(pdf: _BlogPdf, block: Block, *, collect_headings: bool) -> None:
    level = block.level
    if level == 1:
        size, before, after = 18.0, 8.0, 4.0
    elif level == 2:
        size, before, after = 14.0, 7.0, 3.0
    else:
        size, before, after = 11.5, 5.0, 2.0
    _ensure_space(pdf, before + size * 0.6 + after)
    pdf.ln(before)
    if collect_headings:
        if level <= 3:
            pdf.headings.append(TocEntry(level=level, heading=block.text, page=pdf.page_no()))
    pdf.set_font(FONT_FAMILY, "B", size)
    pdf.set_text_color(20, 24, 32)
    pdf.multi_cell(0, size * 0.5, block.text, align="LEFT")
    pdf.ln(after)


def _paragraph(pdf: _BlogPdf, text: str) -> None:
    _ensure_space(pdf, 12)
    pdf.set_font(FONT_FAMILY, "", 10.5)
    pdf.set_text_color(38, 42, 50)
    _multi_markdown(pdf, text, line_height=5.8)
    pdf.ln(3.2)


def _render_list(pdf: _BlogPdf, block: Block) -> None:
    pdf.set_font(FONT_FAMILY, "", 10.5)
    pdf.set_text_color(38, 42, 50)
    for position, item in enumerate(block.items, start=1):
        _ensure_space(pdf, 9)
        marker = f"{position}." if block.kind == "ordered" else "•"
        pdf.set_x(_MARGIN + 2)
        pdf.cell(6, 5.8, marker)
        _multi_markdown(pdf, item, line_height=5.8)
        pdf.ln(1.2)
    pdf.ln(2)


def _render_quote(pdf: _BlogPdf, text: str) -> None:
    _ensure_space(pdf, 16)
    top = pdf.get_y()
    pdf.set_font(FONT_FAMILY, "I", 10.5)
    pdf.set_text_color(80, 86, 98)
    pdf.set_x(_MARGIN + 6)
    _multi_markdown(pdf, text, line_height=5.8, width=_CONTENT_WIDTH - 10)
    pdf.ln(2)
    pdf.set_draw_color(196, 202, 214)
    pdf.line(_MARGIN + 1.5, top + 1, _MARGIN + 1.5, max(pdf.get_y() - 2, top + 3))


def _render_code(pdf: _BlogPdf, text: str) -> None:
    lines = text.splitlines() or [""]
    height = 4 + len(lines) * 4.6
    _ensure_space(pdf, min(height, 220))
    pdf.set_fill_color(243, 244, 247)
    pdf.set_text_color(48, 52, 60)
    pdf.set_font(MONO_FONT_FAMILY, "", 8.0)
    pdf.multi_cell(
        _CONTENT_WIDTH,
        4.6,
        "\n".join(_clip(line, 120) for line in lines),
        fill=True,
        padding=2,
    )
    pdf.ln(3)


def _render_table(pdf: _BlogPdf, rows: list[list[str]]) -> None:
    if not rows:
        return
    width = max(len(row) for row in rows)
    normalized = [row + [""] * (width - len(row)) for row in rows]
    _ensure_space(pdf, 18)
    pdf.set_font(FONT_FAMILY, "", 9)
    pdf.set_text_color(38, 42, 50)
    try:
        with pdf.table(
            line_height=5,
            text_align="LEFT",
            width=_CONTENT_WIDTH,
            headings_style=FontFace(emphasis="BOLD", fill_color=(240, 241, 244)),
        ) as table:
            for row in normalized:
                cells = table.row()
                for value in row:
                    cells.cell(_clip(_inline_text(value), 80))
    except FPDFException:
        logger.debug("blog pdf table fallback", exc_info=False)
        for row in normalized:
            _paragraph(pdf, " | ".join(row))
    pdf.ln(3)


def _render_rule(pdf: _BlogPdf) -> None:
    _ensure_space(pdf, 8)
    pdf.ln(2)
    pdf.set_draw_color(218, 221, 228)
    y = pdf.get_y()
    pdf.line(_MARGIN, y, _PAGE_WIDTH - _MARGIN, y)
    pdf.ln(5)


def _render_references(pdf: _BlogPdf, sources: list[Any]) -> None:
    if not sources:
        return
    pdf.add_page()
    pdf.set_font(FONT_FAMILY, "B", 16)
    pdf.set_text_color(20, 24, 32)
    pdf.cell(0, 9, "References")
    pdf.ln(12)
    for position, source in enumerate(sources, start=1):
        title = _text(_get(source, "title")) or _text(_get(source, "domain")) or "Source"
        url = _text(_get(source, "url"))
        domain = _text(_get(source, "domain"))
        credibility = _text(_get(source, "credibility"))
        published = _date_label(_get(source, "published_at"))
        accessed = _date_label(_get(source, "accessed_at"))
        _ensure_space(pdf, 14)
        pdf.set_font(FONT_FAMILY, "B", 9.5)
        pdf.set_text_color(40, 44, 52)
        source_key = _text(_get(source, "id"))
        marker = f"[{source_key}]" if source_key else f"[{position}]"
        pdf.multi_cell(
            0, 5.2, f"{marker} {_clip(title, 140)}", align="LEFT", new_x="LMARGIN", new_y="NEXT"
        )
        pdf.set_font(FONT_FAMILY, "", 8.8)
        pdf.set_text_color(70, 90, 130)
        label = url or domain
        if label:
            try:
                pdf.multi_cell(
                    0,
                    4.8,
                    f"{label} ({domain})" if domain else label,
                    link=url or None,
                    align="LEFT",
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
            except FPDFException:
                pdf.multi_cell(0, 4.8, label, align="LEFT", new_x="LMARGIN", new_y="NEXT")
        details = " · ".join(
            part
            for part in (
                f"Published {published}" if published else "",
                f"Accessed {accessed}" if accessed else "",
                f"Credibility: {credibility}" if credibility else "",
            )
            if part
        )
        if details:
            pdf.set_font(FONT_FAMILY, "", 8)
            pdf.set_text_color(130, 134, 142)
            pdf.multi_cell(0, 4.6, _clip(details, 160), align="LEFT", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2.4)


def _draw_image(
    pdf: _BlogPdf,
    content: bytes,
    *,
    caption: str,
    max_height: float = _MAX_IMAGE_HEIGHT,
) -> bool:
    try:
        with Image.open(io.BytesIO(content)) as image:
            width_px, height_px = image.size
    except Exception:
        logger.warning("blog pdf skipped invalid image bytes", exc_info=False)
        return False
    if width_px <= 0 or height_px <= 0:
        return False
    width_mm = min(_CONTENT_WIDTH, 155.0)
    height_mm = width_mm * height_px / width_px
    if height_mm > max_height:
        height_mm = max_height
        width_mm = height_mm * width_px / height_px
    caption_height = 6.5 if caption else 0.0
    _ensure_space(pdf, height_mm + caption_height + 4)
    x = _MARGIN + (_CONTENT_WIDTH - width_mm) / 2
    try:
        pdf.image(io.BytesIO(content), x=x, w=width_mm, h=height_mm)
    except Exception:
        logger.warning("blog pdf could not embed image", exc_info=False)
        return False
    pdf.ln(2)
    if caption:
        pdf.set_font(FONT_FAMILY, "I", 8.5)
        pdf.set_text_color(120, 124, 134)
        pdf.set_x(x)
        pdf.multi_cell(width_mm, 4.6, _clip(caption, 160), align="C")
    pdf.ln(3)
    return True


def _multi_markdown(
    pdf: _BlogPdf,
    text: str,
    *,
    line_height: float,
    width: float | None = None,
) -> None:
    converted = _fpdf_markdown(text)
    try:
        pdf.multi_cell(width or 0, line_height, converted, markdown=True)
    except FPDFException:
        # An unbalanced marker from the model must never break the export.
        pdf.multi_cell(width or 0, line_height, _strip_markdown(text))


def _fpdf_markdown(text: str) -> str:
    """Translate standard inline Markdown into the dialect fpdf2 parses.

    fpdf2 uses ``__emphasis__`` for italics, while article Markdown uses single
    ``*`` or ``_`` markers. Link targets are left untouched so underscores and
    asterisks inside URLs survive.
    """

    pieces: list[str] = []
    last = 0
    for match in _LINK_PATTERN.finditer(text):
        pieces.append(_emphasis_markup(text[last : match.start()]))
        pieces.append(f"[{_emphasis_markup(match.group(1))}]({match.group(2)})")
        last = match.end()
    pieces.append(_emphasis_markup(text[last:]))
    return "".join(pieces)


def _emphasis_markup(text: str) -> str:
    without_code = _INLINE_CODE.sub(r"\1", text)
    italicised = _SINGLE_STAR_EMPHASIS.sub(r"__\1__", without_code)
    return _SINGLE_UNDERSCORE_EMPHASIS.sub(r"__\1__", italicised)


def _ensure_space(pdf: _BlogPdf, needed: float) -> None:
    if pdf.get_y() + needed > _PAGE_HEIGHT - _MARGIN:
        pdf.add_page()


def _split_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _inline_text(text: str) -> str:
    """Flatten internal anchors and drop inline image tags from prose."""

    def replace_internal_link(match: re.Match[str]) -> str:
        return match.group(1).strip()

    def replace_image(match: re.Match[str]) -> str:
        alt = match.group(1).strip()
        return alt or ""

    without_anchors = _INTERNAL_LINK_PATTERN.sub(replace_internal_link, text)
    return re.sub(r"!\[(.*?)\]\([^)]*\)", replace_image, without_anchors).strip()


def _strip_markdown(text: str) -> str:
    plain = _LINK_PATTERN.sub(r"\1", text)
    return plain.replace("**", "").replace("*", "").replace("`", "")


def _cover_image(images: list[Any]) -> Any | None:
    usable = [image for image in images if _text(_get(image, "status")) != "failed"]
    for image in usable:
        if _text(_get(image, "role")) == "cover":
            return image
    return usable[0] if usable else None


def _drop_repeated_title(blocks: list[Block], title: str) -> list[Block]:
    """Skip a leading H1 that merely repeats the cover title."""

    if blocks and blocks[0].kind == "heading" and blocks[0].level == 1:
        if _heading_key(blocks[0].text) == _heading_key(title):
            return blocks[1:]
    return blocks


def _drop_references_blocks(blocks: list[Block]) -> list[Block]:
    """Remove a Markdown References section rendered separately from sources."""

    for index, block in enumerate(blocks):
        if (
            block.kind == "heading"
            and block.level <= 2
            and _heading_key(block.text) == _heading_key("References")
        ):
            end = index + 1
            while end < len(blocks):
                follow = blocks[end]
                if follow.kind == "heading" and follow.level <= 2:
                    break
                end += 1
            return blocks[:index] + blocks[end:]
    return blocks


def _drop_toc_blocks(blocks: list[Block]) -> list[Block]:
    """Remove a Markdown TOC duplicated by the renderer's own Contents page."""

    toc_titles = {_heading_key("Table of Contents"), _heading_key("Contents")}
    for index, block in enumerate(blocks):
        if block.kind == "heading" and block.level <= 2 and _heading_key(block.text) in toc_titles:
            end = index + 1
            while end < len(blocks):
                follow = blocks[end]
                if follow.kind == "heading" and follow.level <= 2:
                    break
                end += 1
            return blocks[:index] + blocks[end:]
    return blocks


def _heading_key(value: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", value.casefold()).split())


def _resolve_image(resolver: Callable[[str], bytes | None], key: str) -> bytes | None:
    if not key:
        return None
    try:
        return resolver(key)
    except Exception:
        logger.warning("blog pdf image resolver failed", exc_info=False)
        return None


def _image_bytes(image: Any, resolver: Callable[[str], bytes | None]) -> bytes | None:
    for key in (
        _text(_get(image, "uri")),
        _text(_get(image, "image_id")),
        _text(_get(image, "id")),
        _text(_get(image, "storage_path")),
    ):
        if key:
            content = _resolve_image(resolver, key)
            if content:
                return content
    return None


def _get(value: Any, key: str) -> Any:
    if value is None:
        return None
    if isinstance(value, dict):
        return value.get(key)
    return getattr(value, key, None)


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return int(value)


def _datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
        except ValueError:
            pass
    return _FALLBACK_DATE


def _date_label(value: Any) -> str:
    """Render a source date as a short, stable label."""

    if isinstance(value, datetime):
        return value.strftime("%B %d, %Y")
    if isinstance(value, date):
        return value.strftime("%B %d, %Y")
    return _text(value)[:40]


def _clip(value: str, limit: int) -> str:
    text = " ".join(_text(value).split())
    return text if len(text) <= limit else text[: max(0, limit - 1)].rstrip() + "…"


__all__ = (
    "BlogPdfError",
    "Block",
    "TocEntry",
    "build_blog_pdf",
    "parse_markdown",
)
