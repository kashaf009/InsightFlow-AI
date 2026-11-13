"""Styled, formula-free Excel workbook for the v2 report document.

The workbook is a second rendering of the same ``ReportDocument`` used by the
web reader and the PDF. Values are written as typed numbers; no cell contains a
formula and nothing is recalculated in Excel. Charts are native Excel charts
built from the stored chart series, so an opened workbook can be re-styled but
cannot drift from the report.
"""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.chart import BarChart, DoughnutChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.worksheet import Worksheet

from ..schemas.report_content import ReportContent
from ..schemas.report_document import ReportDocument

_NAVY = "0D2347"
_NAVY_DEEP = "071733"
_ACCENT = "38BDF8"
_ICE = "BAE6FD"
_FOAM = "EEF7FF"
_MUTED = "7F9AB9"
_RULE = "D6E4F5"
_POSITIVE = "167A5B"
_NEGATIVE = "B32E4A"

_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor=_NAVY)
_TITLE_FONT = Font(name="Calibri", size=18, bold=True, color=_NAVY)
_SUBTITLE_FONT = Font(name="Calibri", size=11, color=_MUTED)
_LABEL_FONT = Font(name="Calibri", size=9, bold=True, color=_ACCENT)
_VALUE_FONT = Font(name="Calibri", size=11, color="0F172A")
_WRAP = Alignment(wrap_text=True, vertical="top")
_TOP = Alignment(vertical="top")
_THIN = Side(style="thin", color=_RULE)
_BORDER = Border(bottom=_THIN)

_MAX_CHARTS = 14
_MAX_INSIGHTS = 24
_MAX_RECOMMENDATIONS = 12


def build_report_xlsx(document: ReportDocument) -> bytes:
    """Return a styled workbook for one report document."""

    workbook = Workbook()
    workbook.remove(workbook.active)
    workbook.properties.creator = "InsightFlow AI"
    workbook.properties.title = document.title
    workbook.properties.subject = document.subtitle
    workbook.properties.created = document.generated_at
    workbook.properties.modified = document.generated_at

    _cover_sheet(workbook, document)
    _executive_sheet(workbook, document)
    _kpi_sheet(workbook, document)
    _insight_sheet(workbook, document)
    _section_sheets(workbook, document)
    _chart_sheet(workbook, document)
    _risk_sheet(workbook, document)
    _recommendation_sheet(workbook, document)
    _quality_sheet(workbook, document)
    _appendix_sheet(workbook, document)

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def build_legacy_report_xlsx(content: ReportContent) -> bytes:
    """Minimal styled workbook for reports stored before the v2 document."""

    workbook = Workbook()
    workbook.remove(workbook.active)
    workbook.properties.creator = "InsightFlow AI"
    workbook.properties.title = content.title
    workbook.properties.created = content.generated_at
    workbook.properties.modified = content.generated_at

    sheet = workbook.create_sheet("Cover")
    sheet.sheet_properties.tabColor = _ACCENT[:6]
    _title(sheet, content.title, content.executive_summary)
    row = 5
    for label, value in (
        ("Dataset", content.dataset_name),
        ("Generated", content.generated_at.strftime("%d %b %Y %H:%M UTC")),
        ("Format", "Legacy report (v1)"),
    ):
        _meta_row(sheet, row, label, value)
        row += 2

    summary = workbook.create_sheet("Executive Summary")
    summary.sheet_properties.tabColor = _ACCENT[:6]
    _title(summary, "Executive summary")
    _paragraphs(summary, content.executive_summary, start_row=3)

    if content.kpis:
        kpis = workbook.create_sheet("KPIs")
        kpis.sheet_properties.tabColor = _ACCENT[:6]
        _table(
            kpis,
            ["Metric", "Value", "Formatted", "Unit", "Available", "Reason"],
            [
                [
                    item.label,
                    item.value,
                    item.formatted,
                    item.unit,
                    "Yes" if item.available else "No",
                    item.reason,
                ]
                for item in content.kpis
            ],
            start_row=1,
            widths=[26, 16, 20, 18, 12, 44],
        )

    section_titles = [section.title for section in content.sections if section.title]
    if section_titles:
        sections = workbook.create_sheet("Analysis")
        sections.sheet_properties.tabColor = _ACCENT[:6]
        row = 1
        for section in content.sections:
            sections.cell(row=row, column=1, value=section.title).font = Font(
                bold=True, size=12, color=_NAVY
            )
            row += 1
            for paragraph in section.paragraphs:
                sections.cell(row=row, column=1, value=paragraph).alignment = _WRAP
                row += 1
            for bullet in section.bullets:
                sections.cell(row=row, column=1, value=f"• {bullet}").alignment = _WRAP
                row += 1
            row += 1
        sections.column_dimensions["A"].width = 110

    if content.insights:
        insights = workbook.create_sheet("Insights")
        insights.sheet_properties.tabColor = _ACCENT[:6]
        _table(
            insights,
            ["Insight"],
            [[item] for item in content.insights],
            start_row=1,
            widths=[110],
        )

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


