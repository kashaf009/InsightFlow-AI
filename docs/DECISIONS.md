# Phase 0 decisions

## Local-first foundation

Phase 0 intentionally runs without Supabase, authentication, storage, or an LLM
provider. The public health endpoint and the frontend foundation are useful in a
fresh checkout without credentials. Supabase and provider settings are documented
as placeholders in the environment examples and will become required when their
phases begin.

## Runtime and package managers

- Python is pinned to 3.12 through `.python-version` and the backend lockfile is
  generated and installed with `uv`.
- Node.js is pinned to 24.15.0 through `.nvmrc`; frontend packages are installed
  with the committed `frontend/package-lock.json`.
- The root `Makefile` is the supported command surface so local checks and CI can
  use the same commands.

## Container shape

The root `Dockerfile` builds and runs the FastAPI service on port 8000. The
Next.js frontend remains a separate local or hosted service. Production
deployment remains an open choice and should normally use separate frontend and
backend services.

## Hosting and chart library

- No hosting provider, domain, region, or paid service has been selected yet.
- Deployment preparation is documented locally only; Phase 0.5 requires an
  explicit provider and credential decision before any remote change.
- Recharts remains the planned chart library from the PRD, but it is not installed
  until the dashboard phase needs it.

## Data retention and deletion

- MVP data is retained until the user deletes the dataset or project; there is no
  automatic age-based deletion job yet.
- Deleting a project cascades its datasets, dataset versions, runs, analysis
  results, dashboards, agent events, cleaning records, and export metadata through
  the database foreign keys. Private storage objects follow the same deletion
  workflow when storage services are connected.
- Export download links are short-lived and use the configured
  `SIGNED_URL_TTL_SECONDS` value, currently 300 seconds in the example settings.
- Deletion from the application is owner-only. Another user's resource is
  returned as not found rather than revealing its existence.
- Supabase's own backups and platform retention are outside the application's
  immediate deletion guarantee and follow the selected Supabase plan.

## Dataset versioning, audit, and rollback

- Raw version 1 is never rewritten. Every applied cleaning writes a new
  `dataset_versions` row, a new private Parquet object, and one
  `cleaning_operations` row per applied transformation.
- The audit trail is read through the existing schema: the source version comes
  from the cleaning run's `dataset_version_id`, the result version points at that
  run through `cleaning_run_id`, and the approval flag and preview ID come from
  the run's stored plan. No extra audit table or migration was added in Phase 4.4.
- Audit rows are ordered by application sequence. Because the database clock can
  tie rows written in one transaction, the apply worker staggers each operation
  timestamp by one microsecond in plan order so readback stays deterministic.
- There is no destructive rollback. Versions are immutable snapshots: a
  "restore" is a new cleaning apply from the chosen version, producing a new
  version whose `parent_version_id` points at the restored one. A preview can
  target any owned historical version through `source_version_id`, so the raw
  version stays available for a fresh branch.
- `parent_version_id` uses `ON DELETE SET NULL`; deleting version metadata can
  never break a surviving child reference, and retention/deletion cascades remain
  the Phase 9 workflow.

## Validation and cleaning evidence

- Cleaning previews return at most five before/after samples per operation. The
  sample carries the source row number when a value changed, `null` for
  column-level renames, and JSON-safe `before`/`after` values. The bound keeps the
  preview payload predictable without exposing whole rows.
- Dataset validation is a read-only endpoint over persisted facts: the confirmed
  mapping, the latest immutable Parquet schema, and the stored row count. It runs
  five ordered deterministic checks and reports `ready` or `action_required`.
  There is no percentage score, no repair action inside validation, and no check
  that depends on mutable browser state.
- Validation reads the Parquet schema directly through the cleaned-storage
  adapter. An unreadable artifact fails the readiness check instead of raising, so
  the owner sees an actionable state rather than a stack trace.


# Phase 5 decisions

## Analytics scope and inputs

- Phase 5 is backend and documentation only. KPI cards, charts and dashboard
  rendering belong to Phase 6.
