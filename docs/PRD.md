# Product Requirements Document (PRD)
## AI Business Intelligence Agent

- **Version:** 1.1
- **Status:** specification (supersedes 1.0)
- **Audience:** Solo developer / small engineering team
- **Target level:** Intermediate
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS
- **Backend:** FastAPI + Python 3.12
- **Database, auth, storage:** Supabase (Postgres, Supabase Auth, private Storage)
- **Analytics:** Pandas / NumPy (DuckDB as a later upgrade path)
- **Charts:** Recharts (Plotly later if needed)
- **AI orchestration:** langchain and langgraph


### Changes from 1.0
- Auth is required (P0); FastAPI verifies the Supabase JWT.
- Access model fixed: all data access goes through FastAPI; RLS enabled deny-by-default as defense in depth.
- Added column-mapping step, KPI rules, relative-date anchor, contribution formula, single-table assumption.
- Unified `runs` table; added `dataset_versions`; two-step cleaning API; export creation endpoint.
- Added context policy for LLM data, upload and export hardening, agent budgets, success metrics, decisions log, glossary.
- Aligned delivery to the 10-phase plan in `PHASES.md`.

---

## 1. Product overview

Build an agentic Business Intelligence (BI) web application that turns raw business data into clean, analyzed, visualized, and actionable information.

A user can upload a CSV/Excel file, inspect data-quality issues, map columns to business meanings, apply auditable cleaning rules, ask business questions, generate dashboards, and receive recommendations tied to calculated evidence.

### Core workflow

`Upload → Profile → Map columns → Clean → Validate → Analyze → Visualize → Recommend → Export`

Deterministic Python/SQL analytics perform all calculations. The LLM plans and coordinates work, explains results, and selects approved tools. It must not invent KPI values or execute arbitrary code.

## 2. Problem statement

Business data commonly contains missing values, duplicate rows, inconsistent types, and unclear definitions. Analysts must clean it, write queries, calculate KPIs, build charts, and summarize findings manually.

This product reduces repetitive analysis work while preserving data quality, traceability, security, and human oversight.

## 3. Goals

1. Import CSV and Excel files.
2. Profile data quality and schema.
3. Map columns to a canonical sales schema with user confirmation.
4. Apply explicit, reproducible cleaning operations with audit logs.
5. Calculate a consistent initial set of business KPIs with documented formulas.
6. Answer supported natural-language questions using validated analytical tools.
7. Generate dashboards from validated JSON specifications.
8. Produce evidence-based findings and recommendations.
9. Store project metadata, run history, and dashboard definitions in Supabase Postgres.
10. Provide downloadable cleaned data and reports.
11. Make errors, assumptions, and limitations visible.

## 4. Non-goals for the MVP

- Autonomous changes to external business systems.
- Unrestricted natural-language-to-SQL or arbitrary code execution.
- Guaranteed causal explanations from observational data.
- Real-time streaming data.
- Enterprise data warehouse integrations.
- Joins, multi-file or multi-table analysis (one dataset is one table).
- Multi-currency conversion.
- Advanced forecasting and optimization as launch blockers.
- Supporting every database, file format, and SaaS API.

## 5. Users and primary journey

### Target users
- Small-business owners and operators.
- Business and data analysts.
- Sales and operations managers.
- Startup founders.

### Main user journey
1. User signs in and creates a project.
2. User uploads a CSV/Excel file.
3. App shows schema, statistics, and quality warnings.
4. User confirms the column mapping (date, revenue, quantity, order ID, category, etc.).
5. User reviews suggested cleaning actions and approves ambiguous or high-impact changes.
6. Backend creates a cleaned dataset version and a transformation log.
7. User requests analysis in natural language.
8. Agent selects approved tools and returns structured results.
9. App displays KPI cards, charts, tables, and evidence-based insights.
10. User saves or exports the report and cleaned dataset.

### Example request
"Analyze sales for the last six months, identify which categories contributed most to the revenue change, create a dashboard, and recommend three actions."