# -- sheets -----------------------------------------------------------------


def _cover_sheet(workbook: Workbook, document: ReportDocument) -> None:
    sheet = _sheet(workbook, "Cover", document.cover.accent)
    cover = document.cover
    sheet["A1"] = "INSIGHTFLOW AI"
    sheet["A1"].font = _LABEL_FONT
    sheet["A3"] = cover.title
    sheet["A3"].font = _TITLE_FONT
    sheet["A3"].alignment = Alignment(wrap_text=True, vertical="top")
    sheet.merge_cells("A3:F3")
    sheet.row_dimensions[3].height = 34
    sheet["A4"] = cover.subtitle
    sheet["A4"].font = _SUBTITLE_FONT
    sheet.merge_cells("A4:F4")

    meta = (
        ("Dataset", cover.dataset_name),
        ("Domain", cover.domain),
        ("Period", cover.period),
        ("Generated", cover.generated_at.strftime("%d %b %Y %H:%M UTC")),
        ("Prepared by", cover.prepared_by),
        ("Rows", f"{document.dataset.row_count:,}"),
        ("Currency", document.dataset.currency or "Not stored"),
        (
            "Stored results",
            f"{len(document.provenance.result_ids)} cited source"
            + ("s" if len(document.provenance.result_ids) != 1 else ""),
        ),
    )
    row = 6
    for label, value in meta:
        _meta_row(sheet, row, label, value)
        row += 2

    sheet["A21"] = cover.confidentiality_note
    sheet["A21"].font = Font(size=9, italic=True, color=_MUTED)
    sheet["A21"].alignment = _WRAP
    sheet.merge_cells("A21:F21")
    _widths(sheet, [18, 26, 18, 18, 18, 18])
    _print(sheet, landscape=False)


def _executive_sheet(workbook: Workbook, document: ReportDocument) -> None:
    sheet = _sheet(workbook, "Executive Summary")
    _title(sheet, "Executive summary", document.executive_summary.narrative[0] if document.executive_summary.narrative else "")
    row = 4
    for paragraph in document.executive_summary.narrative:
        row = _paragraph(sheet, row, paragraph)
    for heading, items in (
        ("Headline values", document.executive_summary.kpi_highlights),
        ("Positives", document.executive_summary.positives),
        ("Watch points", document.executive_summary.negatives),
        ("Observations", document.executive_summary.observations),
        ("Priority actions", document.executive_summary.recommendations_summary),
    ):
        if not items:
            continue
        row = _section_row(sheet, row, heading)
        for item in items:
            row = _bullet(sheet, row, item)
        row += 1
    _widths(sheet, [112])
    _print(sheet)


def _kpi_sheet(workbook: Workbook, document: ReportDocument) -> None:
    sheet = _sheet(workbook, "KPIs")
    _title(sheet, "KPI performance", "Stored totals with the persisted period comparison.")
    rows = []
    for card in document.kpis:
        rows.append(
            [
                card.label,
                card.value if card.available else None,
                card.value_text if card.available else "Unavailable",
                (
                    card.comparison.change_percent / 100
                    if card.comparison is not None
                    and card.comparison.change_percent is not None
                    else None
                ),
                card.direction,
                card.comparison.label_a if card.comparison is not None else None,
                card.explanation,
                "Yes" if card.available else "No",
            ]
        )
    _table(
        sheet,
        [
            "Metric",
            "Value",
            "Formatted value",
            "Change",
            "Direction",
            "Compared with",
            "Explanation",
            "Available",
        ],
        rows,
        start_row=4,
        widths=[26, 16, 22, 12, 12, 24, 52, 11],
        freeze="A5",
    )
    for offset, card in enumerate(document.kpis, start=5):
        if card.value is None:
            continue
        cell = sheet.cell(row=offset, column=2)
        if card.unit in {"currency", "currency_per_order"}:
            cell.number_format = "#,##0.00"
        else:
            cell.number_format = "#,##0"
        change_cell = sheet.cell(row=offset, column=4)
        change_cell.number_format = '+0.0%;-0.0%;0.0%'
        if card.direction == "improved":
            change_cell.font = Font(size=10, bold=True, color=_POSITIVE)
        elif card.direction == "declined":
            change_cell.font = Font(size=10, bold=True, color=_NEGATIVE)
    _print(sheet, landscape=True)


