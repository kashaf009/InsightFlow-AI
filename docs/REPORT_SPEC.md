# Report specification v2

This document is the contract for a persisted InsightFlow AI report and its
exports. A report is a **view** over the same deterministic results the
dashboard renders. It never recomputes a metric, never invents a value, and
never promises a financial outcome.

## One snapshot, three renderers

```
persisted analysis results
        │
        ▼
AnalyticsSnapshot  ──►  DashboardPresentation
        │                      │
        │                      ├──► dashboard web view
        │                      ├──► ReportDocument v2
        │                      │        ├──► report web reader
        │                      │        ├──► vector PDF
        │                      │        └──► Excel workbook
        │                      └──► legacy report content (v1)
        │
        └──► legacy linear PDF / Excel fallbacks
```

`ReportContent.content_version` is `"2.0"` only when `document` exists.
Reports stored before the document existed keep `"1.0"` and render through the
legacy sections. The document field is additive and optional:

```json
{
  "content_version": "2.0",
  "document": { "document_version": "2.0", "...": "..." }
}
```

## Document shape

`ReportDocument` (`backend/app/schemas/report_document.py`) is the shared body.
Every figure is copied from the `DashboardPresentation`; only layout text
(cover, headings, interpretations) is derived.

| Field | Contents |
|---|---|
| `document_version` | Exactly `"2.0"` |
| `generated_at` | The same timestamp as the dashboard presentation |
| `title`, `subtitle`, `domain` | Report identity |
| `cover` | Title, subtitle, dataset, domain, period, prepared-by, confidentiality note, accent |
| `executive_summary` | Narrative, KPI highlights, positives, negatives, observations, recommendation summary |
| `dataset` | Name, row/column counts, date range, dataset/metric versions, currency, field mapping, quality summary |
| `kpis` | `KpiCard[]` — persisted value text, comparison, direction, explanation, accent, source result |
| `sections` | Ordered analysis sections, each with `ReportChart` items and an interpretation |
| `insights` | Up to eight evidence-gated `Insight` items, ordered by impact |
| `risks` | Negative/risk/caution signals derived from insights |
| `opportunities` | Positive signals derived from insights |
| `recommendations` | Prioritised, advisory actions with rationale and next step |
| `conclusion` | Deterministic closing paragraphs |
| `appendix` | Metric definitions, methodology, assumptions, limitations, excluded charts, quality, mapping |
| `provenance` | Result IDs, dataset/metric versions, filters, currency, scope note, mode |

### Section order

The web reader, PDF and Excel follow the same narrative order:

1. Cover
2. Executive summary
3. Dataset overview
4. KPI performance
5. Analysis sections (trend, category, distribution, comparative, advanced)
6. Insights
7. Risks and opportunities
8. Recommendations
9. Conclusion
10. Appendix
11. Provenance

### Evidence rules

- Charts show only persisted, supported values. A missing metric shows its
  stored reason, never a replacement value.
- Recommendations are advisory. The phrase “No financial outcome is promised”
  is part of the deterministic conclusion.
- Interpretation text under a chart restates the stored annotation or table; it
  never adds a number.
- Box plots are shown only when the presentation has profiled data
  (`profile_result_id`); otherwise the chart is excluded and listed in the
  appendix.

### Currency and formatting

- The currency token comes from the persisted assumption
  (`One currency token was detected: ₹.`). There is no `$` fallback.
- KPI values use the server-formatted `value_text` / `formatted` string.
- The PDF uses Helvetica with `/WinAnsiEncoding`, which cannot render `₹`; `_pdf_safe`
  substitutes `INR ` in the PDF only. The web and Excel views keep the persisted
  token. The same encoder maps `−`, curly quotes and arrows to ASCII, and keeps
  `•`, `…`, `×` and `÷` inside WinAnsi so they extract correctly.
- Percentages use one decimal place, signed for deltas.

## Web reader

`frontend/src/features/reports/ReportView.tsx` branches on `content.document`:

- **Document present** → `ReportDocumentView` renders the v2 body. KPI cards,
  insights, section headings and chart cards reuse the dashboard presentation
  components, so the dashboard and report cannot drift.
- **Document absent** → the legacy sections renderer stays available.
- Both modes offer **Download PDF**; the workbook (`.xlsx`) is available through
  `downloadReportXlsx` and `GET /api/v1/reports/{id}/xlsx`.

## PDF layout

`backend/app/services/pdf_layout.py` is an in-house vector writer (no
WeasyPrint dependency). It produces:

- a cover page with the persisted accent;
- running header/footer with `Page N of M`;
- KPI cards, tables, and vector line/bar/donut/waterfall/box charts;
- risks, opportunities, recommendations, conclusion, appendix and provenance;
- a confidentiality line;
- a `%PDF-1.4` prefix and deterministic output for the same document;
- measured Helvetica advance widths for wrapping and truncation, so long
  identifiers hard-break instead of crossing the right margin;
- a final draw-time clamp: no string can extend past the 52 pt right margin.

Vertical bar geometry normalises against the full value span (including
negative values), and chart labels are centred within the space reserved for
them. Tables, KPI cards, chart legends and the header/footer use measured
truncation rather than fixed character counts.

Opacity is confined to `q … Q` blocks with matching `/GS1`–`/GS3` ExtGStates,
so one section cannot change the graphics state of the next. Reports without a
document fall back to the legacy linear writer in `pdf.py`.

## Excel workbook

`backend/app/services/xlsx_report.py` builds a styled, formula-free workbook
with these sheets:

`Cover`, `Executive Summary`, `KPIs`, `Insights`, one sheet per analysis
section, `Charts` (native Excel charts from the stored series),
`Risks & Opportunities`, `Recommendations`, `Data Quality`, `Appendix`.

Reports without a document fall back to `build_legacy_report_xlsx`.

## API

| Method | Path | Response |
|---|---|---|
| `GET` | `/api/v1/reports/{report_id}` | `ReportDetail` including `content.document` |
| `GET` | `/api/v1/reports/{report_id}/pdf` | `application/pdf` |
| `GET` | `/api/v1/reports/{report_id}/xlsx` | Excel workbook |
| `POST` | `/api/v1/reports/{report_id}/regenerate` | Rebuilt `ReportDetail` |

All routes are owner-scoped. Filenames are slugged from the report title.

## Excluded charts

The analysis engine currently supports revenue, units sold, order count and
average order value, with category/product/region dimensions. Scatter plots,
histograms, correlation heatmaps, true stacked bars and funnels have no
persisted data foundation and are therefore listed under “Charts not shown”
rather than approximated.