- Metrics read the latest immutable dataset version, falling back to raw version 1
  when no cleaned version exists. An explicit `version_id` overrides the default.
  The response always states the version, kind, row count and anchor date used.
- Duplicate rows are preserved in analytics. De-duplication is a cleaning operation
  with its own approval and audit trail; analytics never removes rows silently.
- The canonical confirmed mapping is the only source of field meaning. A missing
  mapped field makes the dependent metric unavailable instead of guessing.

## Returns, negatives and cancellation

- The default returns policy is `net`: negative revenue and negative quantity rows
  are included, and their counts are reported as warnings and recorded in
  assumptions. Callers may request `exclude`, which removes those rows from every
  metric in the query and reports the excluded count.
- Cancelled orders cannot be detected in v1 because there is no status field in the
  canonical mapping. The service does not infer cancellation from zero or negative
  values; the limitation is stated in result assumptions whenever order count is
  used.

## Currency

- Mixed currency blocks revenue and average order value only, with reason code
  `MIXED_CURRENCY`; units sold and order count still return. The whole request is
  not rejected, so a dashboard can show partial results and an actionable warning.
- Currency symbols are reported as written and never mapped to a country. There is
  no conversion in the MVP.

## Periods, contribution and bounds

- Relative ranges anchor to the dataset maximum valid date, which is returned as
  `anchor_date`. `offset` shifts a window back so "previous six months" is
  expressible without client-side date math.
- A dataset with no parseable date still supports full-range metrics: every row is
  included and `anchor_date`, `date_range.start` and `date_range.end` are `null`.
  Relative ranges and time series require dates and fail with `INVALID_PERIODS`.
  Rows with empty or unparseable dates are excluded from date-bounded metrics and
  reported through dataset-level `MISSING_DATE_VALUES` /
  `UNPARSEABLE_DATE_VALUES` warnings.
- Comparison periods must be explicit and non-overlapping unless overlap is
  allowed. Overlap is rejected rather than reinterpreted.
- Contribution percentages are suppressed when the total delta is at or below
  `max(0.01, 1% of the period A total)`. New and vanished groups are always listed
  explicitly and keep a contribution value while the total delta is usable.
- Requests are bounded: at most 4 metrics, 5 filters, 20 filter values each, 20
  returned groups plus an `other` bucket, and 500 time-series buckets. Larger
  requests fail with a stable error rather than returning unbounded payloads.

## Persistence

- Every successful metrics query writes one succeeded `analysis` run and one
  `analysis_results` row with `result_type = "metrics_query"`. Phase 6 dashboards
  reference these result IDs instead of recomputing values in the browser.
- No migration was needed; the existing `runs` and `analysis_results` schema
  supports the relationship.

# Phase 6 decisions

## Dashboard persistence and reload determinism

- A saved dashboard stores only the versioned spec. Every widget references an
  owner-scoped `analysis_results` row with `result_type = "metrics_query"`; the
  spec never copies metric values, warnings, filters, or date ranges.
- Reloading a dashboard revalidates each stored result server-side and copies
  `date_range`, `filters`, `warnings`, `assumptions`, `returns_policy`,
  `version_kind`, `row_count`, dataset/metric versions, and the selected metric
  block from that payload. The browser never recomputes a metric.
- The Phase 6 gate test saves a dashboard, reloads it twice, and asserts the full
  response is identical while every widget field equals the stored payload. An
  unavailable metric keeps its stored `reason_code` and `reason`; it is never
  replaced with zero or a fabricated value.
- Deleted result rows keep the saved layout readable with
  `ANALYSIS_RESULT_NOT_FOUND`; malformed stored payloads fail with
  `DASHBOARD_RESULT_INVALID` instead of leaking a stack trace.

## Reports and exports

- Reports are composed from persisted widgets plus the latest stored profile.
  `findings` carries the verified recommendation set from the latest succeeded
  analysis for the dataset, with provenance, or an explicit `unavailable` state
  when none exists. Reports never generate or recompute recommendations.