def _insight_sheet(workbook: Workbook, document: ReportDocument) -> None:
    if not document.insights:
        return
    sheet = _sheet(workbook, "Insights")
    _title(sheet, "Key insights", "Each item cites the stored evidence behind it.")
    rows = [
        [
            index,
            insight.severity,
            insight.headline,
            insight.evidence,
            insight.explanation,
            insight.implication,
            insight.action,
        ]
        for index, insight in enumerate(document.insights[:_MAX_INSIGHTS], start=1)
    ]
    _table(
        sheet,
        ["#", "Severity", "Headline", "Evidence", "Explanation", "Implication", "Action"],
        rows,
        start_row=4,
        widths=[6, 12, 40, 34, 34, 34, 30],
        freeze="A5",
    )
    for row in range(5, 5 + len(rows)):
        severity = str(sheet.cell(row=row, column=2).value or "")
        if severity == "positive":
            sheet.cell(row=row, column=2).font = Font(size=10, bold=True, color=_POSITIVE)
        elif severity in {"negative", "risk", "caution"}:
            sheet.cell(row=row, column=2).font = Font(size=10, bold=True, color=_NEGATIVE)
    _print(sheet, landscape=True)


def _section_sheets(workbook: Workbook, document: ReportDocument) -> None:
    for section in document.sections:
        sheet = _sheet(workbook, section.title, document.cover.accent)
        _title(sheet, section.title, section.subtitle)
        row = 4
        for paragraph in section.paragraphs:
            if paragraph == section.subtitle:
                continue
            row = _paragraph(sheet, row, paragraph)
        for bullet in section.bullets:
            row = _bullet(sheet, row, bullet)
        for entry in section.charts:
            chart = entry.chart
            row = _section_row(sheet, row, chart.title)
            row = _paragraph(sheet, row, chart.subtitle)
            row = _paragraph(sheet, row, entry.interpretation, muted=True)
            row = _chart_table(sheet, row, chart.table.columns, chart.table.rows)
            row += 1
        _widths(sheet, [30, 18, 18, 18, 18, 18])
        _print(sheet, landscape=True)


def _chart_sheet(workbook: Workbook, document: ReportDocument) -> None:
    charts = [entry.chart for section in document.sections for entry in section.charts]
    if not charts:
        return
    sheet = _sheet(workbook, "Charts")
    _title(sheet, "Charts", "Native Excel charts built from the same stored series.")
    row = 4
    for chart in charts[:_MAX_CHARTS]:
        row = _chart_block(sheet, row, chart)
        row += 2
    _widths(sheet, [28, 16, 16, 16, 16, 16])
    _print(sheet, landscape=True)


