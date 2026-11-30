"""Unit tests for the blog Markdown-to-PDF renderer.

Every test renders real PDF bytes in memory and inspects them with pypdf, so
nothing here touches storage or the network.
"""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime
from typing import Any

import pytest
from app.blog.pdf import Block, BlogPdfError, TocEntry, build_blog_pdf, parse_markdown
from app.blog.schemas import FinalBlog, GeneratedImage, SourceRecord
from PIL import Image
from pypdf import PdfReader

SAMPLE = """# Foundation

Analytics teams need a shared definition of truth before they can automate
decisions. This paragraph has an em dash — and curly quotes “like these”.

## Governance

A practical operating model with **bold** emphasis and *italic* emphasis, plus a
[reference link](https://example.com/reading).

- first bullet
- second bullet

1. first ordered item
2. second ordered item

> A quoted observation from an operator.

```python
print("code stays monospaced")
```

| Metric | Meaning |
| --- | --- |
| Margin | Revenue minus cost |

## Measurement

### Subsection

Closing paragraph with a timestamp and a summary.
"""

IMAGE_MARKDOWN = """# Visual article

Intro paragraph.

## Gallery

![A generated illustration](blog-media://img-1)

Closing paragraph.
"""


def _png(color: str = "teal", size: tuple[int, int] = (600, 400)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def _document(markdown: str = SAMPLE, **overrides: Any) -> FinalBlog:
    values: dict[str, Any] = {
        "title": "Test Title",
        "markdown": markdown,
        "meta_description": "A subtitle for the cover",
        "mode": "research",
        "generated_at": datetime(2026, 5, 1, 10, 0, tzinfo=UTC),
    }
    values.update(overrides)
    return FinalBlog(**values)


def _reader(data: bytes) -> PdfReader:
    return PdfReader(io.BytesIO(data))


def _pages(data: bytes) -> list[str]:
    return [" ".join((page.extract_text() or "").split()) for page in _reader(data).pages]


def _image_count(data: bytes) -> int:
    return sum(len(page.images) for page in _reader(data).pages)


def _page_with(pages: list[str], needle: str, *, start: int = 0) -> int:
    for index in range(start, len(pages)):
        if needle in pages[index]:
            return index
    raise AssertionError(f"{needle!r} was not found from page {start + 1}")


def _annotation_uris(data: bytes) -> set[str]:
    uris: set[str] = set()
    for page in _reader(data).pages:
        for annotation in page.get("/Annots", []):
            action = annotation.get_object().get("/A")
            if action is not None:
                action = action.get_object() if hasattr(action, "get_object") else action
                uri = action.get("/URI")
                if uri:
                    uris.add(str(uri))
    return uris


def test_pdf_has_a_header_and_nontrivial_size() -> None:
    data = build_blog_pdf(_document())

    assert data.startswith(b"%PDF-")
    assert data.rstrip().endswith(b"%%EOF")
    assert len(data) > 5_000
    assert len(_reader(data).pages) >= 3


def test_output_is_deterministic_for_identical_inputs() -> None:
    document = _document()

    assert build_blog_pdf(document) == build_blog_pdf(document)


def test_cover_page_carries_title_subtitle_and_metadata() -> None:
    pages = _pages(build_blog_pdf(_document()))

    assert "Test Title" in pages[0]
    assert "A subtitle for the cover" in pages[0]
    assert "Research-backed" in pages[0]
    assert "May 01, 2026" in pages[0]


def test_contents_is_its_own_page_and_lists_every_section() -> None:
    pages = _pages(build_blog_pdf(_document()))

    assert "Contents" in pages[1]
    assert "Contents" not in pages[2]
    for heading in ("Foundation", "Governance", "Measurement", "Subsection"):
        assert heading in pages[1]


def test_contents_page_numbers_match_the_rendered_body() -> None:
    pages = _pages(build_blog_pdf(_document()))
    contents = pages[1]

    for heading in ("Foundation", "Governance", "Measurement", "Subsection"):
        body_page = _page_with(pages, heading, start=2)
        assert f"{heading} {body_page + 1}" in contents


def test_each_section_heading_is_present_in_the_body() -> None:
    pages = _pages(build_blog_pdf(_document()))
    body = " ".join(pages[2:])

    for heading in ("Foundation", "Governance", "Measurement", "Subsection"):
        assert heading in body


def test_leading_h1_matching_the_cover_title_is_not_repeated() -> None:
    document = _document("# Test Title\n\nIntro paragraph.\n\n## Section\n\nBody.")

    pages = _pages(build_blog_pdf(document))

    assert "Test Title 3" not in pages[1]
    assert "Section 3" in pages[1]


def test_embedding_an_image_adds_image_objects_and_bytes() -> None:
    plain = build_blog_pdf(_document())
    illustrated = build_blog_pdf(
        _document(),
        images=[GeneratedImage(spec_id="cover", role="cover", storage_path="blog/cover.png")],
        image_bytes_resolver=lambda key: _png("navy"),
    )

    assert _image_count(plain) == 0
    assert _image_count(illustrated) >= 1
    assert len(illustrated) > len(plain)


def test_inline_markdown_image_is_rendered_from_the_resolver() -> None:
    data = build_blog_pdf(
        _document(IMAGE_MARKDOWN),
        image_bytes_resolver=lambda key: _png("olive") if key == "blog-media://img-1" else None,
    )
    pages = _pages(data)

    assert _image_count(data) >= 1
    assert "A generated illustration" in " ".join(pages)


def test_missing_image_is_skipped_with_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="app.blog.pdf")

    data = build_blog_pdf(_document(IMAGE_MARKDOWN))

    assert data.startswith(b"%PDF-")
    assert _image_count(data) == 0
    assert any("skipped missing image" in record.message for record in caplog.records)


