# InsightFlow AI — Dashboard & Report Optimization Plan

> Scope: **only** the Dashboard Generation and Professional Report Generation modules.
> The analysis engine, ingestion, mapping, cleaning, auth, and persistence layers are
> **not modified**.
>
> Status: implementation in progress · Owner: engineering · Last updated: 2026-11-13
>
> **Implementation status (2026-11-13):** dashboard Phases 1–3 are shipped
> (`4cbd292`, `d09331a`, `4e65d3b`). Live filtering (Phase 4) is deliberately
> deferred: the stored view remains the default and is labelled as such. Report
> Phases 5–8 are still pending.

---

## 0. Rules of engagement

| Rule | How this plan honours it |
|---|---|
| Do not rebuild the app | Additive schemas + new service modules; existing endpoints keep their contracts |
| Do not modify the analysis engine | `services/analytics.py` is imported, never edited. New query/derivation code lives outside it |
| Do not change unrelated features | Every touched file is listed in §12 with the reason |
| No unnecessary dependencies | Zero new frontend deps. One optional backend dep (WeasyPrint) behind a decision gate with a built-in fallback |
| No hardcoded dataset-specific metrics | All values come from persisted `analysis_results`; only generic presentation arithmetic (share, delta from stored values) is allowed |
| No fabricated insights or values | Rule-based insights require numeric evidence or emit nothing. Unavailable metrics render reasons, never zeros |
| Dashboard and report must match | One `AnalyticsSnapshot` → both deliverables read the same numbers and the same `ChartSpec` objects |
| **Theme is unchanged** | Deep Current dark navy tokens are reused verbatim. No new theme, no light canvas, no palette replacement |
| **Every chart a different colour** | Deterministic 8-slot Deep Current "data spectrum", one accent per chart, stored in `ChartSpec` |
| **3D components used** | Bounded WebGL (2 contexts max) + CSS-3D depth on cards + vector isometric motif in PDF |

### Non-goals

- No new metrics (Profit, Customers, CAC, Retention) — the engine supports only
  `revenue`, `units_sold`, `order_count`, `average_order_value` over `category`,
  `product`, `region`.
- No charts without a persisted data foundation: **scatter, histogram, correlation
  heatmap, true stacked bar, funnel are explicitly out of scope** and will be
  documented as unavailable rather than faked.
- No database migration. New fields are optional and default to `None`.
- No changes to chat orchestration logic beyond passing richer comparison data into
  the existing dashboard-spec builder.

---

## 1. Audited current state

### Dashboard

| Concern | Today | File |
|---|---|---|
| Spec contract | `spec_version=1`, 4 widget types (`kpi`, `line`, `bar`, `table`), 1–12 widgets, `extra="forbid"` | `backend/app/schemas/dashboards.py` |
| Resolution | Widgets resolved from persisted `analysis_results`, strict equality checks | `backend/app/services/dashboards.py` |
| Auto-generation | 4 KPI + 2 line + ≤3 bar + 2 table widgets | `backend/app/services/auto_analysis.py` |
| API | CRUD + regenerate, owner-scoped | `backend/app/api/endpoints/dashboards.py` |
| Web render | Line + horizontal bar + raw tables; no delta; no insights; no sections; no filters; no export | `frontend/src/features/dashboards/DashboardSavedWidget.tsx`, `DashboardDetailView.tsx` |
| Existing 3D | `ws-card` + `data-ws-tilt` on KPI cards only; `WorkspaceEmblem3D` in the header | `globals.css`, `WorkspaceEmblem3D.tsx` |
| Interactivity | None — filters are displayed read-only | `dashboard-detail-model.ts` |

### Report

| Concern | Today | File |
|---|---|---|
| Chat report contract | `ReportContent` v1: 12 fixed text sections, visualisations listed as strings | `schemas/report_content.py`, `services/report_content.py` |
| Dashboard report contract | Separate `Report` model: KPIs + quality notes + findings | `schemas/reports.py`, `services/reports.py` |
| PDF | Hand-rolled PDF 1.4, Helvetica, single column, no cover/tables/charts/page numbers | `services/pdf.py` |
| Exports | CSV + HTML only | `services/exports.py` |
| Web render | Sections of text, no charts | `frontend/src/features/reports/ReportView.tsx` |
| Currency | Hard-coded `$` | `pdf.py`, `report_content.py` |

### Data actually available (the honest ceiling)

From `MetricsQueryResponse` / `DashboardWidgetView`:

- `metrics: MetricResult[]` — value, unit, availability, reason
- `groups: MetricGroups` — `{metric, dimension, items[{value, metric_value}], other_group_count}`
- `series: MetricSeries` — `{metric, granularity, buckets[{start, end, value}]}`
- `comparison: ComparisonResult` — `period_a/b`, `metrics[{period_a, period_b, delta, change_percent}]`,
  `contribution: ContributionBlock|null` with per-group `contribution_percent`, `status`
- `date_range`, `filters`, `returns_policy`, `warnings`, `assumptions`, `row_count`,
  `dataset_version`, `metric_version`, `computed_at`, `anchor_date`

From `DatasetProfile` (when a profile run succeeded):

- row/column counts, `missing_value_count/percent`, `duplicate_row_count`
- per-column `inferred_type`, `missing_percent`, `numeric_summary{min,max,mean,median,p25,p75}`,
  `categorical_summary{distinct_count, top_values}`, `anomalies`

That is enough for every chart in §5 and every insight in §4, and nothing more.

---

## 2. Architecture: one snapshot, two deliverables

```
persisted analysis_results  (untouched)
        │
        ▼
AnalyticsSnapshot                      services/analytics_snapshot.py
  scope · currency · kpis · deltas · groups · series
  comparison · contribution · profile · quality · provenance
        │
        ├─► DashboardPresentation ──► React dashboard
        │      kpis, insights, sections, ChartSpec[], quality
        │
        ├─► ReportDocument ────────► web report + PDF + Excel
        │      cover, exec summary, overview, KPI table, sections,
        │      insights, risks/opportunities, recommendations,
        │      conclusion, appendix, ChartSpec[]
        │
        └─► ChartSpec[] ───────────► Recharts (web) · SVG (PDF) · openpyxl charts (Excel)
```