def _chart_block(sheet: Worksheet, row: int, chart) -> int:
    sheet.cell(row=row, column=1, value=chart.title).font = Font(
        bold=True, size=12, color=_NAVY
    )
    sheet.cell(row=row, column=2, value=f"{chart.type} · {chart.unit}").font = Font(
        size=9, color=_MUTED
    )
    row += 1
    if chart.subtitle:
        sheet.cell(row=row, column=1, value=chart.subtitle).font = Font(
            size=9, color=_MUTED
        )
        row += 1
    if chart.annotation is not None:
        sheet.cell(
            row=row,
            column=1,
            value=f"{chart.annotation.label}"
            + (f" · {chart.annotation.detail}" if chart.annotation.detail else ""),
        ).font = Font(size=9, italic=True, color=_MUTED)
        row += 1

    if chart.type == "box" and chart.distribution is not None:
        box = chart.distribution
        row += 1
        for label, value in (
            ("Minimum", box.minimum),
            ("P25", box.p25),
            ("Median", box.median),
            ("P75", box.p75),
            ("Maximum", box.maximum),
        ):
            sheet.cell(row=row, column=1, value=label).font = _LABEL_FONT
            sheet.cell(row=row, column=2, value=value).number_format = "#,##0.00"
            row += 1
        return row

    if chart.type == "donut":
        entries = [
            (chart.categories[index] if index < len(chart.categories) else series.label,
             series.values[0] if series.values else 0.0)
            for index, series in enumerate(chart.series)
        ]
        header = ["Category", chart.y_axis.label or "Value"]
        rows = [[label, value] for label, value in entries]
    else:
        categories = (
            chart.categories[: len(chart.series[0].values)] if chart.series else []
        )
        header = ["Category"] + [series.label for series in chart.series]
        rows = [
            [category]
            + [
                series.values[index] if index < len(series.values) else None
                for series in chart.series
            ]
            for index, category in enumerate(categories)
        ]

    for column, label in enumerate(header, start=1):
        cell = sheet.cell(row=row, column=column, value=label)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = _TOP
    header_row = row
    row += 1
    for values in rows:
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row, column=column, value=value)
            cell.font = _VALUE_FONT
            if column > 1:
                cell.number_format = (
                    "#,##0.00" if chart.value_format == "currency" else "#,##0.###"
                )
        row += 1

    if not rows:
        return row

    category_reference = Reference(
        sheet,
        min_col=1,
        min_row=header_row + 1,
        max_row=header_row + len(rows),
    )
    if chart.type == "donut":
        plot = DoughnutChart()
        plot.holeSize = 55
        data = Reference(
            sheet,
            min_col=2,
            min_row=header_row,
            max_row=header_row + len(rows),
        )
        plot.add_data(data, titles_from_data=True)
        plot.set_categories(category_reference)
        plot.dataLabels = DataLabelList()
        plot.dataLabels.showVal = True
    elif chart.type == "line":
        plot = LineChart()
        data = Reference(
            sheet,
            min_col=2,
            max_col=len(chart.series) + 1,
            min_row=header_row,
            max_row=header_row + len(rows),
        )
        plot.add_data(data, titles_from_data=True)
        plot.set_categories(category_reference)
    elif chart.type in {"bar", "comparison", "waterfall"}:
        plot = BarChart()
        plot.type = "bar" if chart.orientation == "horizontal" else "col"
        data = Reference(
            sheet,
            min_col=2,
            max_col=len(chart.series) + 1,
            min_row=header_row,
            max_row=header_row + len(rows),
        )
        plot.add_data(data, titles_from_data=True)
        plot.set_categories(category_reference)
        plot.gapWidth = 60
    else:
        return row

    plot.title = chart.title
    plot.height = 8.5
    plot.width = 16
    plot.legend.position = "b"
    plot.y_axis.title = chart.y_axis.label
    plot.x_axis.title = chart.x_axis.label
    sheet.add_chart(plot, f"H{header_row}")
    return row


def _risk_sheet(workbook: Workbook, document: ReportDocument) -> None:
    if not document.risks and not document.opportunities:
        return
    sheet = _sheet(workbook, "Risks & Opportunities")
    _title(sheet, "Risks and opportunities", "Derived only from stored insight severities.")
    rows: list[list[object]] = []
    for risk in document.risks:
        rows.append(["Risk", risk.severity, risk.title, risk.detail, risk.evidence])
    for item in document.opportunities:
        rows.append(["Opportunity", item.severity, item.title, item.detail, item.evidence])
    _table(
        sheet,
        ["Kind", "Severity", "Title", "Detail", "Evidence"],
        rows,
        start_row=4,
        widths=[14, 12, 40, 44, 40],
        freeze="A5",
    )
    _print(sheet, landscape=True)


