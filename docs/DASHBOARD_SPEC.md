# Dashboard specification v1

This document is the contract for a saved InsightFlow AI dashboard. The backend
validates every spec against persisted deterministic results before it is stored
or rendered. A dashboard never stores copied metric values.

## Shape

```json
{
  "spec_version": 1,
  "widgets": [
    {
      "id": "revenue-kpi",
      "type": "kpi",
      "title": "Revenue",
      "result_id": "5d0c1f6e-6c25-4a7e-9d0f-27e6f6f2a1b3",
      "metric": "revenue"
    },
    {
      "id": "revenue-trend",
      "type": "line",
      "title": "Revenue over time",
      "result_id": "5d0c1f6e-6c25-4a7e-9d0f-27e6f6f2a1b3",
      "metric": "revenue"
    },
    {
      "id": "revenue-by-category",
      "type": "bar",
      "title": "Revenue by category",
      "result_id": "5d0c1f6e-6c25-4a7e-9d0f-27e6f6f2a1b3",
      "metric": "revenue"
    },
    {
      "id": "category-table",
      "type": "table",
      "title": "Category detail",
      "result_id": "5d0c1f6e-6c25-4a7e-9d0f-27e6f6f2a1b3",
      "metric": "revenue",
      "table_source": "groups"
    }
  ]
}
```

`result_id` refers to a persisted `analysis_results` row with
`result_type = "metrics_query"`. The row must belong to the dashboard's dataset
and to the authenticated owner. One result may back several widgets.

## Bounds

| Field | Rule |
|---|---|
| `spec_version` | Exactly `1` |
| `widgets` | 1 to 12 items |
| `widget.id` | Lowercase letters, digits, `_` or `-`; 1 to 64 characters; unique in the spec |
| `widget.title` | Trimmed; 1 to 120 characters |
| `widget.type` | `kpi`, `line`, `bar` or `table` |
| `widget.metric` | `revenue`, `units_sold`, `order_count` or `average_order_value` |
| `widget.table_source` | Required only for `table`: `metrics`, `groups`, `series` or `comparison` |

Unknown fields are rejected. The stored spec is the normalized form returned by
the backend: trimmed titles, validated IDs and the original widget order.

## Widget rules

| Widget | Required persisted data | Rendered content |
|---|---|---|
| `kpi` | A `metrics` entry for `metric` | One stored value and unit, or the stored unavailable reason |
| `line` | A `series` entry for `metric` | Stored buckets over time; no smoothing or interpolation of missing values |
| `bar` | A `groups` entry for `metric` | Stored group items; the stored `__other__` bucket is shown as returned |
| `table` with `metrics` | A `metrics` entry for `metric` | The persisted metric list, including unavailable reasons |
| `table` with `groups` | A `groups` entry for `metric` | Stored group value and metric value rows |
| `table` with `series` | A `series` entry for `metric` | Stored bucket start, end and value rows |
| `table` with `comparison` | A `comparison` block containing `metric` | Stored period totals and, when present, contribution rows |

A metric that exists but is **unavailable** (for example blocked by mixed
currency or missing mapped fields) is a valid widget. The dashboard must render
the stored `reason_code` and `reason`; it must never substitute zero or invent a
value.

A metric or data block that is **absent** from the persisted payload is a spec
error. The widget is rejected instead of being rendered as empty.

## Validation behavior

1. Parse the spec into the strict v1 schema.
2. Reject duplicate widget IDs.
3. Load every referenced result in one owner-scoped query.
4. Any missing, foreign, non-`metrics_query`, or deleted result returns
   `ANALYSIS_RESULT_NOT_FOUND` (404) and reveals nothing about other users.
5. A result belonging to another dataset returns
   `DASHBOARD_RESULT_DATASET_MISMATCH` (400).
6. A stored payload that cannot be read as a metrics response returns
   `DASHBOARD_RESULT_INVALID` (409).
7. A widget naming a metric or block absent from that payload returns a stable
   `DASHBOARD_*` data error (400) with the affected widget IDs.
8. The response contains the normalized spec and one resolution summary per
   widget: result ID, dataset version, metric version, anchor date, unit,
   availability, stored reason, and which data blocks exist. It does not copy
   the metric value.

Schema-shape failures (unknown field, wrong type, too many widgets, invalid ID)
use the standard `VALIDATION_ERROR` 422 envelope. Semantic failures use the
specific stable codes above.

## Presentation contract

`DashboardDetail.presentation` is an optional, additive payload that the server
derives from the same persisted results as `widgets`. It is present for newly
saved and regenerated dashboards; dashboards stored before it existed omit it,
and the frontend keeps the legacy widget renderer as the fallback.