def test_invalid_image_bytes_are_skipped_without_failing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="app.blog.pdf")

    data = build_blog_pdf(
        _document(IMAGE_MARKDOWN),
        image_bytes_resolver=lambda key: b"not an image",
    )

    assert data.startswith(b"%PDF-")
    assert any("invalid image bytes" in record.message for record in caplog.records)


def test_image_resolver_failures_degrade_to_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="app.blog.pdf")

    def resolver(key: str) -> bytes | None:
        raise RuntimeError("storage token=secret")

    data = build_blog_pdf(
        _document(IMAGE_MARKDOWN),
        images=[GeneratedImage(spec_id="cover", role="cover", storage_path="blog/cover.png")],
        image_bytes_resolver=resolver,
    )

    assert data.startswith(b"%PDF-")
    assert any("resolver failed" in record.message for record in caplog.records)
    assert "secret" not in " ".join(_pages(data))


def test_failed_image_is_not_used_as_the_cover() -> None:
    data = build_blog_pdf(
        _document(),
        images=[
            GeneratedImage(spec_id="cover", role="cover", status="failed", error="IMAGE_TIMEOUT")
        ],
        image_bytes_resolver=lambda key: _png(),
    )

    assert _image_count(data) == 0


def test_unicode_text_survives_the_font_subset() -> None:
    markdown = (
        "# Unicode\n\nAn em dash — curly “quotes”, an ellipsis…, João, Привет, "
        "Καλημέρα, and a non-breaking space.\n"
    )

    pages = _pages(build_blog_pdf(_document(markdown)))
    text = " ".join(pages)

    for fragment in ("—", "“quotes”", "…", "João", "Привет", "Καλημέρα"):
        assert fragment in text


def test_references_include_dates_credibility_and_clickable_urls() -> None:
    sources = [
        SourceRecord(
            id="s1",
            url="https://example.com/research",
            title="Primary research",
            credibility="high",
        ),
        {
            "title": "Dated report",
            "url": "https://example.org/report",
            "domain": "example.org",
            "credibility": "medium",
            "published_at": "2026-01-02",
            "accessed_at": datetime(2026, 3, 4, tzinfo=UTC),
        },
    ]

    data = build_blog_pdf(_document(), sources=sources)
    pages = _pages(data)
    references = pages[-1]

    assert "References" in references
    assert "[s1] Primary research" in references
    assert "https://example.com/research" in references
    assert "Published 2026-01-02" in references
    assert "Accessed March 04, 2026" in references
    assert "Credibility: high" in references

    annotations = _reader(data).pages[-1].get("/Annots", [])
    uris: set[str] = set()
    for annotation in annotations:
        action = annotation.get_object().get("/A")
        if action is not None:
            action = action.get_object() if hasattr(action, "get_object") else action
            uri = action.get("/URI")
            if uri:
                uris.add(str(uri))
    assert "https://example.com/research" in uris


def test_pdf_renders_one_references_section_from_source_rows() -> None:
    markdown = (
        "# Test Title\n\n"
        "## Introduction\n\nBody cites a source [s1].\n\n"
        "## References\n\n- **[s1]** Markdown copy — https://example.com/research\n"
    )
    sources = [SourceRecord(id="s1", url="https://example.com/research", title="Primary research")]

    text = " ".join(_pages(build_blog_pdf(_document(markdown), sources=sources)))

    assert text.count("References") == 1
    assert "Markdown copy" not in text
    assert "[s1] Primary research" in text
    assert "[s1]" in text  # the inline citation marker survives