If the data lacks a date, revenue, or category field needed for this request, the application explains what is missing and does not invent an answer.

### Relative dates
Relative ranges ("last six months", "this quarter") anchor to the dataset's maximum valid date, not the current date. The anchor date is always displayed with results.

## 6. MVP scope

### Included
- Supabase Auth sign-in; project-level ownership.
- Next.js web app (TypeScript) and FastAPI REST backend.
- Supabase Postgres for metadata and run history; private Supabase Storage for files.
- CSV and Excel upload with hardening.
- Dataset profiling and column mapping.
- Preview-then-apply cleaning with logs and dataset versions.
- Validation before analysis.
- Sales KPI library, descriptive and diagnostic analysis.
- One LLM orchestrator with registered tools.
- Dashboards from validated JSON specs (KPI cards, line charts, bar charts, tables).
- Findings and recommendations with evidence and limitations.
- Run history and exports.
- Automated unit, integration, and agent-evaluation tests.

### Later releases
- PostgreSQL data-source connector for customer databases.
- REST API connectors.
- Background task queue and resumable workflows.
- Scheduled refreshes and alerts.
- More analytical domains and KPI packs.
- Anomaly detection, forecasting, and what-if analysis.
- Team workspaces and role-based permissions.
- Joins and multi-table datasets.

## 7. Functional requirements

Priority: **P0** = required for MVP; **P1** = next stage; **P2** = later.

### 7.1 Authentication and projects
- **FR-001 (P0):** Users sign in with Supabase Auth; unauthenticated requests are rejected.
- **FR-002 (P0):** FastAPI verifies the Supabase JWT (signature, expiry, audience) on every protected route.
- **FR-003 (P0):** Users can create, list, view, and delete their own projects.
- **FR-004 (P0):** Users cannot access another user's projects, datasets, runs, dashboards, or files.

### 7.2 Data ingestion
- **FR-005 (P0):** Users can upload CSV files.
- **FR-006 (P0):** Users can upload Excel files (.xlsx) and select a worksheet.
- **FR-007 (P0):** The app validates extension, MIME type and file signature, size, row count, encoding, delimiter, and parseability; filenames are sanitized.
- **FR-008 (P0):** Excel hardening: reject macro-enabled files (.xlsm), cap uncompressed size (zip-bomb protection), read cell values not formulas.
- **FR-009 (P0):** The original upload is stored privately and never modified; cleaned output is stored separately.
- **FR-010 (P0):** The app records source filename, upload timestamp, row count, column count, and schema.
- **FR-011 (P1):** Users can configure a read-only PostgreSQL source.
- **FR-012 (P1):** Users can connect approved REST API sources with pagination and timeout handling.

### 7.3 Profiling and quality
- **FR-013 (P0):** Report column names, inferred types, and dimensions.
- **FR-014 (P0):** Report missing-value counts and percentages per column.
- **FR-015 (P0):** Detect exact duplicate rows.
- **FR-016 (P0):** Calculate descriptive statistics for numeric and categorical fields.
- **FR-017 (P0):** Flag date/type conversion failures and suspicious values.
- **FR-018 (P0):** Distinguish detected anomalies from confirmed errors.
- **FR-019 (P1):** Detect candidate keys and configurable uniqueness constraints.

### 7.4 Column mapping
- **FR-020 (P0):** The app auto-suggests mappings from columns to canonical fields (date, revenue/total, quantity, unit price, order ID, product, category, region) using aliases.
- **FR-021 (P0):** The user confirms or edits the mapping; it is saved with the dataset.
- **FR-022 (P0):** Analyses that need an unmapped field return a clear "missing field" result.