`ChartSpec` is the consistency contract. It carries the chart type, title, subtitle,
unit, formatted tick labels, series values, legend, accent colour, annotations and
source widget IDs. Dashboard, PDF, and Excel all render the **same object**, so
"dashboard says ₹12,50,000 ⇒ report says ₹12,50,000" is structural, not a promise.

### Hard rules inside the snapshot

1. Values are **copied** from persisted payloads. The only arithmetic permitted:
   share-of-total, percentage from already-stored `delta`/`period_a`, min/max/median
   over stored series or group values, and ordering.
2. Rounding and formatting happen **once**, in `services/formatting.py`. Numeric
   fields stay raw; display strings are derived.
3. No snapshot value may exist without a `result_id` + `dataset_version_id`.
4. Snapshot is deterministic: same inputs ⇒ byte-identical JSON (no `now()` except
   `generated_at`, which is injected).

---

## 3. Theme lock + per-chart colour system

### 3.1 Theme lock

These tokens are used verbatim and may not be replaced:

| Role | Value |
|---|---|
| Page base | `#020a1a` |
| Surface / card | `#071733` (at `/85` alpha) |
| Raised surface | `#0d2347` |
| Card border | `#1b3d6b` |
| Primary accent | `#38bdf8` |
| Glow / links | `#7dd3fc` |
| Highlight text | `#bae6fd` |
| Primary text | `#eef7ff` |
| Secondary text | `#93aac8` |
| Muted metadata | `#7f9ab9` |
| Hairline | `rgba(125,211,252,0.14)` |
| Hairline strong | `rgba(125,211,252,0.26)` |
| Tooltip | `#071733` + border `#2a5486` |

Typography stays Geist / Geist Mono inside `.workspace-shell`; display headings stay
`font-display`. No new fonts, no theme swap, no light BI canvas.

### 3.2 Data spectrum — one accent per chart

Surfaces stay navy. Colour is granted **only to data marks** and to a 12–18% alpha
rim on the card that owns the chart. That keeps the 85/12/3 navy/blue/white ratio
while making every visualisation visually distinct.

| Slot | Name | Hex | Used for |
|---|---|---|---|
| `C1` | aqua | `#38bdf8` | Primary trend (revenue over time) |
| `C2` | sky | `#7dd3fc` | Secondary trend (orders / units) |
| `C3` | periwinkle | `#a5b4fc` | Category / region ranking bar |
| `C4` | lilac | `#c4b5fd` | Distribution (box plot, quality chart) |
| `C5` | ice-cyan | `#67e8f9` | Composition (donut / share) |
| `C6` | seafoam | `#5eead4` | Comparison period B |
| `C7` | sand | `#fcd34d` | Emphasis only — peak bucket, top contributor |
| `C8` | coral | `#fb7185` | Negative / risk only — decline, drag, waterfall decrement |

Semantic tokens (never cycled as decoration):

| Semantics | Hex |
|---|---|
| Positive delta | `#34d399` |
| Negative delta | `#fb7185` |
| Flat / neutral | `#93aac8` |
| Unavailable | `#7f9ab9` + hairline border |

### 3.3 Assignment algorithm

```python
# services/palette.py
SPECTRUM: tuple[str, ...] = (
    "#38bdf8", "#7dd3fc", "#a5b4fc", "#c4b5fd",
    "#67e8f9", "#5eead4", "#fcd34d", "#fb7185",
)
EMPHASIS = {"#fcd34d", "#fb7185"}          # not used for neutral categories
NEUTRAL_SLOTS = ("#38bdf8", "#7dd3fc", "#a5b4fc", "#c4b5fd", "#67e8f9", "#5eead4")


def assign_accents(specs: list[ChartSpec]) -> None:
    """Deterministic: first appearance order of (section, purpose).

    C1..C6 cycle over neutral displays; C7/C8 are reserved for charts whose
    purpose is emphasis/negative and are never handed out as filler.
    """
```

Rules:

1. Accent is assigned **server-side** and stored on `ChartSpec.accent`; the frontend
   never guesses.
2. Within one chart, extra series use tints of the card accent: `100% / 72% / 48%`
   plus distinct dash patterns for lines. So charts differ *from each other* while
   each chart remains internally coherent.
3. `C7`/`C8` only appear when the data is genuinely an emphasis/negative case.
4. 9+ charts: repeat `C1..C6` and differentiate with dash/hatch/opacity, never
   invent a hue.
5. Colour is never the only encoding: legend text, direct end labels, table toggle.
6. Contrast is asserted in a unit test for every spectrum colour against `#071733`
   (≥ 4.5:1), plus a deuteranopia simulation snapshot for multi-series charts.
7. Chrome is fixed regardless of accent: grid `rgba(125,211,252,.10)`, axis text
   `#7f9ab9`, tooltip per §3.1.

### 3.4 Where the accent surfaces

- Chart series (line stroke, bar fill, donut arcs, waterfall bars, box whiskers)
- Card rim: `box-shadow: 0 0 0 1px color-mix(in srgb, var(--ws-accent) 18%, transparent)`
- Section glyph tint and active filter chip
- Report: KPI delta chips, section rules, chart captions, PDF chart strokes
- Excel: header fill tint (20%), chart series colour

---

## 4. Executive KPI layer

### 4.1 Selection

Priority: `revenue` → `average_order_value` → `order_count` → `units_sold`.
Only metrics **present and `available`** in persisted results. Cap at 4 primary
cards; anything extra belongs in the KPI performance section table.

### 4.2 Card contract

