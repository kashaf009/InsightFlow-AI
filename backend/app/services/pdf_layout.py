"""Layered, deterministic PDF layout for the v2 report document.

The writer uses only PDF 1.4 primitives and the standard Helvetica pair, so it
adds no rendering dependency and produces identical bytes for identical input.
Body pages use a near-white navy-tinted sheet; the cover keeps the Deep Current
navy. Charts are drawn as vector primitives from the same ``ChartSpec`` objects
the dashboard renders.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..schemas.dashboard_presentation import ChartSpec, KpiCard
from ..schemas.report_document import ReportDocument

_PAGE_WIDTH = 595
_PAGE_HEIGHT = 842
_MARGIN = 52
_BOTTOM = 64
_USABLE_WIDTH = _PAGE_WIDTH - 2 * _MARGIN

_INK = (0.05, 0.14, 0.28)
_MUTED = (0.36, 0.49, 0.65)
_ACCENT = (0.22, 0.74, 0.97)
_RULE = (0.84, 0.89, 0.95)
_BODY_BG = (0.969, 0.984, 1.0)
_COVER_BG = (0.008, 0.039, 0.102)
_COVER_INK = (0.933, 0.969, 1.0)
_WHITE = (1.0, 1.0, 1.0)
_POSITIVE = (0.20, 0.70, 0.53)
_NEGATIVE = (0.91, 0.35, 0.42)

# Helvetica and Helvetica-Bold advance widths (1/1000 em) for printable ASCII.
# They let the writer wrap and truncate by measured width instead of guesswork,
# so an unbreakable identifier cannot run past the right margin. Values come
# from the standard core-14 AFM metrics and are covered by a regression test.
_HELVETICA_WIDTHS = tuple(
    int(value)
    for value in (
        "278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 "
        "556 556 556 556 556 556 556 556 556 556 278 278 584 584 584 556 "
        "1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 "
        "667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 "
        "333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 "
        "556 556 333 500 278 556 500 722 500 500 500 334 260 334 584"
    ).split()
)
_HELVETICA_BOLD_WIDTHS = tuple(
    int(value)
    for value in (
        "278 333 474 556 556 889 722 278 333 333 389 584 278 333 278 278 "
        "556 556 556 556 556 556 556 556 556 556 333 333 584 584 584 611 "
        "975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778 "
        "667 778 722 667 611 722 667 944 667 667 611 333 278 333 584 556 "
        "278 556 611 556 611 556 333 611 611 278 278 556 278 889 611 611 "
        "611 611 389 556 333 611 556 778 556 556 500 389 280 389 584"
    ).split()
)
# Fallback for glyphs outside printable ASCII (the ellipsis is 1em wide).
_WIDE_GLYPH_WIDTH = 1000
_EXTRA_GLYPH_WIDTHS = {
    "…": 1000,
    "•": 350,
    "×": 584,
    "÷": 584,
    "‘": 222,
    "’": 222,
    "“": 333,
    "”": 333,
    "·": 278,
}


def build_document_pdf(document: ReportDocument) -> bytes:
    return _Layout(document).render()


@dataclass
class _Page:
    commands: list[str] = field(default_factory=list)
    cover: bool = False


class _Layout:
    def __init__(self, document: ReportDocument) -> None:
        self.document = document
        self.pages: list[_Page] = []
        self.page: _Page | None = None
        self.y = 0.0

    # -- page shell ---------------------------------------------------

    def render(self) -> bytes:
        self._build()
        total = len([page for page in self.pages if not page.cover])
        number = 0
        for page in self.pages:
            if page.cover:
                continue
            number += 1
            self._footer(page, number, total)
        return _serialise(self.pages)

    def new_page(self, *, cover: bool = False) -> None:
        page = _Page(cover=cover)
        self.pages.append(page)
        self.page = page
        if cover:
            self._rect(page, 0, 0, _PAGE_WIDTH, _PAGE_HEIGHT, _COVER_BG)
            self.y = _PAGE_HEIGHT - 84
        else:
            self._rect(page, 0, 0, _PAGE_WIDTH, _PAGE_HEIGHT, _BODY_BG)
            self._header(page)
            self.y = _PAGE_HEIGHT - 104

    def ensure(self, height: float) -> None:
        if self.page is None or self.page.cover:
            self.new_page()
        elif self.y - height < _BOTTOM:
            self.new_page()

    # -- cover --------------------------------------------------------

    def cover(self) -> None:
        document = self.document
        cover = document.cover
        page = self.page
        assert page is not None
        self._text(page, "INSIGHTFLOW AI", _MARGIN, self.y, 10, bold=True, color=_ACCENT)
        self.y -= 26
        self._isometric(page, _MARGIN, self.y - 30, 1.0)
        self.y -= 62
        self._rule(page, _MARGIN, self.y + 14, _USABLE_WIDTH, _ACCENT, 1.4)
        self.y -= 6
        title_lines = _wrap(cover.title, _USABLE_WIDTH, 26, bold=True)
        if len(title_lines) > 3:
            title_lines = title_lines[:3]
            title_lines[-1] = _fit(title_lines[-1], _USABLE_WIDTH, 26, bold=True)
        for line in title_lines:
            self._text(page, line, _MARGIN, self.y, 26, bold=True, color=_COVER_INK)
            self.y -= 33
        self.y -= 6
        subtitle_lines = _wrap(cover.subtitle, _USABLE_WIDTH, 12)
        if len(subtitle_lines) > 2:
            subtitle_lines = subtitle_lines[:2]
            subtitle_lines[-1] = _fit(subtitle_lines[-1], _USABLE_WIDTH, 12)
        for line in subtitle_lines:
            self._text(page, line, _MARGIN, self.y, 12, color=(0.73, 0.84, 0.95))
            self.y -= 18
        self.y -= 12
        meta = [
            ("Dataset", cover.dataset_name),
            ("Domain", cover.domain),
            ("Period", cover.period),
            ("Generated", cover.generated_at.strftime("%d %b %Y %H:%M UTC")),
            ("Prepared by", cover.prepared_by),
        ]
        for label, value in meta:
            self._text(
                page,
                _fit(label.upper(), _USABLE_WIDTH, 8, bold=True),
                _MARGIN,
                self.y,
                8,
                bold=True,
                color=_ACCENT,
            )
            self._text(
                page,
                _fit(value, _USABLE_WIDTH, 11),
                _MARGIN,
                self.y - 14,
                11,
                color=_COVER_INK,
            )
            self.y -= 36

        self._rect(
            page,
            _MARGIN,
            86,
            _USABLE_WIDTH,
            30,
            (0.04, 0.16, 0.32),
        )
        self._text(
            page,
            _fit(cover.confidentiality_note, _USABLE_WIDTH - 24, 8),
            _MARGIN + 12,
            96,
            8,
            color=(0.73, 0.84, 0.95),
        )

    # -- body blocks --------------------------------------------------

    def section_heading(self, title: str, subtitle: str = "") -> None:
        self.ensure(56)
        page = self.page
        assert page is not None
        self._text(
            page,
            _fit(title, _USABLE_WIDTH, 17, bold=True),
            _MARGIN,
            self.y,
            17,
            bold=True,
            color=_INK,
        )
        self.y -= 7
        self._rule(page, _MARGIN, self.y, _USABLE_WIDTH, _ACCENT, 1.2)
        self.y -= 17
        if subtitle:
            for line in _wrap(subtitle, _USABLE_WIDTH, 9):
                self._text(page, line, _MARGIN, self.y, 9, color=_MUTED)
                self.y -= 13
            self.y -= 4

    def subheading(self, text: str) -> None:
        self.ensure(30)
        page = self.page
        assert page is not None
        self._text(
            page,
            _fit(text, _USABLE_WIDTH, 11, bold=True),
            _MARGIN,
            self.y,
            11,
            bold=True,
            color=_INK,
        )
        self.y -= 16

    def paragraph(self, text: str, *, size: float = 9.5, color=_INK) -> None:
        for line in _wrap(text, _USABLE_WIDTH, size):
            self.ensure(16)
            page = self.page
            assert page is not None
            self._text(page, line, _MARGIN, self.y, size, color=color)
            self.y -= 14

    def bullets(self, items: list[str], *, color=_INK) -> None:
        for item in items:
            lines = _wrap(item, _USABLE_WIDTH - 12, 9.5)
            self.ensure(14 * len(lines) + 2)
            page = self.page
            assert page is not None
            self._text(page, "•", _MARGIN, self.y, 9.5, color=_ACCENT)
            for index, line in enumerate(lines):
                self._text(page, line, _MARGIN + 12, self.y, 9.5, color=color)
                if index < len(lines) - 1:
                    self.y -= 13
            self.y -= 15
        self.y -= 2

    def table(
        self,
        headers: list[str],
        rows: list[list[str]],
        widths: list[float] | None = None,
    ) -> None:
        columns = len(headers)
        if columns == 0:
            return
        widths = widths or [_USABLE_WIDTH / columns] * columns
        self.ensure(28)
        page = self.page
        assert page is not None
        self._rect(page, _MARGIN, self.y - 13, _USABLE_WIDTH, 20, (0.94, 0.96, 0.99))
        x = _MARGIN
        for index, header in enumerate(headers):
            self._text(
                page,
                _fit(header, widths[index] - 8, 8, bold=True),
                x + 4,
                self.y - 6,
                8,
                bold=True,
                color=_INK,
            )
            x += widths[index]
        self.y -= 22
        for row in rows:
            self.ensure(20)
            page = self.page
            assert page is not None
            x = _MARGIN
            for index, cell in enumerate(row[:columns]):
                self._text(
                    page,
                    _fit(cell, widths[index] - 8, 8.5),
                    x + 4,
                    self.y,
                    8.5,
                    color=_INK,
                )
                x += widths[index]
            self.y -= 6
            self._rule(page, _MARGIN, self.y, _USABLE_WIDTH, _RULE, 0.5)
            self.y -= 11
        self.y -= 4

    def kpi_cards(self, cards: list[KpiCard]) -> None:
        columns = 2
        card_width = (_USABLE_WIDTH - 12) / columns
        text_width = card_width - 20
        for index, card in enumerate(cards):
            if index % columns == 0:
                self.ensure(76)
            page = self.page
            assert page is not None
            column = index % columns
            x = _MARGIN + column * (card_width + 12)
            top = self.y
            self._rect(page, x, top - 58, card_width, 62, _WHITE, border=_RULE)
            self._rect(page, x, top - 58, 3, 62, _rgb(card.accent))
            self._text(
                page,
                _fit(card.label.upper(), text_width, 7.5, bold=True),
                x + 10,
                top - 8,
                7.5,
                bold=True,
                color=_MUTED,
            )
            value = card.value_text if card.available else "Unavailable"
            self._text(
                page,
                _fit(_pdf_safe(value), text_width, 13, bold=True),
                x + 10,
                top - 26,
                13,
                bold=True,
                color=_INK,
            )
            if card.comparison is not None and card.comparison.change_percent is not None:
                change = f"{card.comparison.change_percent:+.1f}%"
                color = (
                    _POSITIVE
                    if card.direction == "improved"
                    else (_NEGATIVE if card.direction == "declined" else _MUTED)
                )
                self._text(page, change, x + 10, top - 42, 8.5, bold=True, color=color)
                self._text(
                    page,
                    _fit(f"vs {card.comparison.label_a}", text_width - 36, 7),
                    x + 46,
                    top - 42,
                    7,
                    color=_MUTED,
                )
            else:
                self._text(
                    page,
                    _fit(card.explanation, text_width, 7),
                    x + 10,
                    top - 42,
                    7,
                    color=_MUTED,
                )
            if index % columns == columns - 1:
                self.y -= 72
        if cards and len(cards) % columns == 1:
            self.y -= 72

    def chart(self, spec: ChartSpec, interpretation: str) -> None:
        height = 168
        lines = _wrap(interpretation, _USABLE_WIDTH, 8) if interpretation else []
        self.ensure(height + 42 + 11 * len(lines))
        page = self.page
        assert page is not None
        self._text(
            page,
            _fit(spec.title, _USABLE_WIDTH, 10, bold=True),
            _MARGIN,
            self.y,
            10,
            bold=True,
            color=_INK,
        )
        self.y -= 15
        top = self.y
        plot_left = _MARGIN + 8
        plot_width = _USABLE_WIDTH - 16
        plot_bottom = top - height
        self._rect(page, _MARGIN, plot_bottom - 6, _USABLE_WIDTH, height + 12, _WHITE, border=_RULE)
        self._chart_body(page, spec, plot_left, plot_bottom, plot_width, height)
        self.y = plot_bottom - 16
        for line in lines:
            self._text(page, line, _MARGIN, self.y, 8, color=_MUTED)
            self.y -= 11
        self.y -= 10

    def _chart_body(
        self,
        page: _Page,
        spec: ChartSpec,
        left: float,
        bottom: float,
        width: float,
        height: float,
    ) -> None:
        accent = _rgb(spec.accent)
        values = [value for value in (spec.series[0].values if spec.series else [])]
        if spec.type == "box" and spec.distribution is not None:
            self._box_plot(page, spec, left, bottom, width, height)
            return
        if spec.type == "donut":
            self._donut(page, spec, left, bottom, width, height)
            return
        if spec.type in {"line", "bar", "comparison", "waterfall"} and values:
            numeric = [value if isinstance(value, (int, float)) else 0.0 for value in values]
            if spec.type == "line":
                self._line_chart(page, numeric, left, bottom, width, height, accent)
            else:
                self._bar_chart(page, spec, numeric, left, bottom, width, height, accent)

    def _line_chart(
        self,
        page: _Page,
        values: list[float],
        left: float,
        bottom: float,
        width: float,
        height: float,
        accent: tuple[float, float, float],
    ) -> None:
        low = min(min(values), 0.0)
        high = max(max(values), 0.0)
        span = high - low or 1.0
        step = width / max(len(values) - 1, 1)
        points = []
        for index, value in enumerate(values):
            x = left + index * step
            y = bottom + 12 + ((value - low) / span) * (height - 34)
            points.append((x, y))
        if len(points) > 1:
            path = f"{_num(points[0][0])} {_num(points[0][1])} m"
            for x, y in points[1:]:
                path += f" {_num(x)} {_num(y)} l"
            page.commands.append(f"{_stroke(accent)} 1.8 w {path} S")
        for x, y in points:
            page.commands.append(f"{_fill(accent)} {_num(x - 2)} {_num(y - 2)} 4 4 re f")

    def _bar_chart(
        self,
        page: _Page,
        spec: ChartSpec,
        values: list[float],
        left: float,
        bottom: float,
        width: float,
        height: float,
        accent: tuple[float, float, float],
    ) -> None:
        top = bottom + height - 18
        plot_bottom = bottom + 12
        slot = width / max(len(values), 1)
        bar_width = min(slot * 0.58, 36)
        horizontal = spec.orientation == "horizontal" and len(values) <= 12
        if horizontal:
            span = max(abs(value) for value in values) or 1.0
            for index, value in enumerate(values):
                y = top - (index + 1) * ((height - 24) / len(values))
                bar = (abs(value) / span) * (width - 70)
                color = accent
                if spec.type == "waterfall" and index not in {0, len(values) - 1}:
                    color = _POSITIVE if value >= 0 else _NEGATIVE
                self._rect(page, left + 62, y, max(bar, 1.5), 10, color)
                self._text(
                    page,
                    _fit(
                        spec.categories[index] if index < len(spec.categories) else "",
                        58,
                        7,
                    ),
                    left,
                    y + 2,
                    7,
                    color=_MUTED,
                )
            return
        low = min(min(values), 0.0)
        high = max(max(values), 0.0)
        span = high - low or 1.0
        zero = plot_bottom + ((0.0 - low) / span) * (height - 32)
        for index, value in enumerate(values):
            x = left + index * slot + (slot - bar_width) / 2
            bar = (abs(value) / span) * (height - 32)
            y = zero if value >= 0 else zero - bar
            color = accent
            if spec.type == "comparison" and spec.legend.visible and index < len(spec.legend.items):
                color = _rgb(spec.legend.items[index].color)
            if spec.type == "waterfall" and index not in {0, len(values) - 1}:
                color = _POSITIVE if value >= 0 else _NEGATIVE
            self._rect(page, x, y, bar_width, max(bar, 1.5), color)
        self._rule(page, left, zero, width, _RULE, 0.6)
        labels = spec.categories[: len(values)]
        step = max(len(labels) // 8, 1)
        last_drawn = -step
        for index, label in enumerate(labels):
            if index % step and index != len(labels) - 1:
                continue
            gap = max((index - last_drawn) * slot - 6, 8)
            text = _fit(label, gap, 6.5)
            text_width = _text_width(text, 6.5)
            x = left + index * slot + (slot - text_width) / 2
            self._text(page, text, x, bottom + 2, 6.5, color=_MUTED)
            last_drawn = index

    def _donut(
        self,
        page: _Page,
        spec: ChartSpec,
        left: float,
        bottom: float,
        width: float,
        height: float,
    ) -> None:
        entries = [
            (series.label, series.values[0] if series.values else 0.0, series.color)
            for series in spec.series
        ]
        total = sum(max(value or 0.0, 0.0) for _label, value, _color in entries) or 1.0
        center_x = left + height / 1.6
        center_y = bottom + height / 2
        radius = height / 2.6
        start = 90.0
        for label, value, color in entries:
            amount = max(value or 0.0, 0.0)
            sweep = 360.0 * amount / total
            self._slice(page, center_x, center_y, radius, start, start - sweep, _rgb(color))
            start -= sweep
        self._rect(
            page,
            center_x - radius * 0.52,
            center_y - radius * 0.52,
            radius * 1.04,
            radius * 1.04,
            _WHITE,
        )
        legend_x = center_x + radius + 14
        legend_y = bottom + height - 24
        legend_width = _PAGE_WIDTH - _MARGIN - legend_x - 12
        for label, value, color in entries[:8]:
            self._rect(page, legend_x, legend_y - 1, 7, 7, _rgb(color))
            self._text(
                page,
                _fit(
                    f"{label} · {100 * max(value or 0.0, 0.0) / total:.1f}%",
                    legend_width,
                    7.5,
                ),
                legend_x + 12,
                legend_y,
                7.5,
                color=_INK,
            )
            legend_y -= 15

    def _slice(
        self,
        page: _Page,
        cx: float,
        cy: float,
        radius: float,
        start: float,
        end: float,
        color: tuple[float, float, float],
    ) -> None:
        steps = max(int(abs(start - end) / 6), 2)
        points = [(cx, cy)]
        for index in range(steps + 1):
            angle = math.radians(start + (end - start) * index / steps)
            points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
        path = f"{_num(points[0][0])} {_num(points[0][1])} m"
        for x, y in points[1:]:
            path += f" {_num(x)} {_num(y)} l"
        page.commands.append(f"{_fill(color)} {path} h f")

    def _box_plot(
        self,
        page: _Page,
        spec: ChartSpec,
        left: float,
        bottom: float,
        width: float,
        height: float,
    ) -> None:
        box = spec.distribution
        if box is None:
            return
        span = box.maximum - box.minimum or 1.0
        center = left + width / 2
        scale = (height - 44) / span

        def y(value):
            return bottom + 18 + (value - box.minimum) * scale

        color = _rgb(spec.accent)
        page.commands.append(
            f"{_stroke(color)} 1 w {_num(center)} {_num(y(box.minimum))} m "
            f"{_num(center)} {_num(y(box.maximum))} l S"
        )
        for value in (box.minimum, box.maximum):
            page.commands.append(
                f"{_stroke(color)} 1 w {_num(center - 22)} {_num(y(value))} m "
                f"{_num(center + 22)} {_num(y(value))} l S"
            )
        box_left = center - 55
        self._rect(
            page,
            box_left,
            y(box.p25),
            110,
            max(y(box.p75) - y(box.p25), 2),
            (0.88, 0.92, 0.99),
            border=color,
        )
        page.commands.append(
            f"{_stroke(color)} 2 w {_num(box_left)} {_num(y(box.median))} m "
            f"{_num(box_left + 110)} {_num(y(box.median))} l S"
        )
        text = _fit(spec.categories[0] if spec.categories else "", 110, 7)
        self._text(
            page,
            text,
            center - _text_width(text, 7) / 2,
            bottom + 3,
            7,
            color=_MUTED,
        )

    # -- page furniture ----------------------------------------------

    def _header(self, page: _Page) -> None:
        dataset_width = 150.0
        dataset = _fit(self.document.dataset.name, dataset_width, 8)
        self._text(
            page,
            dataset,
            _PAGE_WIDTH - _MARGIN - _text_width(dataset, 8),
            _PAGE_HEIGHT - 46,
            8,
            color=_MUTED,
        )
        title = _fit(self.document.title, _USABLE_WIDTH - dataset_width - 12, 8)
        self._text(page, title, _MARGIN, _PAGE_HEIGHT - 46, 8, color=_MUTED)
        self._rule(page, _MARGIN, _PAGE_HEIGHT - 54, _USABLE_WIDTH, _RULE, 0.6)

    def _footer(self, page: _Page, number: int, total: int) -> None:
        self._rule(page, _MARGIN, 42, _USABLE_WIDTH, _RULE, 0.6)
        self._text(page, "Confidential · InsightFlow AI", _MARGIN, 30, 7.5, color=_MUTED)
        label = f"Page {number} of {total}"
        self._text(
            page,
            label,
            _PAGE_WIDTH - _MARGIN - _text_width(label, 7.5),
            30,
            7.5,
            color=_MUTED,
        )

    def _isometric(self, page: _Page, x: float, y: float, scale: float) -> None:
        size = 34 * scale
        for index in range(3):
            offset = index * 9 * scale
            points = [
                (x + offset, y + size * 0.55),
                (x + offset + size * 0.52, y + size * 0.82),
                (x + offset + size, y + size * 0.55),
                (x + offset + size * 0.52, y + size * 0.28),
            ]
            path = f"{_num(points[0][0])} {_num(points[0][1])} m"
            for px, py in points[1:]:
                path += f" {_num(px)} {_num(py)} l"
            # Each plate is drawn inside its own graphics-state block so the
            # transparency set by ``gs`` cannot leak into the rest of the page.
            page.commands.append("q")
            page.commands.append(f"{_fill((0.22, 0.74, 0.97))} /GS{index + 1} gs {path} h f")
            page.commands.append(f"{_stroke((0.48, 0.82, 0.99))} 0.8 w {path} h S")
            page.commands.append("Q")

    # -- drawing primitives -----------------------------------------

    def _text(
        self,
        page: _Page,
        text: str,
        x: float,
        y: float,
        size: float,
        *,
        bold: bool = False,
        color: tuple[float, float, float] = _INK,
        max_width: float | None = None,
    ) -> None:
        font = "F2" if bold else "F1"
        safe = _pdf_safe(str(text))
        limit = _PAGE_WIDTH - _MARGIN - x if max_width is None else max_width
        safe = _fit(safe, limit, size, bold=bold)
        page.commands.append(
            f"{_fill(color)} BT /{font} {_num(size)} Tf "
            f"{_num(x)} {_num(y)} Td ({_escape(safe)}) Tj ET"
        )

    def _rect(
        self,
        page: _Page,
        x: float,
        y: float,
        width: float,
        height: float,
        color: tuple[float, float, float],
        *,
        border: tuple[float, float, float] | None = None,
    ) -> None:
        if border is not None:
            page.commands.append(
                f"{_stroke(border)} 0.7 w {_num(x)} {_num(y)} {_num(width)} {_num(height)} re S"
            )
        page.commands.append(
            f"{_fill(color)} {_num(x)} {_num(y)} {_num(width)} {_num(height)} re f"
        )

    def _rule(
        self,
        page: _Page,
        x: float,
        y: float,
        width: float,
        color: tuple[float, float, float],
        thickness: float,
    ) -> None:
        page.commands.append(
            f"{_stroke(color)} {_num(thickness)} w {_num(x)} {_num(y)} m "
            f"{_num(x + width)} {_num(y)} l S"
        )

    # -- document content -------------------------------------------

    def _build(self) -> None:
        document = self.document
        self.new_page(cover=True)
        self.cover()

        self.new_page()
        self.section_heading("Executive summary")
        for paragraph in document.executive_summary.narrative:
            self.paragraph(paragraph)
        if document.executive_summary.kpi_highlights:
            self.subheading("Headline values")
            self.bullets(document.executive_summary.kpi_highlights)
        if document.executive_summary.positives:
            self.subheading("Positives")
            self.bullets(document.executive_summary.positives, color=_POSITIVE)
        if document.executive_summary.negatives:
            self.subheading("Watch points")
            self.bullets(document.executive_summary.negatives, color=_NEGATIVE)
        if document.executive_summary.recommendations_summary:
            self.subheading("Priority actions")
            self.bullets(document.executive_summary.recommendations_summary)

        self.new_page()
        self.section_heading("Dataset overview")
        dataset = document.dataset
        rows = [
            ["Dataset", dataset.name],
            ["Rows", f"{dataset.row_count:,}"],
            [
                "Columns",
                "Not profiled" if dataset.column_count is None else str(dataset.column_count),
            ],
            ["Period", dataset.date_range],
            ["Dataset version", _versions(dataset.dataset_versions)],
            ["Metric version", ", ".join(dataset.metric_versions) or "Not stored"],
            ["Currency", dataset.currency or "Not stored"],
        ]
        self.table(["Field", "Value"], rows, [150, _USABLE_WIDTH - 150])
        self.subheading("Data quality")
        quality = dataset.quality
        self.bullets(
            [
                f"Rows analysed: {quality.row_count:,}",
                "Columns: "
                + ("not profiled" if quality.column_count is None else f"{quality.column_count:,}"),
                "Missing cells: "
                + (
                    "not profiled"
                    if quality.missing_value_percent is None
                    else f"{quality.missing_value_percent:.1f}%"
                ),
                "Duplicate rows: "
                + (
                    "not profiled"
                    if quality.duplicate_row_count is None
                    else f"{quality.duplicate_row_count:,}"
                ),
                f"Anomalies: {quality.anomaly_count:,}",
                quality.note,
            ]
        )
        if quality.warnings:
            self.subheading("Warnings")
            self.bullets(quality.warnings, color=_NEGATIVE)
        if dataset.mapping:
            self.subheading("Confirmed mapping")
            self.table(
                ["Field", "Source column"],
                [[item.field, item.column] for item in dataset.mapping],
                [150, _USABLE_WIDTH - 150],
            )

        if document.kpis:
            self.new_page()
            self.section_heading(
                "KPI performance",
                "Stored totals with the persisted period-over-period comparison.",
            )
            self.kpi_cards(document.kpis)
            rows = []
            for card in document.kpis:
                rows.append(
                    [
                        card.label,
                        card.value_text if card.available else "Unavailable",
                        (
                            f"{card.comparison.change_percent:+.1f}%"
                            if card.comparison is not None
                            and card.comparison.change_percent is not None
                            else "—"
                        ),
                        card.direction.title(),
                        card.comparison.label_a if card.comparison is not None else "—",
                    ]
                )
            self.table(
                ["Metric", "Value", "Change", "Direction", "Compared with"],
                rows,
                [96, 112, 62, 70, _USABLE_WIDTH - 340],
            )

        for section in document.sections:
            self.new_page()
            self.section_heading(section.title, section.subtitle)
            for paragraph in section.paragraphs:
                if paragraph != section.subtitle:
                    self.paragraph(paragraph)
            for bullet in section.bullets:
                self.bullets([bullet])
            for entry in section.charts:
                self.chart(entry.chart, entry.interpretation)

        if document.insights:
            self.new_page()
            self.section_heading("Key insights")
            for index, insight in enumerate(document.insights, start=1):
                self.subheading(f"{index:02d} · {insight.headline}")
                self.paragraph(f"Evidence: {insight.evidence}", size=9, color=_MUTED)
                self.paragraph(insight.implication)
                if insight.action:
                    self.paragraph(f"Next: {insight.action}", size=9, color=_MUTED)
                self.y -= 4

        if document.risks or document.opportunities:
            self.new_page()
            self.section_heading("Risks and opportunities")
            if document.risks:
                self.subheading("Risks")
                for risk in document.risks:
                    self.paragraph(f"{risk.title} — {risk.detail}", size=9)
                    self.paragraph(f"Evidence: {risk.evidence}", size=8.5, color=_MUTED)
            if document.opportunities:
                self.subheading("Opportunities")
                for item in document.opportunities:
                    self.paragraph(f"{item.title} — {item.detail}", size=9)
                    self.paragraph(f"Evidence: {item.evidence}", size=8.5, color=_MUTED)

        if document.recommendations:
            self.new_page()
            self.section_heading(
                "Prioritised recommendations",
                "Advisory only; every action requires human approval.",
            )
            for index, item in enumerate(document.recommendations, start=1):
                self.subheading(f"{index:02d} · [{item.priority.upper()}] {item.title}")
                self.paragraph(f"Why it matters: {item.detail}")
                self.paragraph(item.rationale, size=9, color=_MUTED)
                self.paragraph(f"Next step: {item.next_step}", size=9, color=_MUTED)
                self.y -= 3

        self.new_page()
        self.section_heading("Conclusion")
        for paragraph in document.conclusion.paragraphs:
            self.paragraph(paragraph)

        self.new_page()
        self.section_heading("Appendix")
        appendix = document.appendix
        self.subheading("Metric definitions")
        for definition in appendix.metric_definitions:
            self.paragraph(f"{definition.term}: {definition.definition}", size=9)
        if appendix.methodology:
            self.subheading("Methodology")
            self.bullets(appendix.methodology)
        if appendix.assumptions:
            self.subheading("Assumptions")
            self.bullets(appendix.assumptions)
        if appendix.limitations:
            self.subheading("Limitations")
            self.bullets(appendix.limitations)
        if appendix.excluded_charts:
            self.subheading("Charts not shown")
            self.bullets(appendix.excluded_charts)
        if appendix.mapping:
            self.subheading("Confirmed mapping")
            self.table(
                ["Field", "Source column"],
                [[item.field, item.column] for item in appendix.mapping],
                [150, _USABLE_WIDTH - 150],
            )
        self.subheading("Provenance")
        provenance = document.provenance
        self.bullets(
            [
                f"Scope: {provenance.scope_note}",
                f"Mode: {provenance.mode}",
                f"Dataset versions: {_versions(provenance.dataset_versions)}",
                f"Metric versions: {', '.join(provenance.metric_versions) or 'Not stored'}",
                f"Stored results cited: {len(provenance.result_ids)}",
                f"Filters: {_filters(provenance.filters)}",
            ]
        )


def _serialise(pages: list[_Page]) -> bytes:
    objects: list[bytes] = []

    def add(value: bytes) -> int:
        objects.append(value)
        return len(objects)

    catalog_id = add(b"")
    pages_id = add(b"")
    regular_font_id = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    bold_font_id = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )
    ext_gstate_id = add(b"<< /Type /ExtGState /ca 0.35 /CA 0.35 >>")
    ext_gstate_2_id = add(b"<< /Type /ExtGState /ca 0.55 /CA 0.55 >>")
    ext_gstate_3_id = add(b"<< /Type /ExtGState /ca 0.75 /CA 0.75 >>")

    page_ids: list[int] = []
    for page in pages:
        stream = "\n".join(page.commands).encode("cp1252", errors="replace")
        content_id = add(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
        page_id = add(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {_PAGE_WIDTH} {_PAGE_HEIGHT}] "
                f"/Resources << /Font << /F1 {regular_font_id} 0 R /F2 {bold_font_id} 0 R >> "
                f"/ExtGState << /GS1 {ext_gstate_id} 0 R "
                f"/GS2 {ext_gstate_2_id} 0 R /GS3 {ext_gstate_3_id} 0 R >> >> "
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


def _versions(values: list[int]) -> str:
    return ", ".join(f"v{value}" for value in values) or "Not stored"


def _filters(filters: list) -> str:
    if not filters:
        return "None"
    return ", ".join(
        f"{getattr(item, 'field', 'filter')}: {', '.join(getattr(item, 'values', []))}"
        for item in filters
    )


def _text_width(text: str, size: float, *, bold: bool = False) -> float:
    """Measured advance width of ``text`` in points for the embedded font."""

    table = _HELVETICA_BOLD_WIDTHS if bold else _HELVETICA_WIDTHS
    total = 0
    for char in _pdf_safe(str(text)):
        code = ord(char)
        if 32 <= code <= 126:
            total += table[code - 32]
        else:
            total += _EXTRA_GLYPH_WIDTHS.get(char, _WIDE_GLYPH_WIDTH)
    return total * size / 1000.0


def _fit(text: str, max_width: float, size: float, *, bold: bool = False) -> str:
    """Truncate ``text`` with an ellipsis so it fits ``max_width`` points."""

    value = str(text)
    if _text_width(value, size, bold=bold) <= max_width + 0.01:
        return value
    ellipsis = "…"
    budget = max_width - _text_width(ellipsis, size, bold=bold)
    if budget <= 0:
        return ""
    kept: list[str] = []
    used = 0.0
    for char in value:
        advance = _text_width(char, size, bold=bold)
        if used + advance > budget:
            break
        kept.append(char)
        used += advance
    return "".join(kept).rstrip() + ellipsis


def _break_word(word: str, max_width: float, size: float, *, bold: bool = False) -> list[str]:
    """Split a token that is wider than the line into drawable chunks."""

    if _text_width(word, size, bold=bold) <= max_width + 0.01:
        return [word]
    chunks: list[str] = []
    current = ""
    for char in word:
        if current and _text_width(current + char, size, bold=bold) > max_width:
            chunks.append(current)
            current = char
        else:
            current += char
    if current:
        chunks.append(current)
    return chunks


def _wrap(text: str, max_width: float, size: float, *, bold: bool = False) -> list[str]:
    """Wrap ``text`` into lines no wider than ``max_width`` points."""

    words = str(text).split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        for chunk in _break_word(word, max_width, size, bold=bold):
            candidate = f"{current} {chunk}" if current else chunk
            if current and _text_width(candidate, size, bold=bold) > max_width + 0.01:
                lines.append(current)
                current = chunk
            else:
                current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def _escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _pdf_safe(value: str) -> str:
    for token, replacement in (
        ("₹", "INR "),
        ("€", "EUR "),
        ("£", "GBP "),
        ("¥", "JPY "),
        ("−", "-"),
        ("‑", "-"),
        ("–", "-"),
        ("—", "-"),
        ("·", "-"),
        ("’", "'"),
        ("‘", "'"),
        ("“", '"'),
        ("”", '"'),
        ("→", "->"),
        ("≈", "~"),
        ("≤", "<="),
        ("≥", ">="),
    ):
        value = value.replace(token, replacement)
    return value.encode("cp1252", errors="replace").decode("cp1252")


def _rgb(color: str) -> tuple[float, float, float]:
    value = color.lstrip("#")
    if len(value) != 6:
        return _ACCENT
    return tuple(int(value[index : index + 2], 16) / 255 for index in (0, 2, 4))  # type: ignore[return-value]


def _num(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _fill(color: tuple[float, float, float]) -> str:
    return f"{_num(color[0])} {_num(color[1])} {_num(color[2])} rg"


def _stroke(color: tuple[float, float, float]) -> str:
    return f"{_num(color[0])} {_num(color[1])} {_num(color[2])} RG"


__all__ = ["build_document_pdf"]