### 7.5 Cleaning and validation
- **FR-023 (P0):** Cleaning runs through deterministic, tested Python functions.
- **FR-024 (P0):** Cleaning is two steps: preview (no changes saved), then apply with explicit approvals.
- **FR-025 (P0):** Raw data remains unchanged; each applied cleaning creates a new dataset version with a parent reference.
- **FR-026 (P0):** Each operation records type, parameters, timestamp, affected rows/cells, and approver.
- **FR-027 (P0):** Unsafe or unparseable records are flagged or quarantined.
- **FR-028 (P0):** Validation runs before dependent analysis.
- **FR-029 (P0):** High-impact cleaning requires user approval. High-impact means: any row deletion, or more than 5% of rows or cells affected by one operation.
- **FR-030 (P0):** Statistical outliers are never removed automatically; key columns are never filled without a rule or approval.
- **FR-031 (P1):** Users can save reusable quality rules per project.

### 7.6 Analytics
- **FR-032 (P0):** KPI formulas are documented, versioned, and tested (see section 11.1).
- **FR-033 (P0):** Initial KPIs: revenue, units sold, order count, average order value, when required fields exist.
- **FR-034 (P0):** Period comparisons use explicit, valid date windows.
- **FR-035 (P0):** Group results by available dimensions (category, product, region).
- **FR-036 (P0):** Contribution analysis per section 11.2.
- **FR-037 (P0):** Analytics returns typed JSON including date range, units, filters, assumptions, missing fields, and limitations; results are persisted.
- **FR-038 (P0):** A non-LLM endpoint runs metric queries directly, so dashboards work without the agent.
- **FR-039 (P1):** Configurable anomaly detection.
- **FR-040 (P2):** Forecasting and optimization after baseline analytics are reliable.

### 7.7 Agent orchestration
- **FR-041 (P0):** Convert a user request into a structured task plan.
- **FR-042 (P0):** Call only registered tools with validated input schemas and enforced project authorization.
- **FR-043 (P0):** The agent may preview cleaning but can never approve or apply it; applying requires user-approved rules.
- **FR-044 (P0):** Track each run's status, steps, outputs, and errors, keyed by request ID.
- **FR-045 (P0):** Enforce budgets (section 11.4).
- **FR-046 (P0):** Bounded retries for transient, idempotent operations only.
- **FR-047 (P0):** Never fabricate metrics when a tool fails or data is insufficient.
- **FR-048 (P0):** Ask for clarification (status `needs_input`) when a required field or definition is ambiguous.
- **FR-049 (P0):** Follow the LLM context policy (section 13).
- **FR-050 (P1):** Checkpoints and safe resume.

### 7.8 Dashboards
- **FR-051 (P0):** Create dashboards from a validated JSON specification.
- **FR-052 (P0):** Support KPI cards, line charts, bar charts, and tables.
- **FR-053 (P0):** Validate fields, metrics, aggregation, chart type, and filters against persisted results before rendering.
- **FR-054 (P0):** Displayed values come from backend results, never LLM estimates.
- **FR-055 (P0):** Display date range, anchor date, units, and active filters.
- **FR-056 (P0):** Each chart has an accessible data-table alternative.
- **FR-057 (P0):** Save and reload dashboard configurations.
- **FR-058 (P1):** Interactive filters and drill-down.

### 7.9 Findings and recommendations
- **FR-059 (P0):** Every key finding links to result identifiers.
- **FR-060 (P0):** Separate measured facts, hypotheses, and suggested actions.
- **FR-061 (P0):** State material uncertainty and data limitations.
- **FR-062 (P0):** Do not claim causation from correlation or descriptive comparisons.
- **FR-063 (P0):** Recommendations are practical and aligned with the user's objective.
- **FR-064 (P1):** Estimate impact only when an explicit model and assumptions support it.

The analysis workspace and report satisfy this boundary with evidence-linked
recommendation cards that label fact, hypothesis, suggested next step, confidence,
limitations, and advisory-only human approval. Withheld or unavailable states are
shown explicitly, and the frontend exposes no action execution or approval control.

