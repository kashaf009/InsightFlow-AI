"""Minimal deterministic PDF writer for persisted reports.

The exporter deliberately avoids a heavyweight rendering dependency. It writes a
valid PDF 1.4 document with the standard Helvetica fonts, wrapped text, and
multiple pages, using only the persisted report content.
"""

from __future__ import annotations

from typing import Any

from ..schemas.report_content import ReportContent
from .pdf_layout import build_document_pdf

_PAGE_WIDTH = 595
_PAGE_HEIGHT = 842
_MARGIN = 56
_FONT_SIZE = 10
_LINE_HEIGHT = 14
_MAX_CHARS = 88


def build_report_pdf(report: ReportContent) -> bytes:
    # Reports composed from a dashboard carry the shared v2 document; the
    # layered layout is used when it is present. Reports stored before the
    # document existed keep the original linear writer byte-for-byte.
    if report.document is not None:
        return build_document_pdf(report.document)

    lines: list[tuple[str, int, bool]] = []
    lines.append((report.title, 18, True))
    lines.append((f"Generated {report.generated_at.isoformat(timespec='seconds')}", 9, False))
    lines.append((f"Dataset: {report.dataset_name}", 10, False))
    lines.append(("", 10, False))

    for paragraph in _wrap(report.executive_summary, _MAX_CHARS):
        lines.append((paragraph, _FONT_SIZE, False))
    lines.append(("", _FONT_SIZE, False))

    if report.kpis:
        lines.append(("Key performance indicators", 13, True))
        for kpi in report.kpis:
            value = _format_kpi(kpi.value, kpi.unit) if kpi.available else "unavailable"
            lines.append((f"{kpi.label}: {value}", _FONT_SIZE, False))
        lines.append(("", _FONT_SIZE, False))

    for section in report.sections:
        lines.append((section.title, 13, True))
        for paragraph in section.paragraphs:
            for wrapped in _wrap(paragraph, _MAX_CHARS):
                lines.append((wrapped, _FONT_SIZE, False))
        for bullet in section.bullets:
            for index, wrapped in enumerate(_wrap(bullet, _MAX_CHARS - 2)):
                prefix = "• " if index == 0 else "  "
                lines.append((prefix + wrapped, _FONT_SIZE, False))
        lines.append(("", _FONT_SIZE, False))

    if report.limitations:
        lines.append(("Limitations", 13, True))
        for limitation in report.limitations:
            for wrapped in _wrap(limitation, _MAX_CHARS - 2):
                lines.append(("• " + wrapped, _FONT_SIZE, False))

    pages = _paginate(lines)
    return _render_pdf(pages)


def _paginate(lines: list[tuple[str, int, bool]]) -> list[list[tuple[str, int, bool]]]:
    usable = _PAGE_HEIGHT - 2 * _MARGIN
    pages: list[list[tuple[str, int, bool]]] = [[]]
    used = 0
    for line in lines:
        height = max(line[1], _FONT_SIZE) + 4
        if used + height > usable and pages[-1]:
            pages.append([])
            used = 0
        pages[-1].append(line)
        used += height
    return pages


def _render_pdf(pages: list[list[tuple[str, int, bool]]]) -> bytes:
    objects: list[bytes] = []

    def add(value: bytes) -> int:
        objects.append(value)
        return len(objects)

    catalog_id = add(b"")
    pages_id = add(b"")
    regular_font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    bold_font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: list[int] = []
    for page in pages:
        stream = _page_stream(page)
        content_id = add(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
        page_id = add(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {_PAGE_WIDTH} {_PAGE_HEIGHT}] "
                f"/Resources << /Font << /F1 {regular_font_id} 0 R /F2 {bold_font_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode()
        )
        page_ids.append(page_id)

    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()

    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode())
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    return bytes(output)


def _page_stream(page: list[tuple[str, int, bool]]) -> bytes:
    commands: list[str] = []
    y = _PAGE_HEIGHT - _MARGIN
    for text, size, bold in page:
        if text:
            font = "F2" if bold else "F1"
            commands.append(f"BT /{font} {size} Tf {_MARGIN} {y} Td ({_escape(text)}) Tj ET")
        y -= max(size, _FONT_SIZE) + 4
    return "\n".join(commands).encode("latin-1", errors="replace")


def _escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _wrap(text: str, width: int) -> list[str]:
    words = str(text).split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _format_kpi(value: Any, unit: str) -> str:
    if not isinstance(value, (int, float)):
        return "unavailable"
    if unit == "currency":
        return f"${value:,.2f}"
    if unit == "currency_per_order":
        return f"${value:,.2f} per order"
    if unit == "units":
        return f"{value:,.0f} units"
    if unit == "orders":
        return f"{value:,.0f} orders"
    return f"{value:,.2f}"