- Exports are limited to CSV and standalone HTML. CSV is serialized from one
  immutable Parquet version with stable column order, RFC 4180 quoting, and
  apostrophe-prefixing for headers and cells beginning with `=`, `+`, `-`, or `@`.
  HTML is escaped, inline-only, and contains no scripts or external assets.
- Export objects stay in the private `exports` bucket. Creation and read routes
  require a JWT and ownership; the local download route is signature- and
  expiry-gated. Supabase mode uses a real Storage signed URL.
- The default signed-URL TTL is 300 seconds, the row cap is 200,000, and the size
  cap is 25 MB. Failed writes or metadata persistence leave no row or object.

## Accessibility and security gate

- Every protected dashboard, report, and export route requires a valid Supabase
  JWT; foreign resources return 404. Automated two-user tests cover dashboard
  CRUD, report read, export create/read, and local capability downloads.
- Frontend surfaces use explicit labels, `aria-invalid`/`aria-describedby` error
  links, `aria-pressed` chart toggles with same-value tables, captioned tables,
  focus trapping and focus restoration in the export dialog, wrapping titles, and
  reduced-motion handling. Decorative icons are `aria-hidden`; icon-only controls
  have accessible names.
- No migration was added or applied in Phase 6.7. `scripts/check_migration.py`
  remains the static check, and `make test` runs it with the full suite.
- An authenticated-browser screenshot comparison and a live Supabase signed-URL
  check cannot be claimed in this environment; they remain explicit evidence
  gaps rather than passes.

# Phase 7 decisions

## Agent tools and orchestration

- The agent may call only ten registered tools. `apply_cleaning` is not one of
  them; applying a preview stays a user-approved action on the existing cleaning
  endpoint. Dashboard-spec tools return drafts or validation summaries and never
  persist a dashboard.
- Tool arguments and results use strict `extra="forbid"` models. A result carries
  a payload only when its status is `ok`, so a failed tool cannot leak a partial
  number. Metric results must carry a persisted `result_id` that appears in the
  result's `result_ids`.
- Analysis runs reuse the existing `runs` table with `run_type = "analysis"` and
  the existing `agent_events` table; `analysis_id` is the run ID. No migration is
  needed.
- The LLM provider sits behind one adapter that speaks OpenAI-compatible chat
  completions. Provider profiles cover Groq, Euri, and a local Ollama server
  (`http://localhost:11434/v1` by default, model from `OLLAMA_MODEL`, no key in
  local mode). The provider, base URL, model, and key are server-side settings;
  keys live only in untracked `.env` files.
- Tests run offline against mocked/recorded responses. A live provider check is
  an on-demand manual step, not part of `make test`.

## Analysis API, context and events

- The base prompt context carries only the dataset schema and persisted profile
  aggregates. Raw rows are never in the base context; a tool that needs samples
  (`preview_cleaning`) returns bounded, capped values inside its own result.
  Dataset text is delimited as data and never treated as instructions.
- The three analysis routes are `POST
  /api/v1/datasets/{dataset_id}/analyses`, `GET /api/v1/analyses/{analysis_id}`,
  and `POST /api/v1/analyses/{analysis_id}/dashboard`. Each requires a Supabase
  JWT and project ownership; another user's analysis returns 404.
- Analysis runs reuse `runs` with `run_type = "analysis"` (`analysis_id` is the
  run ID) and `agent_events`; no Phase 7 migration was added. The plan is stored
  in `runs.plan_json`, a payload-free answer envelope in `runs.summary_json`, and
  each step, tool call, and retry in `agent_events`. Events are sanitized before
  persistence to drop paths, tokens, secrets, raw rows, and empty nested objects.
- `needs_input` is a terminal run status (`running → needs_input`) with no
  `error_code`. It carries one clarifying question and missing-data notes, and
  the workspace shows no numbers in that state.