```text
KpiCard {
  id, metric, label, unit,
  value, value_text,                       # formatted once
  comparison: { label_a, label_b, value_b, delta, change_percent, direction } | null
  direction: "improved" | "declined" | "flat" | "unknown"
  explanation: str                          # one line, from stored numbers
  source_result_id, accent
}
```

- Delta shown only when the payload carries a `ComparisonMetric` for that metric.
- `direction` uses per-metric favourability (`revenue`/`aov`/`orders`/`units` up = improved).
- Missing comparison ⇒ "No comparable prior period", no 0%, no grey 0.0% chip.
- Unavailable metric ⇒ stored `reason_code` + reason; no zero substitution.
- Currency symbol derived from the persisted assumption
  `"One currency token was detected: ₹."` → `₹`; fallback to unit label.
- Explanation templates are fixed strings, e.g.
  `"Revenue is 18.5% higher than the previous month."`,
  `"Average order value fell 4.2% while orders rose 6.1%."`

### 4.3 Making deltas and contributions universally available

`auto_analysis.py` (dashboard module) already issues a `comparison` query, but today
it requests only `revenue` + `units_sold` and no `group_by`, so **no contribution
block is ever persisted** — which would silently disable insight rules I2/I3 and the
waterfall chart. Change that one query to:

```python
MetricQueryRequest(
    metrics=["revenue", "units_sold", "order_count", "average_order_value"],
    compare=ComparisonRequest(
        period_a=RelativeDateRange(unit="month", count=1, offset=1),
        period_b=RelativeDateRange(unit="month", count=1, offset=0),
    ),
    group_by=first_mapped_dimension,      # category → region → product
    contribution_metric="revenue",
)
```

`_format_value` in the same module also hard-codes `$`; it is replaced by
`services/formatting.py` so observations and dashboard copy use the detected currency.

Existing saved dashboards are untouched; the new comparison payload only enriches
newly generated dashboards, and older ones degrade honestly (no delta chip, no
waterfall/contributor insights).

The waterfall and I2/I3 read `comparison.contribution` straight off the existing
comparison widget view, so **no new widget type and no `spec_version` bump** are
required.

---

## 5. Deterministic insight engine

`services/insights.py` — pure functions, no LLM, no new numbers.

| ID | Signal | Required evidence | Headline template | Action template |
|---|---|---|---|---|
| I1 | Period change | `ComparisonMetric.change_percent` | `Revenue grew 18.5% vs the previous month` | Identify which categories drove the change |
| I2 | Top contributor | `ContributionBlock` positive max | `Home accounts for 62% of the revenue increase` | Protect and scale the leading contributor |
| I3 | Largest drag | `ContributionBlock` negative min | `Garden reduced revenue by ₹42,000` | Review pricing and availability for Garden |
| I4 | Concentration | group share ≥ 60% | `The top category contributes 71% of revenue` | Reduce dependency on a single category |
| I5 | Trend shape | series first/last/peak bucket | `Revenue peaked in December at ₹4.2 lakh` | Compare the peak period's plan and stock |
| I6 | Volume/value divergence | revenue + units comparisons | `Revenue rose while units fell, pointing to price or mix` | Check price and product mix effects |
| I7 | Order economics | AOV + order count comparison | `Average order value increased 9.2%` | Test whether the change is sustainable |
| I8 | Ranking spread | group min/max/median | `The top 3 categories generate 84% of revenue` | Review the long tail for consolidation |
| I9 | Distribution shape | profile `mean` vs `median`, p25/p75 | `Revenue per row is skewed by high-value outliers` | Inspect outliers before forecasting |
| I10 | Data quality | profile missing % or duplicate rows | `5.8% of cells are missing, led by region` | Fix missing or duplicate values before the next review |
| I11 | Unavailable KPI | `reason_code` | `Profit is unavailable because no field is mapped` | Map the required field or hide this KPI |
| I12 | Recurring peaks | ≥2 cycles of same peak month | `Revenue peaks recur in November–December` | Plan inventory around recurring peaks |
| I13 | Even spread | group share < 60% and top-3 < 70% | `Laptops leads category revenue at 17.7% across 19 values` | Track the leading values and review the long tail |
| I14 | Long tail | folded `__other__` ≥ 15% across ≥ 5 products | `20 long-tail products hold 23.7% of revenue` | Review whether the long tail earns its shelf space |
| I15 | Coverage gap | zero-baseline comparison or single-bucket series | `No prior-period revenue exists, so no change is shown` | Include a prior period in the dataset |
| I16 | Profile anomalies | `profile.anomalies` (outliers, negatives, conversion failures) | `5 outlier values are flagged for review` | Review the flagged rows before relying on averages |

Mechanics:

- Each insight carries headline, numeric evidence string, plain-English explanation,
  business implication, optional action, `severity`, `source_widget_ids`, `result_ids`.
- Ranked by impact score (absolute delta share × metric priority + fixed risk boost);
  cap at **8**; dedupe overlapping signals (I1/I6).
- No numeric evidence ⇒ the insight is dropped, not softened.
- Banned-phrase unit test: `will increase`, `guarantees`, `proves`, `because of`,
  `ensures`, `will boost`.
- Language: ≤ 22 words per headline, ≤ 2 sentences per explanation.

---

## 6. Intelligent chart selection

`services/chart_specs.py::select_chart(widget_view, context) -> ChartSpec`.

| Data shape | Chart | Guard / fallback |
|---|---|---|
| Available metric only | KPI card | Max 4 on the strip |
| 1-metric series, ≥ 3 buckets | Line | Area only if single series and no nulls |
| 2+ metrics, same unit | Multi-line | Never mix currency with units/orders |
| 2+ metrics, mixed units | Separate line charts | No dual axis, ever |
| Groups, ranked comparison | Horizontal bar | Top 10 + "Other", label truncation + tooltip |
| Groups, part-to-whole, ≤ 6 items, positive total | Donut | Never for time data; never for negatives |
| Groups, > 6 items | Horizontal bar | Donut disallowed |
| Period A vs B | Grouped comparison bar | Two accents + delta labels |
| `ContributionBlock` present | Waterfall | A total → contributors → B total |
| Profile numeric summary | Box plot | Labelled "Full dataset distribution (not filter-scoped)" |
| `table` widget / nothing chartable | Table | Never render an empty chart |