### 7.10 Reports, exports, history
- **FR-065 (P0):** Save run status, timestamps, dataset version, and output references.
- **FR-066 (P0):** Generate reports with KPIs, findings, quality notes, and recommendations.
- **FR-067 (P0):** Export cleaned data (CSV) and a report; exports are created via an explicit endpoint and downloaded through short-lived signed URLs.
- **FR-068 (P0):** Exported CSV/Excel cells beginning with `=`, `+`, `-`, or `@` are escaped to prevent formula injection.
- **FR-069 (P0):** Users can delete a dataset or project; deletion removes associated files, versions, and exports.
- **FR-070 (P1):** Browse analysis history by project and dataset.

## 8. Architecture

### Frontend: Next.js
- App Router, TypeScript, React, Tailwind CSS, Recharts.
- TypeScript API types generated from FastAPI's OpenAPI schema (for example `openapi-typescript`).
- Supabase client for sign-in and session handling only.

Responsibilities: project and dataset screens, upload flow, data preview and quality report, column mapping, cleaning review/approval, analysis workspace, dashboard and report views, run history, settings.

The frontend must not contain service-role keys, database passwords, or LLM provider keys.

### Backend: FastAPI
- Python 3.12, FastAPI, Pydantic, Pandas, NumPy.
- SQLAlchemy or psycopg 3 using the Supabase connection pooler.
- LLM provider SDK with tool calling; simple orchestrator first.
- pytest.

Responsibilities: JWT verification and ownership checks, file validation and processing, profiling, mapping, cleaning, validation, KPI calculation, agent orchestration with schema-validated output, dashboard-spec validation, persistence, audit logs, exports.

### Access model (decision)
All data access goes through FastAPI, which uses a server-side credential. Because that credential bypasses RLS, FastAPI is the enforcement point. RLS is enabled on every table with no browser policies (deny by default) as defense in depth. Any later direct browser access requires explicit, reviewed policies.

### Data storage
- Postgres: metadata, runs, results, dashboards, logs.
- Private Storage buckets: raw uploads, cleaned datasets, exports. Do not store raw files as table blobs.
- Cleaned data stored as Parquet to preserve types and load quickly; the raw file is kept untouched.

### Long-running work
MVP uses FastAPI background tasks plus a polling status endpoint on `runs`. Limitation: in-flight work is lost on process restart, so stale `running` runs are marked `interrupted` on startup. A real task queue is a later release.

### High-level flow

```text
Browser
  │
  ▼
Next.js + TypeScript  (Supabase Auth session)
  │  HTTPS, Bearer JWT
  ▼
FastAPI  (verifies JWT, checks ownership)
  ├── Ingestion / validation
  ├── Profiling / mapping / cleaning
  ├── Analytics tools (Pandas)
  ├── Agent orchestrator (LLM tool calling)
  ├── Dashboard-spec validator
  └── Report / export service
       │
       ├── Supabase Postgres: metadata, runs, results
       ├── Supabase Storage: private files
       └── LLM provider: planning and narrative only
```

## 9. API outline

Prefix all endpoints with `/api/v1`. All endpoints except health require authentication.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Health/readiness (public) |
| POST | `/projects` | Create a project |
| GET | `/projects` | List own projects |
| GET | `/projects/{project_id}` | Project details |
| DELETE | `/projects/{project_id}` | Delete project and its data |
| POST | `/projects/{project_id}/datasets/upload` | Upload CSV/Excel |
| GET | `/datasets/{dataset_id}` | Dataset metadata and versions |
| DELETE | `/datasets/{dataset_id}` | Delete dataset and files |
| GET | `/datasets/{dataset_id}/profile` | Quality profile |
| GET | `/datasets/{dataset_id}/preview` | Paginated row preview |
| PUT | `/datasets/{dataset_id}/column-mapping` | Save confirmed mapping |
| POST | `/datasets/{dataset_id}/cleaning-previews` | Create a cleaning preview |
| POST | `/cleaning-previews/{preview_id}/apply` | Apply with user approvals; creates a new version |
| POST | `/datasets/{dataset_id}/metrics/query` | Deterministic metric query (no LLM) |
| POST | `/datasets/{dataset_id}/analyses` | Start a natural-language analysis |
| GET | `/runs/{run_id}` | Status of any run (profiling, cleaning, analysis) |
| GET | `/analyses/{analysis_id}` | Structured analysis results |
| POST | `/analyses/{analysis_id}/dashboard` | Generate/save dashboard spec |
| GET | `/projects/{project_id}/dashboards` | List dashboards |
| GET | `/dashboards/{dashboard_id}` | Load a dashboard |
| DELETE | `/dashboards/{dashboard_id}` | Delete a dashboard |
| GET | `/projects/{project_id}/history` | List runs |
| POST | `/projects/{project_id}/exports` | Create an export |
| GET | `/exports/{export_id}` | Get a signed download URL |