def _recommendation_sheet(workbook: Workbook, document: ReportDocument) -> None:
    if not document.recommendations:
        return
    sheet = _sheet(workbook, "Recommendations")
    _title(
        sheet,
        "Prioritised recommendations",
        "Advisory only; every action requires human approval.",
    )
    rows = [
        [
            index,
            item.priority,
            item.title,
            item.detail,
            item.rationale,
            item.next_step,
            item.source,
        ]
        for index, item in enumerate(
            document.recommendations[:_MAX_RECOMMENDATIONS], start=1
        )
    ]
    _table(
        sheet,
        ["#", "Priority", "Title", "Why it matters", "Rationale", "Next step", "Source"],
        rows,
        start_row=4,
        widths=[6, 11, 36, 38, 40, 36, 16],
        freeze="A5",
    )
    for row in range(5, 5 + len(rows)):
        priority = str(sheet.cell(row=row, column=2).value or "")
        color = {"high": _NEGATIVE, "medium": "A9781C", "low": _POSITIVE}.get(priority)
        if color:
            sheet.cell(row=row, column=2).font = Font(size=10, bold=True, color=color)
    _print(sheet, landscape=True)


def _quality_sheet(workbook: Workbook, document: ReportDocument) -> None:
    sheet = _sheet(workbook, "Data Quality")
    _title(sheet, "Data quality", "Signals recorded by the stored dataset profile.")
    quality = document.dataset.quality
    rows = [
        ["Rows analysed", quality.row_count],
        ["Columns", quality.column_count if quality.column_count is not None else "Not profiled"],
        [
            "Missing cells (%)",
            quality.missing_value_percent
            if quality.missing_value_percent is not None
            else "Not profiled",
        ],
        [
            "Duplicate rows",
            quality.duplicate_row_count
            if quality.duplicate_row_count is not None
            else "Not profiled",
        ],
        ["Anomalies", quality.anomaly_count],
        ["Unavailable metrics", quality.unavailable_metrics],
        ["Note", quality.note],
    ]
    _table(sheet, ["Signal", "Value"], rows, start_row=4, widths=[30, 80])
    row = 4 + len(rows) + 2
    if quality.warnings:
        row = _section_row(sheet, row, "Warnings")
        for warning in quality.warnings:
            row = _bullet(sheet, row, warning)
    if document.appendix.assumptions:
        row = _section_row(sheet, row, "Assumptions")
        for assumption in document.appendix.assumptions:
            row = _bullet(sheet, row, assumption)
    _print(sheet)


def _appendix_sheet(workbook: Workbook, document: ReportDocument) -> None:
    sheet = _sheet(workbook, "Appendix")
    _title(sheet, "Appendix", "Method, definitions, limitations and provenance.")
    row = 4
    appendix = document.appendix
    row = _section_row(sheet, row, "Metric definitions")
    for definition in appendix.metric_definitions:
        sheet.cell(
            row=row, column=1, value=f"{definition.term}: {definition.definition}"
        ).alignment = _WRAP
        row += 1
    row += 1
    for heading, items in (
        ("Methodology", appendix.methodology),
        ("Assumptions", appendix.assumptions),
        ("Limitations", appendix.limitations),
        ("Charts not shown", appendix.excluded_charts),
    ):
        if not items:
            continue
        row = _section_row(sheet, row, heading)
        for item in items:
            row = _bullet(sheet, row, item)
        row += 1
    if appendix.mapping:
        row = _section_row(sheet, row, "Confirmed mapping")
        for item in appendix.mapping:
            sheet.cell(row=row, column=1, value=item.field).font = _LABEL_FONT
            sheet.cell(row=row, column=2, value=item.column)
            row += 1
        row += 1
    provenance = document.provenance
    row = _section_row(sheet, row, "Provenance")
    for label, value in (
        ("Scope", provenance.scope_note),
        ("Mode", provenance.mode),
        (
            "Dataset versions",
            ", ".join(f"v{item}" for item in provenance.dataset_versions) or "Not stored",
        ),
        ("Metric versions", ", ".join(provenance.metric_versions) or "Not stored"),
        ("Stored results cited", str(len(provenance.result_ids))),
        ("Currency", provenance.currency or "Not stored"),
    ):
        sheet.cell(row=row, column=1, value=label).font = _LABEL_FONT
        sheet.cell(row=row, column=2, value=value).alignment = _WRAP
        row += 1
    _widths(sheet, [30, 96])
    _print(sheet)


# -- primitives -------------------------------------------------------------