Every `ChartSpec`:

```text
ChartSpec {
  id, widget_ids[], result_ids[], section,
  type, accent,
  title, subtitle,
  unit, value_format ("currency"|"number"|"percent"|"compact"),
  categories[], series[{ key, label, color, values[] }],
  legend { visible, position, items[] },
  axes { x:{label,ticks[]}, y:{label,ticks[]} },
  annotation | null,
  table_fallback { columns[], rows[][] }
}
```

Presentation rules enforced in code:

- Title ≤ 64 chars, subtitle ≤ 90, zero filler titles ("Chart 1").
- Axis ticks capped: ≤ 8 x-ticks, ≤ 6 y-ticks; compact formatting on ticks, full
  precision in tooltip and table.
- Category labels: truncated at 18 chars with full value in tooltip.
- Unit suffix on the y-axis (e.g. "₹ lakh", "orders").
- Legend only for ≥ 2 series; single series uses a caption instead.

---

## 7. Dashboard composition

### 7.1 Section registry (fixed order, conditional rendering)

| # | Section | Renders when |
|---|---|---|
| 1 | Executive overview | always |
| 2 | KPI performance | ≥ 1 available metric |
| 3 | Key insights | ≥ 1 insight |
| 4 | Trend analysis | ≥ 1 series with ≥ 3 buckets |
| 5 | Category analysis | ≥ 1 groups block |
| 6 | Distribution analysis | profile available |
| 7 | Comparative analysis | `comparison` present |
| 8 | Advanced analytics | concentration/volatility signal exists |
| 9 | Recommendations | ≥ 1 recommendation |
| 10 | Method & provenance | always (collapsible) |

Empty sections are **removed**, never shown as "No data". Duplicate charts are
removed by key `type + metric + dimension + granularity`.

### 7.2 Layout

```
[3D emblem]  Sales performance            as-of · scope chips · [filters] [export]
[ DashboardDepthField3D ]  Executive overview band        (C1 rim)
──────────────────────────────────────────────────────────────────────────────
KPI strip (4)        3D depth cards · delta chip · one-line explanation
──────────────────────────────────────────────────────────────────────────────
Key insights (5–8)   accent-rimmed cards · headline · evidence · meaning · action
──────────────────────────────────────────────────────────────────────────────
Trend analysis       C1 line · C2 area
Category analysis    C3 horizontal bar · C5 donut · C8 waterfall
Distribution         C4 box plot · data-quality strip
Comparative          C6/C1 grouped bars
Advanced             only when signals exist
Recommendations      priority chips (High C8 · Medium C7 · Low C3)
Method & provenance  warnings · assumptions · versions · result IDs
```

Grid: 12 columns, 24px gutter, `min(calc(100% - 48px), 1280px)` envelope.
Breakpoints: KPI 4→2→1, charts 2→1 at `lg`, tables scroll with visible affordance.

### 7.3 Interactivity and filtering

New endpoint:

```
POST /api/v1/dashboards/{dashboard_id}/query
{
  "date_range": {"kind": "relative", "unit": "month", "count": 3} | {"kind":"absolute", ...} | null,
  "filters": [{"field": "region", "values": ["North"]}],
  "returns_policy": "net"
}
→ DashboardDetail + presentation{mode: "live", scope, generated_at}
```

- `services/dashboard_query.py` translates each widget type into a deterministic
  `MetricQueryRequest`, reuses `normalize_table` + `build_metrics_response` +
  the stored mapping + the cleaned Parquet version. **The engine is imported, not modified.**
- Presets: All time, Last 30 days, Last month, Last quarter, Last 12 months, Custom.
- Dimension filters: category / product / region multiselects sourced from the
  stored group values; max 5 filters (engine limit).
- One request per filter change, 250 ms debounce, abort stale requests; the whole
  board updates from the single response — no per-widget recompute in the browser.
- Reset → `GET /dashboards/{id}` (`mode="stored"`), restoring the persisted view.
- Visible `Live` badge + exact scope string whenever `mode="live"`.
- Guardrails: owner scoping, rate limit, max range, response caps; if the Parquet
  artifact is missing, fall back to stored view with a clear message.
- Exports launched while filtered carry the same scope into the report document.

### 7.4 Presentation sanity gate

`assert_presentation_sane()` runs before every response/export:

- every KPI/insight/chart has `result_ids`
- no duplicate chart keys, insight signatures, or sections
- chart type legal for its data shape (no pie/donut on time data, no chart with
  empty categories, no donut with a negative total)
- no all-null series, no NaN/Infinity, percentages within bounds
- tick/label counts bounded, every number formatted
- on failure the widget degrades to a table plus a warning — never a misleading chart

---

## 8. 3D layer

**Principle: 3D is depth, never data encoding.** Perspective foreshortening changes
apparent bar height and pie angles, which is exactly the "misleading visualisation"
prohibited by §11. Depth therefore lives on surfaces, emblems and structure; the data
marks stay flat and honest.

### 8.1 Layer A — WebGL (max 2 contexts per dashboard, 1 per report)

| Component | Location | Purpose |
|---|---|---|
| `WorkspaceEmblem3D` (extend: `accent?: string`, `variant: "chat" \| "dashboard" \| "report"`) | Exec header, report header | Brand continuity; already in use |
| **New** `DashboardDepthField3D.tsx` | Executive overview band | 5–7 layered plates receding in depth, slow pointer parallax; no numbers, no bars |
| **New** `ReportCoverEmblem3D.tsx` | Report web cover | Stacked report-page plates matching the PDF motif |