### Error envelope

```json
{
  "error": {
    "code": "MISSING_REQUIRED_FIELD",
    "message": "The dataset has no column mapped to revenue.",
    "next_step": "Map a revenue (or quantity and price) column, then retry.",
    "request_id": "req_01H..."
  }
}
```

Codes are stable; messages are user-readable; stack traces and secrets are never returned. Long tasks return a run ID immediately and are polled via `/runs/{run_id}`. Use pagination on list endpoints.

## 10. Data model

Postgres stores metadata and references; files live in private storage. Use UUID primary keys, foreign keys with deliberate delete behavior, timestamps, indexes, and versioned migrations. The full SQL is in `SETUP_ENV_AND_DATABASE.md` (migration `0001_initial_schema.sql`).

- **users:** Supabase Auth identities (`auth.users`); no auth secrets duplicated.
- **projects:** `id`, `owner_id`, `name`, `created_at`.
- **datasets:** `id`, `project_id`, `name`, `source_filename`, `original_storage_path`, `row_count`, `column_count`, `schema_json`, `column_mapping`, `created_at`.
- **dataset_versions:** `id`, `dataset_id`, `version`, `kind` (raw/cleaned), `storage_path`, `parent_version_id`, `cleaning_run_id`, `row_count`, `created_at`. Every analysis references a version.
- **runs:** `id`, `project_id`, `dataset_id`, `dataset_version_id`, `run_type` (profiling/cleaning/analysis), `status` (queued, running, needs_input, succeeded, failed, interrupted), `request_text`, `plan_json`, `summary_json`, `error_code`, `started_at`, `finished_at`, `created_at`.
- **cleaning_operations:** `id`, `run_id`, `operation_type`, `parameters_json`, `affected_rows`, `affected_cells`, `approved_by`, `created_at`.
- **analysis_results:** `id`, `run_id`, `dataset_id`, `result_type`, `payload_json`, `created_at`.
- **dashboards:** `id`, `project_id`, `dataset_id`, `title`, `spec_json`, `created_at`, `updated_at`.
- **agent_events:** `id`, `run_id`, `request_id`, `step_name`, `status`, `event_json`, `created_at`.
- **exports:** `id`, `project_id`, `run_id`, `storage_path`, `expires_at`, `created_at`.

The `data_sources` table is deferred to the release that adds external connectors. When added, it stores a `config_reference` pointing to server-side secrets, never the secrets themselves.

## 11. Agent and analytics design

Guiding principle: the LLM coordinates; deterministic tools do the data work.

### 11.1 KPI definitions (v1)

| KPI | Formula | Required mapped fields |
|---|---|---|
| Revenue | Sum of the total/revenue column; if absent, sum of quantity x unit price | revenue, or quantity and price |
| Units sold | Sum of quantity | quantity |
| Order count | Count of distinct order ID | order ID |
| Average order value | Revenue / distinct order count (undefined if zero orders) | revenue (or quantity and price), order ID |

Rules:
- Returns, refunds, negative quantities, and cancelled orders: the default is to flag them and exclude none silently. The user chooses to include them (net) or exclude them, and the choice is recorded in the result's assumptions.
- One currency per dataset in the MVP. Mixed currency symbols or codes produce a warning and block revenue totals until resolved.
- Each KPI definition carries a version number stored with every result.