| Field | Content |
|---|---|
| `presentation_version` | Presentation schema version (`1.0`) |
| `mode` | `stored` (today); `live` is reserved for the deferred query endpoint |
| `generated_at` | Dashboard update timestamp, so create/reload responses match |
| `executive` | Headline, short narrative, highlight chips, scope line |
| `kpis` | Metric label/value, unit, availability, plain-language explanation, period-over-period comparison, direction, accent, provenance |
| `insights` | Up to eight evidence-gated observations ordered by impact; each has headline, evidence, explanation, implication, optional action, severity, accent and `result_ids` |
| `sections` | Ordered conditional groups (`trend`, `category`, `distribution`, `comparative`) containing `ChartSpec` objects |
| `recommendations` | Advisory next steps tied to insights; no financial outcome is promised |
| `quality` | Rows, columns, missing/duplicate counts, anomalies, unavailable KPIs, warnings |
| `method` | Persisted assumptions, method notes, excluded chart types, source `result_ids` |
| `scope` | Dataset versions, metric versions, filters, returns policy, date ranges, currency token |

Contract rules:

- One deterministic snapshot feeds KPIs, insights, charts, quality and method.
  The browser never recomputes a value and never substitutes one for an
  unavailable metric.
- Currency comes from the persisted currency-token assumption. When no token is
  stored, numbers render without a symbol; `$` is never assumed.
- Every chart carries a server-assigned accent from the Deep Current spectrum.
  Warm hues are reserved for emphasis and negative signals. A chart's series use
  tints of its own accent.
- Supported chart types are `line`, `bar`, `donut`, `comparison`, `waterfall`
  and `box`. Scatter, histogram, correlation heatmap, true stacked bar and funnel
  have no persisted data foundation and are listed under "Charts not shown".
- A box plot is emitted only when the dataset profile and its `result_ids` are
  both available; the chart is labelled "full dataset, not filter-scoped".
- The sanity gate rejects duplicate KPIs, non-finite series, negative donut
  values, repeated accents (up to six charts), empty sections and charts without
  a table alternative or source result.
- Depth is decorative: the header emblem and the executive depth field are the
  only WebGL contexts (two per dashboard). All other depth is CSS layered plates.
  Reduced motion and print remove the animation and WebGL field.

Live filtering (`POST /dashboards/{id}/query`) is **not implemented**. Until it
is, the UI shows the stored scope and does not offer filter controls.

## Reload contract

Saving a dashboard stores only the spec. Loading it resolves the same persisted
result payloads server-side. A reloaded dashboard must therefore show values,
units, warnings and unavailable reasons identical to the persisted analytics
output. Recomputation in the browser is forbidden; this is the Phase 6 gate.

The automated gate test
`test_phase6_gate_two_reloads_match_persisted_payload_exactly` covers this
contract. It persists a metrics result containing an available metric, an
unavailable metric with a stored reason, filters, a date range, warnings, and
assumptions; saves KPI, line, bar, and table widgets from it; reloads twice; and
asserts the responses are identical and each widget field equals the stored
`analysis_results.payload_json`. A separate export gate verifies formula-safe
CSV output and signed-URL expiry. Neither test calls the metrics endpoint to
recompute anything.

Rendered chart widgets expose a `Chart view` / `View as table` toggle with
`aria-pressed` state, and the table alternative contains the same persisted
values. Tables use captions and scoped headers. An unavailable widget renders
its stored reason instead of a substitute value.

## Report contract

`GET /api/v1/dashboards/{dashboard_id}/report` returns a document-style report
composed from the dashboard's persisted results and the dataset's latest stored
profile. The response contains:

| Field | Content |
|---|---|
| `report_version` | Report schema version (`1.0`) |
| `report_generated_at` | Server timestamp for the rendered document |
| `project_id`, `dashboard_id`, `dataset_id` | Ownership-scoped identifiers |
| `dashboard_title`, `dataset_name` | Stored dashboard and dataset labels |
| `dataset_versions`, `metric_versions` | Unique stored versions across widgets |
| `kpis` | Persisted KPI widget values, units, availability, and stored reasons |
| `quality_notes` | Stored profile row/column/missing/duplicate counts, anomalies, merged metric warnings, and stored assumptions |
| `findings` | Verified recommendations from the latest succeeded analysis with provenance, or an explicit `unavailable` state |
| `limitations` | Static report limitations |

The endpoint never recomputes a KPI, never substitutes a value for an
unavailable metric, and never generates causal or recommendation text. It only
reuses the recommendation set already validated and persisted by the analysis
run. A missing stored profile sets `quality_notes.status` to `unavailable` with
a safe reason.
Missing or foreign dashboards return `DASHBOARD_NOT_FOUND`; an unreadable stored
spec returns `DASHBOARD_SPEC_INVALID`. Another user learns nothing about the
dashboard or its data.