- Analysis responses expose only tool name, status, summary, cited `result_id`s,
  and `error_code`. Tool payloads and raw rows are never returned. Dashboard
  handoff accepts only widget `result_id`s produced by that analysis, and an
  analysis that is not finished fails with `409 AGENT_ANALYSIS_NOT_READY`.
- The workspace is built from the matching `UI/` reference and covers the
  composer, run progress, tool-step list, grounded answer with evidence, the
  `needs_input` clarification state, a safe failure state, and the third-party
  LLM notice.

## Recommendations

- Recommendations are persisted on the analysis run in `runs.summary_json` and
  surfaced in the analysis workspace. Dashboard reports include the latest
  verified recommendation set for the dataset from a succeeded analysis run.
  This adds no migration and builds no new recommendation table.
- The contract in `backend/app/schemas/recommendations.py` separates a measured
  `finding`, an `interpretation` that is explicitly a hypothesis, and an
  `action`. A finding requires at least one persisted `result_id`; every
  recommendation requires at least one limitation. The schema cannot represent
  an executable action or an impact estimate.
- Every action is `advisory_only` and carries `requires_human_approval: true`.
  No Phase 8 path executes an external action; any future execution path must
  add an explicit human-approval boundary before it can run.
- Enforcement is per recommendation. An item with an unknown result ID, an
  ungrounded number, causal language, or an unsupported impact claim is dropped,
  valid siblings are kept, and a visible limitation records the withholding.
  Nothing unsupported is persisted or displayed.
- Recommendations are a separate bounded LLM call after a succeeded answer.
  Failure of that call leaves the grounded answer `succeeded` and returns an
  `unavailable` set. Findings and interpretations may only contain numbers taken
  from the cited payload; titles and actions may not introduce numbers.
- Dashboard reports show the latest succeeded analysis's verified set with its
  analysis ID, request, and finish time, or an explicit `unavailable` state when
  no succeeded analysis exists. HTML exports render the same verified set or the
  unavailable reason and never render an execution control.
- The workspace and report use the same presentation boundary: every displayed
  item labels its measured fact, hypothesis, suggested next step, confidence,
  evidence result IDs, and limitations. Both surfaces show the advisory-only /
  human-approval badge, and neither surface renders an execute or approve control.
- Manual review refined the wording from generic “findings” to “findings and
  recommendations,” changed the former Phase 8 placeholder to verified or
  unavailable state copy, and made provenance visible as analysis ID, request,
  and completion time. These changes preserve the backend contract rather than
  adding client-side inference.
- Impact estimates are out of scope until an explicit model and assumptions
  exist, as required by FR-064.

## Evaluation gate

- The Phase 7.5 evaluation set is fixed in
  `backend/tests/fixtures/agent/evaluation_cases.json`. It covers a supported
  KPI question, a period comparison, a grouping question, a missing column, an
  ambiguous metric definition, a flat dataset, a tool failure, and
  prompt-injection text inside a cell.
- Every case runs offline against a scripted LLM. The gate asserts the selected
  tools, numeric agreement with the persisted deterministic result,
  `needs_input` correctness, safe tool failure, and the absence of unsupported
  causal language in the fixed answers. It never calls a live provider or the
  network.
- The injection case keeps cell text out of the plan prompt, proves the same
  tool is selected, and then rejects a malicious answer that reports an
  unpersisted `999999.00`. This is the fabricated-value check: the grounding
  guard, not the model, decides whether a number may appear.
- Causal-language checking is an evaluation assertion and, from 8.2, a runtime
  guard on recommendation title, finding, interpretation, and action text.
  Limitations are exempt so they can disclose that cause is not established.
  The flat-dataset case must answer "unchanged" rather than invent a cause.
- Mocked responses can drift from real provider behaviour. A live provider check
  remains an on-demand manual step; the offline gate is reported as offline-only
  and is not a substitute for that check.
- The UI outcome tests cover the answer, `needs_input`, and failure states and
  confirm the persisted-result evidence links and the third-party-LLM notice.