### 11.2 Period comparison and contribution
- Percent change = (period B - period A) / period A. If period A is zero, percent change is reported as undefined, not infinity.
- Contribution of a group = group delta / total delta. When the total delta is zero or near zero, contribution percentages are suppressed and absolute deltas shown.
- New groups (zero in period A) and vanished groups (zero in period B) are listed explicitly rather than hidden.
- Periods must be explicit, non-overlapping unless stated, and based on valid parsed dates.

### 11.3 Registered tools
- `get_schema(dataset_id)`
- `profile_dataset(dataset_id)`
- `validate_dataset(dataset_id)`
- `preview_cleaning(dataset_id, rules)` (preview only)
- `calculate_kpi(dataset_id, metric, filters, date_range)`
- `compare_periods(dataset_id, metric, period_a, period_b, dimensions)`
- `group_metric(dataset_id, metric, dimension, filters)`
- `create_dashboard_spec(analysis_result_ids, layout_preferences)`
- `validate_dashboard_spec(spec)`
- `generate_report(analysis_result_ids, dashboard_id)`

`apply_cleaning` is not agent-callable; it runs only through the user-approved apply endpoint. Tools validate all inputs and enforce project authorization. No arbitrary Python. If SQL generation is added later: read-only credentials, allow-listed tables, query validation, statement timeouts, row limits.

### 11.4 Agent budgets (starting values, tunable)
- Maximum 8 tool calls per run.
- 60-second wall-clock timeout per run.
- Maximum output tokens per LLM call and a per-run token cap.
- Dataset size cap from upload limits; tools return capped samples, never full datasets, to the model.

### 11.5 Example structured recommendation

```json
{
  "title": "Investigate declining revenue in category A",
  "finding": "Revenue decreased 12% between the selected periods.",
  "evidence": [
    {
      "result_id": "res_123",
      "metric": "revenue",
      "period_a": 125000,
      "period_b": 110000,
      "change_percent": -12
    }
  ],
  "interpretation": "The decrease is concentrated in category A.",
  "recommended_action": "Review availability, pricing, and campaign changes for category A.",
  "confidence": "medium",
  "limitations": ["The data does not establish the cause of the decline."]
}
```

Values are illustrative only.

## 12. Dashboard and UX requirements

Core screens:
1. **Sign-in and projects:** list, create, delete, recent activity.
2. **Project overview:** datasets, recent runs, saved dashboards.
3. **Upload:** file picker, validation, progress, error handling.
4. **Data profile:** schema, missingness, duplicates, statistics, warnings, row preview.
5. **Column mapping:** suggested mapping, edit, confirm.
6. **Cleaning review:** proposed rules, before/after previews, approval controls, version history.
7. **Analysis workspace:** natural-language prompt, run progress, results and evidence, clarification prompts.
8. **Dashboard:** KPI cards, charts with data-table alternatives, tables, date-range and anchor context.
9. **Report:** findings, recommendations, caveats, export.
10. **Settings:** account, data-handling notice, model configuration where supported.

UX principles:
- Make long-running work status visible.
- Provide understandable errors with recovery steps.
- Never hide cleaning changes.
- Show data freshness, analysis date range, and anchor date.
- Make evidence inspectable from every recommendation.
- Provide loading, empty, partial-success, and failure states.
- Core workflows are keyboard-usable and controls are labeled.

## 13. Security and privacy

- Keep all secrets server-side; never ship service-role keys to the browser.
- Verify the Supabase JWT (signature, expiry, audience) and enforce project ownership on every protected endpoint.
- RLS enabled on all tables, deny by default.
- Least-privilege database roles; read-only roles for any external source databases.
- Private storage buckets and short-lived signed URLs.
- Upload hardening per FR-007 and FR-008, including filename sanitization and size/row caps.
- Escape formula-leading cells on CSV/Excel export (FR-068).
- Treat uploaded data, column names, cell values, and user prompts as untrusted input. Do not execute LLM-generated code or arbitrary SQL.
- **LLM context policy:** send the model only schema, aggregates, tool results, and small capped samples, never full raw rows. Text from the dataset is passed as data, clearly delimited, and never treated as instructions. Show users a notice that selected data is sent to a third-party LLM provider.
- Limit file size, rows, processing time, and LLM/tool iterations.
- Avoid logging raw sensitive records or credentials; use structured logs with request IDs.
- Record approvals and consequential transformations in audit logs.
- Require explicit approval before any future external action with business impact.
- Retention: raw files, cleaned versions, exports, and logs are deleted when the user deletes the dataset or project; export links expire. Specific retention periods are decided in Phase 1 and recorded in the decisions log.