Guardrails (follow the existing emblem's discipline):

- `dynamic import("three")` — `three` stays in a lazy chunk, never first load
- `IntersectionObserver` pause when off-screen
- `setPixelRatio(Math.min(devicePixelRatio, 2))`
- shared glow-texture cache; full geometry/material/texture disposal on unmount
- `prefers-reduced-motion` ⇒ render one static frame
- WebGL unavailable / `webglcontextlost` ⇒ CSS/SVG isometric fallback
  (same pattern as `.ws-emblem[data-fallback="true"]`)
- `aria-hidden="true"` on decorative canvases

### 8.2 Layer B — CSS-3D depth (all cards, zero WebGL cost)

New tokens/classes in `frontend/src/app/globals.css`:

```css
.ws-depth-card {
  --ws-accent: #38bdf8;
  transform-style: preserve-3d;
  box-shadow:
    inset 0 1px 0 rgba(186, 230, 253, 0.16),
    inset 0 -18px 30px -24px rgba(2, 10, 26, 0.9),
    0 18px 44px -28px rgba(2, 10, 26, 0.95),
    0 0 0 1px color-mix(in srgb, var(--ws-accent) 18%, transparent);
}
.ws-depth-card__lift { transform: translateZ(18px); }   /* title + value only */
.ws-plinth { ... }                                      /* perspective floor under charts */
.ws-section-glyph { ... }                               /* isometric SVG, accent tinted */
```

- **KPI cards:** `ws-card` + `data-ws-tilt` (already wired globally by
  `useWorkspaceMotion` via `WorkspaceShell`) + `ws-depth-card`. Title/value/explanation
  sit on `.ws-depth-card__lift` so the number floats; digits are never transformed.
- **Chart cards:** `data-ws-tilt` at a **reduced max 4°** (vs 7–9° for KPI); tilt is
  suspended while a tooltip is open and during PNG capture. The plot SVG stays on a
  flat `translateZ(0)` plane above `.ws-plinth`; only the header and rim float.
- **Section headers:** inline isometric SVG glyph tinted with the section accent.
- Tilt/reveal disabled under `prefers-reduced-motion` (already handled centrally).

### 8.3 Layer C — Print / export

- WebGL cannot be rasterised by a server-side PDF build and would break determinism,
  so the PDF cover uses a **deterministic vector isometric motif**
  (`services/svg_charts.py::cover_mark`) mirroring the emblem's plate stack in the
  same colours — crisp at any DPI, no raster dependency.
- PNG export captures the **chart SVG** at 2× (data-accurate), never the 3D canvas.
- HTML export inlines the CSS-3D styles; no WebGL.

---

## 9. Professional report

### 9.1 Unified document model

`schemas/report_document.py`, `services/report_document.py`. One builder for chat
reports, dashboard reports, PDF, and Excel.

```text
ReportDocument {
  document_version: "2.0", generated_at, title, subtitle, domain,
  cover { title, dataset_name, domain, period, generated_at, prepared_by,
          confidentiality_note, accent },
  executive_summary { narrative[], kpi_highlights[], positives[], negatives[],
                      observations[], recommendations_summary[] },
  dataset { name, row_count, column_count, date_range, versions,
            mapping[], quality{...} },
  kpis: ReportKpi[],                       # delta, direction, labels, formatted
  sections: AnalysisSection[],             # narrative + bullets + charts + tables + interpretation
  insights: Insight[],
  risks: RiskItem[], opportunities: OpportunityItem[],
  recommendations: PrioritizedRecommendation[],
  conclusion { paragraphs[] },
  appendix { metric_definitions[], methodology[], assumptions[], limitations[] },
  provenance { result_ids[], dataset_version, metric_version, filters, scope, mode }
}
```

Backward compatibility:

- `ReportContent` and `Report` each gain **one optional** `document: ReportDocument | None = None`.
- `ReportKpiItem` gains optional `delta_percent`, `direction`, `comparison_label`,
  `formatted`, `explanation`.
- `content_version` becomes `"2.0"` for new reports; v1 bodies still validate and
  still render via the legacy section renderer.
- No DB migration — the document is stored inside the existing `content_json`.

### 9.2 Page plan

| Page | Content |
|---|---|
| Cover | Title, dataset, analytical domain, reporting period, generation date, prepared-by, confidentiality line, isometric 3D mark |
| 2 | Executive summary — ≤ 4 paragraphs, KPI highlights table, positives, negatives, top 3 actions |
| 3 | Dataset overview — records, columns, date range, mapped variables, data-quality summary, scope, versions |
| 4 | KPI performance — metric cards + table (previous period, change %, direction, period labels) |
| 5–7 | Detailed analysis — Trend, Category, Comparative, Distribution, Advanced (only when relevant) |
| 8 | Key insights — same list as the dashboard |
| 9 | Risks & opportunities + limitations |
| 10 | Prioritised recommendations |
| 11 | Conclusion |
| 12 | Appendix — definitions, methodology, assumptions, provenance |

Each analysis section: heading → 2–4 sentence explanation → evidence bullets → chart →
one-line interpretation below the chart → business interpretation. No long paragraphs.

### 9.3 PDF engine

**Recommended: WeasyPrint + HTML/CSS + inline SVG**, with the existing writer kept as
an automatic fallback.

| Aspect | Decision |
|---|---|
| Layout | A4 portrait, 18 mm margins, 12 mm gutter, CSS page rules |
| Typography | Bundled OFL fonts in `backend/app/assets/fonts/` (Newsreader + Plus Jakarta Sans) so macOS and Docker render identically |
| Header/Footer | Running header: report title (left) / dataset (right), hairline. Footer: confidentiality note (left) / `Page X of Y` (right). Suppressed on the cover |
| Breaks | `break-inside: avoid` on cards, tables, charts; `break-before: page` between major sections; repeated table headers; orphan/widow control |
| Charts | Inline SVG from `ChartSpec`, min 75 mm tall, aspect ratio preserved, never split, caption + interpretation below |
| Tables | Header fill `#f5f4ee`, row rules, right-aligned numerics, no mid-row splits |
| Determinism | `<meta name="dcterms.created">` / `dcterms.modified` set from `generated_at` (WeasyPrint writes these to `/CreationDate`), fixed title/author/subject, pinned font subsetting; equal input ⇒ equal bytes, asserted by a test |
| Compatibility | Title remains in the uncompressed Info dictionary, so the existing "title appears in bytes" assertion still passes; the `%PDF-1.4` prefix assertion is relaxed to `%PDF-` (intentional format change) |
| Fallback | If WeasyPrint import fails, `build_report_pdf` renders the upgraded in-house vector PDF (cover band, headings, tables, embedded chart SVGs via path primitives); the download never fails |

PDF interior: **navy cover and section dividers, body pages on a near-white
navy-tinted sheet** (`#f7fbff`, headings `#0d2347`, rules `#38bdf8`, captions
`#5b7ea6`) so the document stays on-brand but remains readable and printable. Reversible
to a fully dark interior via one token file.

### 9.4 Content rules

- Cover: no fake company names or logos. "Prepared by InsightFlow AI" only.
- Executive summary: ≤ 4 short paragraphs, no jargon, numbers taken from the snapshot.
- Risks/opportunities: derived from the same deterministic rules (concentration,
  decline, quality gaps, unavailable KPIs; growth contributors, positive trend,
  underweighted segments) + explicit limitations.
- Recommendations: merge (a) persisted evidence-linked recommendations from the
  analysis run with original finding/interpretation/action + "advisory only" banner,
  and (b) actions derived from insight rules. Priority: High = decline, unavailable
  core KPI, high concentration; Medium = data-quality gap, single-contributor
  dependency; Low = exploratory follow-ups. Each item states **action / why it
  matters / qualitative expected benefit / next step** — never a monetary promise.
- Document-only datasets: cover, overview, observations, limitations only; state
  explicitly that no revenue metrics were inferred.
- Conclusion: no new claims.

### 9.5 Web report view

`ReportView.tsx` becomes a document reader rendering the same `ReportDocument`:
cover band, sticky contents rail (desktop), executive summary, KPI cards, sections
with the shared chart renderer, insights, risks/opportunities, recommendations,
appendix. Legacy v1 content falls back to today's renderer. A print stylesheet
reproduces the PDF layout for browser printing.

---

## 10. Exports

| Format | Endpoint / mechanism | Notes |
|---|---|---|
| PDF | Upgrade `GET /api/v1/reports/{id}/pdf`; add `GET /api/v1/dashboards/{id}/report.pdf?…scope` | Unified document → WeasyPrint → fallback writer; page breaks, vector charts, headers/footers, page numbers; owner-scoped; rate limited; deterministic |
| Excel | New `GET /api/v1/reports/{id}/xlsx`, `GET /api/v1/dashboards/{id}/xlsx` | `openpyxl` (existing dep). Sheets: Cover, Executive Summary, KPIs, Insights, one per analysis section, Charts (native Excel charts), Data Quality, Appendix. Styled headers, freeze panes, autofilter, column widths, number formats, print setup. Values are typed, never formulas. Row/byte caps |
| PNG | Per-chart download in the dashboard UI | Serialise the chart SVG → canvas at 2× → download. No new dependency |
| CSV | Existing endpoint unchanged | Already formula-safe and tested |
| HTML | Existing dashboard export upgraded to the new layout | Keeps the signed-URL flow and escaping tests |

Shared export UX:

- Menu: `PDF report`, `Excel workbook`, `PNG (this chart)`, `Print`.
- Filenames: `dataset-sales-performance-2026-03-31.pdf`.
- Correct content types, `Cache-Control: private, no-store`, friendly error states.
- Every export button shows a caption describing the current scope.

---

## 11. Consistency, QA, acceptance

### 11.1 Consistency (mandatory)

1. `build_analytics_snapshot()` is the only place values are read/derived.
2. Dashboard, report document, PDF, Excel, and HTML all consume it.
3. The report stores provenance (`result_ids`, versions, scope, mode) so later
   re-exports reproduce rather than recompute.
4. Filtered exports pass and store the same scope and print it on the cover.
5. Rounding happens once (formatter); percentages once (snapshot).
6. Golden test: one fixture dashboard → assert
   `dashboard.kpis[i].value == report.kpis[i].value == xlsx cell == PDF text`,
   and the same for one category share percentage.

### 11.2 Backend tests

- Unit: formatting fixtures, palette/contrast, chart-selector branches, insight rules
  (positive / negative / missing evidence / dedupe / cap), priority assignment,
  currency-token extraction, section registry, snapshot determinism.
- Regression: **all existing** dashboard, report, export tests pass unchanged
  (except the documented `%PDF-` prefix relaxation).
- New API: presentation shape; live query auth/owner/filter bounds/fallback; document
  v2 persistence + regeneration; PDF endpoints; XLSX loads via `openpyxl.load_workbook`;
  content types and disposals.
- Determinism: frozen clock; identical snapshot ⇒ identical PDF/XLSX bytes.
- Edge cases: no date column, document-only dataset, unavailable metrics, missing
  profile, single category, zero/negative revenue, mixed currency, 20+ categories,
  long labels, 1 row, large-dataset bounds, deleted result, corrupted payload.
- Safety: HTML/PDF escaping, no storage paths leaked, owner isolation, rate limits,
  response-size caps.

### 11.3 Frontend tests

- Vitest: presentation adapter, chart config mapping, formatting parity,
  filter reducer + URL state, export helpers, legacy fallback.
- Accessibility: keyboard paths for filters/exports/view toggle, heading order,
  `aria-live` for filter updates, contrast, reduced motion, chart `aria-label`.
- Responsive matrix: 320 / 375 / 768 / 1024 / 1280 / 1440 — no overlap, clipping,
  or horizontal page scroll.
- Visual QA screenshots for three archetypes: full sales data, sparse/no-date data,
  document-only.

### 11.4 Dataset matrix

1. Standard e-commerce file (date, category, product, region, revenue, qty, order id)
2. Quantity × unit price only (derived revenue path)
3. No date column (no trend/comparison; clean degradation)
4. Mixed currency (revenue blocked; reasons shown, no invented numbers)
5. Long labels + 25+ categories (bar truncation, no donut)
6. Document upload (no KPIs; report stays honest)
7. Cleaned vs raw version (provenance shown)

No mock data in production outputs; tests use deterministic fixtures only.

### 11.5 Acceptance criteria

**Dashboard**
- [x] KPI strip shows only real, available metrics with correct values, deltas,
      direction, and explanation
- [x] 5–8 insights, each with a number, meaning, and action; none fabricated
- [x] Sections in the defined order, only when relevant; no duplicate/empty charts
- [x] Every chart has title, subtitle where useful, formatted axes, legend where
      needed, tooltips, and a table alternative
- [x] **Every chart on a dashboard has a distinct accent from the spectrum**
- [x] **3D present**: header emblem, depth field, CSS-3D KPI/chart cards, section
      glyphs — with reduced-motion and no-WebGL fallbacks
- [ ] Filters update KPIs, charts, and insights consistently; reset restores the
      stored view; scope always visible — **deferred to Phase 4; the stored scope
      is visible today and no filter control is shown**
- [ ] No overlap/clipping/unreadable labels/page scroll at 320–1440 px — **requires
      a manual browser pass; automated SSR render tests pass**

**Report**
- [ ] Cover, executive summary, overview, KPI performance, relevant sections,
      insights, risks/opportunities, prioritised recommendations, conclusion, appendix
- [ ] PDF multi-page with header, footer, page numbers, consistent typography,
      professional tables, vector charts, correct page breaks, no overflow
- [ ] Every chart has a title and a one-line interpretation; none split across pages
- [ ] Excel opens cleanly with named sheets, formatting, correct number types
- [ ] Dashboard and report values match exactly, including percentages and scope
- [ ] Legacy reports still open, regenerate, and download

**Exports**
- [ ] PDF, Excel, and PNG work from both dashboard and report pages, owner-scoped,
      correct filenames, useful errors

---

## 12. File-level change map

### Backend — new

```
app/schemas/analytics_snapshot.py
app/schemas/dashboard_presentation.py
app/schemas/insights.py
app/schemas/chart_spec.py
app/schemas/report_document.py
app/services/analytics_snapshot.py
app/services/dashboard_presentation.py
app/services/dashboard_query.py
app/services/insights.py
app/services/chart_specs.py
app/services/palette.py
app/services/formatting.py
app/services/report_document.py
app/services/svg_charts.py
app/services/xlsx_report.py
app/services/pdf_layout.py          # WeasyPrint path
app/assets/report.css
app/assets/fonts/*                 # bundled OFL fonts
tests/fixtures/formatting_cases.json
tests/test_snapshot.py
tests/test_insights.py
tests/test_chart_specs.py
tests/test_palette.py
tests/test_formatting.py
tests/test_dashboard_presentation.py
tests/test_dashboard_query_api.py
tests/test_report_document.py
tests/test_pdf_layout.py
tests/test_xlsx_report.py
tests/test_consistency_golden.py
```

### Backend — modified (additive only)

| File | Change |
|---|---|
| `schemas/dashboards.py` | `DashboardDetail.presentation: DashboardPresentation \| None = None` |
| `schemas/report_content.py` | optional `document`, optional KPI enrichment fields, `content_version` may be `"2.0"` |
| `schemas/reports.py` | optional `document` on `Report` |
| `services/reports.py` | build via `report_document` |
| `services/report_content.py` | build via `report_document`, keep v1 fallback |
| `services/pdf.py` | `build_report_pdf` delegates to `pdf_layout`, falls back to upgraded in-house writer |
| `services/exports.py` | new XLSX builder; upgraded HTML layout |
| `services/auto_analysis.py` | richer comparison request + spec ordering only (dashboard generation) |
| `api/endpoints/dashboards.py` | presentation in responses, `POST /{id}/query`, report/xlsx routes |
| `api/endpoints/reports.py` | document in responses, xlsx route |
| `api/endpoints/exports.py` | xlsx kind |
| `schemas/exports.py` | `ExportKind += "xlsx"` |
| `pyproject.toml` + `uv.lock` + `Dockerfile` | **only if** WeasyPrint is confirmed: add dep + apt libs (pango, cairo, harfbuzz, fonts) |

### Frontend — new

```
src/features/dashboards/presentation/DashboardPresentation.tsx
src/features/dashboards/presentation/ExecutiveHeader.tsx
src/features/dashboards/presentation/KpiStrip.tsx
src/features/dashboards/presentation/InsightPanel.tsx
src/features/dashboards/presentation/SectionBlock.tsx
src/features/dashboards/presentation/ChartCard.tsx
src/features/dashboards/presentation/FilterBar.tsx
src/features/dashboards/presentation/ExportMenu.tsx
src/features/dashboards/presentation/MethodNote.tsx
src/features/dashboards/presentation/charts/LineChart.tsx
src/features/dashboards/presentation/charts/BarChart.tsx
src/features/dashboards/presentation/charts/DonutChart.tsx
src/features/dashboards/presentation/charts/ComparisonChart.tsx
src/features/dashboards/presentation/charts/WaterfallChart.tsx
src/features/dashboards/presentation/charts/BoxPlot.tsx
src/features/dashboards/presentation/DepthCard.tsx
src/features/dashboards/presentation/ChartTableToggle.tsx
src/features/dashboards/DashboardDepthField3D.tsx
src/features/dashboards/useDashboardScope.ts
src/features/dashboards/export.ts
src/features/reports/document/ReportDocumentView.tsx
src/features/reports/document/ReportCover.tsx
src/features/reports/ReportCoverEmblem3D.tsx
src/lib/format.ts
src/lib/export/png.ts
```

### Frontend — modified

| File | Change |
|---|---|
| `features/dashboards/DashboardDetailView.tsx` | render `DashboardPresentation`, keep legacy fallback |
| `features/dashboards/DashboardDetailRoute.tsx` | pass presentation + live-query handler |
| `features/dashboards/DashboardSavedWidget.tsx` | retained until parity verified, then superseded |
| `features/workspace/WorkspaceEmblem3D.tsx` | `accent` prop, `report` variant polish, no behaviour change |
| `features/reports/ReportView.tsx` | document reader + legacy fallback |
| `lib/api/dashboards.ts` | presentation types + `queryDashboard` |
| `lib/api/reports.ts` | document types + `downloadReportXlsx` |
| `app/globals.css` | `.ws-depth-card`, `.ws-plinth`, `.ws-section-glyph`, print styles. **No token changes** |

### Docs

- Update `docs/DASHBOARD_SPEC.md` (presentation + palette + 3D contract)
- Add `docs/REPORT_SPEC.md` (document v2 + PDF layout)
- Note the snapshot contract and the excluded chart types
- Update `docs/PROGRESS.md`

---

## 13. Delivery phases

| Phase | Work | Done when | Est. |
|---|---|---|---|
| 0 | Baseline: run all backend/frontend tests, capture screenshots, confirm decisions, add palette/formatting fixtures | Green baseline + fixtures merged | 0.5 d |
| 1 | `AnalyticsSnapshot`, `formatting`, `palette`, `chart_specs`, `insights` + unit tests | All new unit tests green; engine untouched | 2–3 d |
| 2 | `DashboardPresentation` + API wiring + sanity gate | `presentation` present on detail & regenerate; regression green | 1 d |
| 3 | Dashboard UI: header, depth field, KPI strip, insights, sections, charts, depth cards, method note, responsive/a11y | Acceptance §11.5 dashboard items pass | 2–3 d |
| 4 | Live query endpoint + filter bar + reset + scope badge | Filters update everything from one response; stored default preserved | 2 d |
| 5 | `ReportDocument` builder + web report reader + legacy fallback | Report page renders v2; v1 still renders | 2–3 d |
| 6 | PDF pipeline (WeasyPrint + CSS + SVG charts + fallback), layout QA | Multi-page PDF passes pagination/overflow checks | 3–4 d |
| 7 | Excel exporter + PNG chart export + export menus | `load_workbook` + PNG download verified | 1.5 d |
| 8 | Full QA matrix, consistency golden test, performance pass, docs | All acceptance criteria + docs updated | 1–2 d |

Total ≈ 15–20 working days; backend Phase 1–2 can run in parallel with design work on
Phase 3.

**Shipped:** Phase 1, Phase 2, Phase 3, the dashboard presentation layer, and the
v2 report deliverable (document, vector PDF, Excel workbook, web reader).
**Deferred:** Phase 4 (live query and filter bar) — the stored-only path stays honest
and is labelled in the UI.
**Pending:** final QA matrix, cross-format golden tests, and live-environment
verification (see `docs/PROGRESS.md`).

---

## 14. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Engine lacks Profit/Customers/etc. | Show only supported metrics; state the limitation in the UI and appendix |
| Requested chart types have no data foundation | Implement the honest set; publish exclusions as a method note; optional extension is a separate decision |
| Live filtering vs "persisted only" | Stored view stays the default; live mode is explicit, badged, uses the same engine, and stores its scope |
| WeasyPrint native libs | Docker apt libs + import self-check + upgraded in-house vector fallback |
| PDF determinism | Explicit `dcterms.created`/`dcterms.modified` from `generated_at`, fixed author/title, pinned fonts; the byte-equality test gates Phase 6 |
| PDF page-break/overflow | `break-inside: avoid`, bounded text, repeated headers, pagination tests + manual spot check |
| Font drift | Bundle OFL fonts in `backend/app/assets/fonts/` |
| Report text sounding AI-generated | Rule-based short templates, evidence-only numbers, banned-phrase tests |
| Slow filtered recompute | Single request, debounce, abort stale, bounded range, timing test |
| 3D hurting performance | Lazy `three`, ≤ 2 contexts, IntersectionObserver pause, DPR cap, disposal, bundle-size check |
| 3D misleading values | No 3D data marks; depth on surfaces only; flat plot plane |
| Different colours looking chaotic | Server-assigned spectrum, tints within a chart, warm hues reserved for semantics, contrast + colour-blind tests |
| Legacy compatibility | Optional fields, version branching, renderer fallback, regression tests |
| Conflicting numbers across formats | Single snapshot + golden cross-format test |

---

## 15. Decisions applied (defaults)

1. **PDF engine** — WeasyPrint + HTML/CSS + inline SVG, legacy fallback retained. ✅
2. **PDF interior** — navy cover/dividers, near-white tinted body page. ✅ (reversible)
3. **Filtering** — live recompute via `POST /dashboards/{id}/query`, stored view default. ✅
4. **Chart scope** — only persisted-data-supported charts; exclusions documented. ✅
5. **PNG** — per-chart SVG→canvas at 2× + print-to-PDF; no new frontend dependency. ✅
6. **Currency** — derived from the persisted currency-token assumption. ✅
7. **3D budget** — 2 WebGL contexts max per dashboard, 1 per report, 4° max chart-card tilt. ✅

Any of these can be flipped before Phase 6 without rework below Phase 5.

---

## 16. Definition of done

```bash
# backend
cd backend && uv run ruff check . && uv run pytest

# frontend
cd frontend && npm run lint && npm run type-check && npm run test && npm run build
```

Plus: the §11.5 acceptance checklist is fully ticked, the three archetype datasets
have been exercised end to end, and `plan.md` / `docs/DASHBOARD_SPEC.md` /
`docs/REPORT_SPEC.md` / `docs/PROGRESS.md` describe the shipped behaviour.