def _sheet(workbook: Workbook, name: str, accent: str | None = None) -> Worksheet:
    sheet = workbook.create_sheet(_unique_name(workbook, name))
    if accent:
        sheet.sheet_properties.tabColor = accent.lstrip("#")[:6]
    return sheet


def _unique_name(workbook: Workbook, name: str) -> str:
    cleaned = "".join(
        "-" if character in "[]:*?/\\" else character for character in name
    ).strip()
    base = (cleaned or "Sheet")[:31]
    candidate = base
    index = 2
    while candidate in workbook.sheetnames:
        suffix = f" ({index})"
        candidate = f"{base[: 31 - len(suffix)]}{suffix}"
        index += 1
    return candidate


def _title(sheet: Worksheet, title: str, subtitle: str | None = None) -> None:
    sheet["A1"] = title
    sheet["A1"].font = _TITLE_FONT
    sheet.merge_cells("A1:H1")
    if subtitle:
        sheet["A2"] = subtitle
        sheet["A2"].font = _SUBTITLE_FONT
        sheet["A2"].alignment = _WRAP
        sheet.merge_cells("A2:H2")
        sheet.row_dimensions[2].height = 28


def _meta_row(sheet: Worksheet, row: int, label: str, value: object) -> None:
    sheet.cell(row=row, column=1, value=label.upper()).font = _LABEL_FONT
    cell = sheet.cell(row=row, column=2, value=value)
    cell.font = _VALUE_FONT
    cell.alignment = _WRAP


def _paragraphs(sheet: Worksheet, paragraphs: list[str], start_row: int) -> int:
    row = start_row
    for paragraph in paragraphs:
        row = _paragraph(sheet, row, paragraph)
    return row


def _paragraph(sheet: Worksheet, row: int, text: str | None, *, muted: bool = False) -> int:
    if not text:
        return row
    cell = sheet.cell(row=row, column=1, value=text)
    cell.font = Font(size=10, color=_MUTED if muted else "0F172A")
    cell.alignment = _WRAP
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
    sheet.row_dimensions[row].height = max(15, 15 * (len(text) // 110 + 1))
    return row + 1


def _bullet(sheet: Worksheet, row: int, text: str) -> int:
    cell = sheet.cell(row=row, column=1, value=f"• {text}")
    cell.font = Font(size=10, color="0F172A")
    cell.alignment = _WRAP
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
    sheet.row_dimensions[row].height = max(15, 15 * (len(text) // 108 + 1))
    return row + 1


def _section_row(sheet: Worksheet, row: int, title: str) -> int:
    cell = sheet.cell(row=row, column=1, value=title)
    cell.font = Font(size=11, bold=True, color=_NAVY)
    cell.fill = PatternFill("solid", fgColor=_FOAM)
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
    return row + 1


def _table(
    sheet: Worksheet,
    headers: list[str],
    rows: list[list[object]],
    *,
    start_row: int,
    widths: list[int] | None = None,
    freeze: str | None = None,
) -> None:
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(row=start_row, column=column, value=header)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[start_row].height = 24
    for offset, values in enumerate(rows, start=1):
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=start_row + offset, column=column, value=value)
            cell.font = Font(size=10, color="0F172A")
            cell.alignment = _WRAP
            cell.border = _BORDER
    if rows:
        sheet.auto_filter.ref = (
            f"A{start_row}:{get_column_letter(len(headers))}{start_row + len(rows)}"
        )
    if freeze:
        sheet.freeze_panes = freeze
    _widths(sheet, widths or [24] * len(headers))


def _chart_table(
    sheet: Worksheet,
    row: int,
    headers: list[str],
    rows: list[list[str]],
) -> int:
    if not headers:
        return row
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(row=row, column=column, value=header)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
    row += 1
    for values in rows:
        for column, value in enumerate(values, start=1):
            sheet.cell(row=row, column=column, value=value).font = Font(size=10)
        row += 1
    return row


def _widths(sheet: Worksheet, widths: list[int]) -> None:
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def _print(sheet: Worksheet, *, landscape: bool = False) -> None:
    sheet.page_setup.orientation = "landscape" if landscape else "portrait"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    sheet.print_options.horizontalCentered = True
    sheet.oddFooter.center.text = "Confidential · InsightFlow AI"
    sheet.oddFooter.right.text = "Page &P of &N"


__all__ = ["build_legacy_report_xlsx", "build_report_xlsx"]