## 14. Error handling

The system handles:
- Invalid, unsupported, oversized, or malicious files.
- Empty datasets and malformed rows.
- Ambiguous date/number formats.
- Missing or unmapped fields needed for requested metrics.
- Cleaning rules that would remove too much data.
- Database, storage, and network failures.
- Process restarts during runs (`interrupted` status).
- LLM timeouts, rate limits, and invalid structured output.
- Dashboard specs referencing nonexistent fields.
- Export failures and expired download links.

Each error has a stable code, a user-readable explanation, a safe next step, and a request ID. Stack traces, credentials, and internal secrets are never exposed.

## 15. Non-functional requirements and success metrics

Initial engineering targets, validated through testing, not guarantees.

- **Correctness:** KPI calculations have unit tests and documented formulas.
- **Consistency:** charts and reports use the same persisted result set.
- **Traceability:** every transformation and analysis run is recorded.
- **Security:** users cannot access another user's data or files (automated tests).
- **Reliability:** failures surface clearly; retries are bounded.
- **Performance:** prototype target is a 50 MB upload and about 100,000 rows. Pandas can use several times the file size in memory, so enforce row and memory caps and measure on the real host; DuckDB is the upgrade path.
- **Accessibility:** core workflows are keyboard-usable; charts have table alternatives.
- **Maintainability:** frontend, API, analytics, cleaning, and agent logic live in separate modules; TypeScript types are generated from OpenAPI.

### Product success metrics (to measure after launch)
- Median time from upload to first dashboard.
- Share of agent answers whose numbers exactly match deterministic recalculation (target: 100% on the evaluation set).
- Unsupported-claim rate on the evaluation set (target: near zero).
- Share of runs that complete without error.
- Share of users who complete the upload-to-export workflow.

### MVP acceptance criteria
- A signed-in user can upload a valid CSV/Excel file and see schema/profile results.
- A user can confirm a column mapping.
- The original data remains unchanged after cleaning, and each cleaning creates a new dataset version.
- Cleaning is previewable, approved by the user where required, and logged.
- Required data-quality checks run before analysis.
- Four sales KPIs work when their required fields exist and match documented formulas.
- A natural-language request invokes only registered tools and returns structured findings, asking for clarification when information is missing.
- Dashboards use validated, persisted results and can be saved and reloaded with identical values.
- Recommendations include evidence references and limitations.
- Users can export cleaned data and a report; export cells are formula-safe.
- Another user's data is inaccessible.
- Automated tests cover core calculations, authorization, validation, API errors, and agent evaluations.

## 16. Testing and evaluation

### Unit tests
- KPI formulas and edge cases (zero baselines, empty periods, nulls, negative quantities).
- Type conversion and missing-value rules.
- Duplicate handling and cleaning operations.
- Column-mapping suggestions.
- Dashboard-spec validation.
- Pydantic request/response schemas.
- Export escaping.

### Integration tests
- FastAPI routes and database persistence.
- Upload, profile, map, clean, validate flow.
- Analysis run creation and completion; `needs_input` and `interrupted` states.
- Authorization across two users, for every route.
- Export authorization and expiration.

### Agent evaluations
Use a fixed set of requests and datasets. Evaluate:
- Tool selection correctness.
- Whether the agent asks for missing information.
- Numerical agreement with deterministic calculations.
- Evidence traceability.
- Unsupported-claim rate.
- Handling of tool failures and malicious instructions inside cell values.