def test_internal_anchor_links_render_as_plain_text() -> None:
    markdown = "## Introduction\n\nA claim [s1](#references) needs context.\n"
    sources = [SourceRecord(id="s1", url="https://example.com/research", title="Primary research")]

    data = build_blog_pdf(_document(markdown), sources=sources)
    text = " ".join(_pages(data))

    assert "A claim s1 needs context." in text
    assert "https://example.com/research" in text
    assert not any(uri.startswith("#") for uri in _annotation_uris(data))


def test_markdown_table_of_contents_is_dropped_in_favour_of_generated_contents() -> None:
    markdown = (
        "# Test Title\n\n"
        "## Table of Contents\n\n"
        "1. [Introduction](#introduction)\n"
        "2. [Sources](#references)\n\n"
        "## Introduction\n\n"
        "Body cites [s1](#references).\n\n"
        "## References\n\n"
        "- **[s1]** Markdown copy — https://example.com/research\n"
    )
    sources = [SourceRecord(id="s1", url="https://example.com/research", title="Primary research")]

    data = build_blog_pdf(_document(markdown), sources=sources)
    pages = _pages(data)
    text = " ".join(pages)

    assert "Table of Contents" not in text
    assert "Contents" in pages[1]
    assert "Introduction" in text
    assert "Body cites s1." in text
    assert "Markdown copy" not in text
    assert "https://example.com/research" in pages[-1]
    assert not any(uri.startswith("#") for uri in _annotation_uris(data))


def test_multi_page_contents_keeps_later_page_numbers_accurate() -> None:
    sections = "\n\n".join(
        f"## Section {index}\n\nParagraph {index} with a few words." for index in range(40)
    )
    pages = _pages(build_blog_pdf(_document(f"Intro paragraph.\n\n{sections}")))

    assert "Contents" in pages[1]
    # 40 headings overflow the first contents page, so the body starts later.
    body_start = _page_with(pages, "Intro paragraph.", start=2)
    assert body_start >= 3
    contents = " ".join(pages[1:body_start])

    first_body = _page_with(pages, "Section 0", start=body_start)
    last_body = _page_with(pages, "Section 39", start=body_start)
    assert f"Section 0 {first_body + 1}" in contents
    assert f"Section 39 {last_body + 1}" in contents


def test_missing_fonts_raise_a_clear_error(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.blog.pdf.FONT_DIR", tmp_path)

    with pytest.raises(BlogPdfError, match="font is missing"):
        build_blog_pdf(_document())


def test_unbalanced_inline_markup_never_breaks_the_export() -> None:
    markdown = "## Section\n\nThis **unbalanced marker stays readable.\n"

    pages = _pages(build_blog_pdf(_document(markdown)))

    assert any("unbalanced marker stays readable" in page for page in pages)


def test_parse_markdown_covers_the_supported_subset() -> None:
    blocks = parse_markdown(
        """# Title

Paragraph with **bold** and *italic*.

## Section

- alpha
- beta

1. one
2. two

> quoted

```python
print("hello")
```

| A | B |
| --- | --- |
| 1 | 2 |

![Alt text](blog-media://img-1)

---
"""
    )

    assert [block.kind for block in blocks] == [
        "heading",
        "paragraph",
        "heading",
        "bullets",
        "ordered",
        "quote",
        "code",
        "table",
        "image",
        "rule",
    ]
    assert isinstance(blocks[0], Block)
    assert blocks[0].level == 1
    assert blocks[3].items == ["alpha", "beta"]
    assert blocks[4].items == ["one", "two"]
    assert blocks[5].text == "quoted"
    assert blocks[6].text == 'print("hello")'
    assert blocks[7].rows == [["A", "B"], ["1", "2"]]
    assert (blocks[8].alt, blocks[8].uri) == ("Alt text", "blog-media://img-1")


def test_parse_markdown_tolerates_noise_and_control_characters() -> None:
    blocks = parse_markdown("Hello\x00 world\n\n```\nunterminated\n")

    assert blocks[0].text == "Hello world"
    assert blocks[1].kind == "code"
    assert blocks[1].text == "unterminated"


def test_toc_entry_model_is_stable() -> None:
    entry = TocEntry(level=2, heading="Governance", page=7)

    assert (entry.level, entry.heading, entry.page) == (2, "Governance", 7)
