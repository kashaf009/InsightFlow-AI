"""Measured-width layout tests for the v2 report PDF.

The report writer embeds the standard Helvetica pair, so every string can be
measured exactly before it is drawn. These tests pin that measurement, the
hard-break behaviour for unbreakable identifiers, and the final page bounds.
"""

from __future__ import annotations

import re

import pytest
from app.services.pdf_layout import (
    _MARGIN,
    _PAGE_WIDTH,
    _USABLE_WIDTH,
    _fit,
    _Layout,
    _Page,
    _pdf_safe,
    _text_width,
    _wrap,
    build_document_pdf,
)
from tests.test_report_document import _document

TEXT_RUN = re.compile(r"BT /F([12]) ([0-9.]+) Tf ([0-9.]+) ([0-9.]+) Td \((.*)\) Tj ET")
RECT = re.compile(r"rg ([0-9.-]+) ([0-9.-]+) ([0-9.-]+) ([0-9.-]+) re f")


def _text_runs(pdf: bytes) -> list[tuple[str, float, float, float, float]]:
    """Return ``(text, size, x, y, width)`` for every drawn string."""

    runs: list[tuple[str, float, float, float, float]] = []
    for line in pdf.decode("cp1252", errors="replace").splitlines():
        match = TEXT_RUN.search(line)
        if match is None:
            continue
        font, size, x, y, raw = match.groups()
        text = _unescape(raw)
        runs.append(
            (
                text,
                float(size),
                float(x),
                float(y),
                _text_width(text, float(size), bold=font == "2"),
            )
        )
    return runs


def _unescape(value: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(value):
        if value[index] == "\\" and index + 1 < len(value):
            out.append(value[index + 1])
            index += 2
        else:
            out.append(value[index])
            index += 1
    return "".join(out)


def _hostile_document():
    """A valid document whose text is far wider than the page."""

    document = _document().model_copy(deep=True)
    long_token = "Supercalifragilisticexpialidocious" * 4
    document.cover.title = f"{long_token} {long_token}"
    document.cover.subtitle = f"{long_token} {long_token} {long_token}"
    document.cover.dataset_name = long_token
    document.cover.domain = long_token
    document.cover.period = long_token
    document.cover.confidentiality_note = f"{long_token} {long_token}"
    document.dataset.name = long_token
    document.dataset.date_range = long_token
    document.dataset.metric_versions = [long_token, long_token]
    for card in document.kpis:
        card.label = "REVENUE INCLUDING EVERY ADJUSTMENT AND SURCHARGE"
        card.value_text = f"INR {long_token}"
        card.explanation = long_token
        if card.comparison is not None:
            card.comparison.label_a = long_token
    for section in document.sections:
        section.title = "Section " + long_token
        section.subtitle = long_token
        section.paragraphs = [long_token]
        section.bullets = [long_token]
        for entry in section.charts:
            entry.chart.title = "W" * 80
            entry.chart.categories = [long_token for _ in entry.chart.categories]
            entry.interpretation = long_token
    for insight in document.insights:
        insight.headline = "Headline " + long_token
        insight.evidence = long_token
        insight.implication = long_token
        insight.action = long_token
    for item in document.risks + document.opportunities:
        item.title = "Risk " + long_token
        item.detail = long_token
        item.evidence = long_token
    for recommendation in document.recommendations:
        recommendation.title = "Action " + long_token
        recommendation.detail = long_token
        recommendation.rationale = long_token
        recommendation.next_step = long_token
    return document


def test_helvetica_widths_match_the_core14_metrics() -> None:
    measured = {
        ("Executive summary", 9.5, False): 82.88,
        ("WWWWWWWWWW", 8, True): 75.52,
        ("electronic_mall_sales", 8, False): 76.46,
        ("2026-11-06T09:05:11.976041+00:00", 8.5, False): 138.69,
        ("Total revenue", 13, True): 84.53,
        ("iiiiiiiiiiiiiiiiiiii", 9.5, False): 42.18,
    }
    for (text, size, bold), expected in measured.items():
        assert _text_width(text, size, bold=bold) == pytest.approx(expected, abs=0.02)


def test_wrap_hard_breaks_an_unbreakable_token() -> None:
    token = "Supercalifragilisticexpialidocious" * 12

    lines = _wrap(token, 120, 9.5)

    assert len(lines) > 1
    assert all(_text_width(line, 9.5) <= 120.01 for line in lines)
    assert "".join(lines) == token


def test_wrap_keeps_a_fitting_sentence_on_one_line() -> None:
    assert _wrap("Revenue grew across every region", _USABLE_WIDTH, 9.5) == [
        "Revenue grew across every region"
    ]


def test_fit_truncates_by_measured_width_with_an_ellipsis() -> None:
    fitted = _fit("W" * 80, 100, 12, bold=True)

    assert fitted.endswith("…")
    assert _text_width(fitted, 12, bold=True) <= 100.01
    assert fitted.startswith("WWW")


def test_pdf_declares_winansi_and_normalises_unsupported_glyphs() -> None:
    pdf = build_document_pdf(_document())

    assert pdf.count(b"/Encoding /WinAnsiEncoding") == 2
    assert _pdf_safe("(latest − previous) ÷ |previous| × 100") == (
        "(latest - previous) ÷ |previous| × 100"
    )
    assert _pdf_safe("• …") == "• …"


def test_v2_pdf_keeps_hostile_text_inside_the_margins() -> None:
    pdf = build_document_pdf(_hostile_document())
    runs = _text_runs(pdf)

    assert runs
    for text, _size, x, _y, width in runs:
        assert x >= _MARGIN - 0.01, text
        assert x + width <= _PAGE_WIDTH - _MARGIN + 0.01, text


def test_v2_pdf_keeps_body_text_above_the_footer() -> None:
    pdf = build_document_pdf(_hostile_document())

    for text, _size, _x, y, _width in _text_runs(pdf):
        if y <= 31:  # the two footer labels
            assert text.startswith(("Confidential", "Page "))
            continue
        assert y >= 63.99, text


def test_bars_with_negative_values_stay_inside_the_plot_box() -> None:
    document = _document()
    spec = document.sections[0].charts[0].chart.model_copy(deep=True)
    spec = spec.model_copy(
        update={
            "type": "waterfall",
            "categories": ["Start", "Loss", "Gain", "End"],
            "series": [spec.series[0].model_copy(update={"values": [-100.0, -40.0, 60.0, 100.0]})],
        }
    )
    layout = _Layout(document)
    page = _Page()
    bottom, height = 100.0, 168.0

    layout._bar_chart(
        page, spec, [-100.0, -40.0, 60.0, 100.0], 60.0, bottom, 400.0, height, (0.0, 0.0, 0.0)
    )

    rects = [
        tuple(float(value) for value in match) for match in RECT.findall("\n".join(page.commands))
    ]
    assert rects
    for _x, y, _width, rect_height in rects:
        assert y >= bottom + 12 - 0.01
        assert y + rect_height <= bottom + height - 18 + 0.01