CI runs agent evaluations against recorded or mocked LLM responses so they are deterministic and free; live evaluations run on demand.

### End-to-end
Playwright flows: sign in, upload, map, clean, analyze, dashboard, export, unauthorized access.

## 17. Repository structure

```text
ai-bi-agent/
├── frontend/                       # Next.js + TypeScript
│   ├── src/app/
│   ├── src/components/
│   ├── src/features/
│   ├── src/lib/api/                # generated OpenAPI types + client
│   ├── src/lib/supabase/
│   └── package.json
├── backend/                        # FastAPI
│   ├── app/
│   │   ├── api/v1/
│   │   ├── core/                   # config, auth, errors, request IDs
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── analytics/
│   │   ├── cleaning/
│   │   ├── agent/
│   │   └── main.py
│   ├── tests/
│   └── pyproject.toml
├── supabase/
│   └── migrations/
├── docs/
│   ├── PRD.md
│   ├── LIFECYCLE_10_PHASES.md
│   ├── SETUP_ENV_AND_DATABASE.md
│   ├── KPI_DEFINITIONS.md
│   └── DECISIONS.md
├── .env.example files (frontend/ and backend/)
└── README.md
```

## 18. Delivery phases

The ten phases, in order, are defined in `LIFECYCLE_10_PHASES.md`:

0. Foundation and tooling
1. Database, auth and project CRUD
2. Upload, validation and storage
3. Profiling and data-quality report
4. Column mapping, cleaning and validation
5. Analytics and KPI library
6. Dashboards, reports and exports (shippable checkpoint without AI)
7. Agent orchestration
8. Recommendations and evaluation
9. Security, deployment and launch

The agent (Phase 7) starts only after Phases 5 and 6 pass their acceptance gates.

## 19. Definition of done

A feature is done when:
- Requirements and edge cases are documented.
- Inputs and outputs are validated.
- Authentication, authorization, and error handling are implemented.
- Tests pass, including authorization tests for new routes.
- Logs contain useful metadata and request IDs but no secrets or raw sensitive records.
- The UI handles loading, empty, success, and failure states.
- Documentation and `.env.example` files are updated.
- No unsupported claims or fabricated analytics are introduced.

The MVP is done when all MVP acceptance criteria (section 15) pass and the deployed app completes the main workflow with unauthorized access blocked.

## 20. Decisions log

| Decision | Choice | Revisit when |
|---|---|---|
| Auth | Supabase Auth required; FastAPI verifies JWT | Adding team workspaces |
| Data access | All through FastAPI; RLS deny-by-default | Browser needs direct reads |
| Runs | Single `runs` table with `run_type` | Run types diverge heavily |
| Versioning | `dataset_versions`; analyses reference a version | Never expected |
| Background work | FastAPI background tasks plus polling | Runs exceed time limits or need resume |
| Cleaned storage | Parquet | Datasets exceed memory caps (consider DuckDB) |
| Charts | Recharts | Need advanced statistical plots |
| Python | 3.12 | Dependency incompatibility |
| Agent framework | Single orchestrator, no LangGraph | Branching or checkpointing needed |
| Relative dates | Anchor to dataset max date | User requests a calendar-today mode |
| Retention periods | To be set in Phase 1 | Before production |

## 21. Glossary

- **Project:** a user-owned workspace holding datasets, runs, and dashboards.
- **Dataset:** one uploaded table, with a schema and column mapping.
- **Dataset version:** an immutable snapshot of a dataset (raw version 1; each applied cleaning adds one).
- **Run:** one tracked unit of work (profiling, cleaning, or analysis) with status, timestamps, and outputs.
- **Analysis result:** a persisted, typed output of a deterministic tool, referenced by dashboards, reports, and recommendations.
- **Tool:** a registered, schema-validated function the agent may call.
- **Column mapping:** the user-confirmed link between dataset columns and canonical fields such as revenue or order date.
- **Anchor date:** the maximum valid date in the dataset, used to resolve relative ranges.
