# AI Business Intelligence Agent: 10-Phase Development Lifecycle

Stack: Next.js + TypeScript, FastAPI (Python 3.12), Supabase (Postgres, Auth, Storage), Pandas/NumPy, Recharts, LLM tool calling.

Order rule: each phase only depends on earlier phases. Basic plumbing comes first, deterministic data work in the middle, the LLM agent late, and hardening and launch last. Do not start the agent (Phase 7) until Phases 5 and 6 pass their gates.

Durations assume one intermediate developer, part-time.

---

## Phase 0: Foundation and tooling (2-4 days)
**Level: basic**

Tasks
1. Create the Git repo with `frontend/`, `backend/`, `supabase/`, `docs/`. Add `.gitignore` (covers `.env*`, `node_modules`, `.venv`, `__pycache__`, `*.parquet` test output).
2. `frontend`: create the Next.js App Router app with TypeScript and Tailwind. Add ESLint, Prettier and a test runner (Vitest).
3. `backend`: create the FastAPI app (Python 3.12) with `pyproject.toml`, Ruff, mypy (optional) and pytest.
4. Add `GET /api/v1/health` returning `{status, version}`.
5. Add `.env.example` files (names only). See `SETUP_ENV_AND_DATABASE.md`.
6. Add a CI workflow: lint, type-check, test for both apps.
7. Deploy a "hello world" of both apps now (for example frontend on Vercel, backend on Render, Railway or Fly.io). Configure CORS and env vars early.
8. Write the README with exact local run commands.
9. Record decisions in `docs/DECISIONS.md` (limits, hosting, chart library).

Deliverables: both apps run locally and deployed; health check works; CI green.
Gate: a new developer starts both apps from the README alone.

---

## Phase 1: Database, auth and project CRUD (4-6 days)
**Level: basic to intermediate**

Tasks
1. Create the Supabase project (and the local stack with the Supabase CLI).
2. Apply migration `0001_initial_schema.sql` (see setup guide): `projects`, `datasets`, `dataset_versions`, `runs`, `cleaning_operations`, `analysis_results`, `dashboards`, `agent_events`, `exports`.
3. Make Supabase Auth required. The frontend signs in; FastAPI verifies the Supabase JWT on every protected route.
4. Decide the access model: all data access goes through FastAPI. Enable RLS on every table with no browser policies (deny by default), as defense in depth.
5. Implement `POST/GET /projects`, `GET /projects/{id}`, and delete project.
6. Add an ownership dependency in FastAPI that every route reuses.
7. Build login and the Projects page in Next.js.
8. Define the error envelope: `{error: {code, message, next_step, request_id}}` and a request-ID middleware.
9. Decide retention and deletion rules (raw files, logs, exports).

Deliverables: sign-in, create/list own projects, migrations in Git.
Gate: user A cannot read, update or delete user B's project (automated test).

---

## Phase 2: Upload, validation and storage (1 week)
**Level: intermediate**

Tasks
1. Build the upload UI (file picker, progress, error states).
2. Backend validation: extension, MIME and file signature, size cap, row cap, encoding and delimiter detection, filename sanitization.
3. Excel hardening: reject `.xlsm`/macros, guard against zip bombs (cap uncompressed size), read values not formulas, worksheet selection.
4. Store the original file in a private bucket; never modify it.
5. Parse to a DataFrame; write the dataset record and a `dataset_versions` row (version 1, kind `raw`).
6. Convert to Parquet for fast, type-preserving loading (keep the raw upload untouched).
7. Run long work as a background task with a run ID and a polling status endpoint (`queued`, `running`, `succeeded`, `failed`, `interrupted`).
8. Tests: empty file, malformed rows, wrong format, oversize file, bad encoding.

Deliverables: upload to stored dataset with metadata.
Gate: valid files import without data loss; invalid files give clear errors.

---

## Phase 3: Profiling and data-quality report (4-6 days)
**Level: intermediate**

Tasks
1. Profile service: column names, inferred types, row/column counts, missing counts and percentages, exact duplicates, numeric and categorical summaries.
2. Detect date and number conversion failures and suspicious values. Label them "detected anomalies", not "errors".
3. Persist the profile (JSON) and expose `GET /datasets/{id}/profile`.
4. Build the data preview (first N rows, paginated) and the quality report screen with loading, empty and failure states.
5. Tests against small fixtures with known answers.

Deliverables: profile screen backed by persisted results.
Gate: profile numbers match manually verified fixtures; nothing is fabricated.

---

## Phase 4: Column mapping, cleaning and validation (1-1.5 weeks)
**Level: intermediate**

Tasks
1. Column mapping: auto-suggest which columns are date, revenue, quantity, price, order ID, category, product, region. The user confirms. Save in `datasets.column_mapping`. This step unlocks everything in Phase 5.
2. Deterministic cleaning functions: trim whitespace, normalize column names, parse dates and numbers with explicit formats, flag duplicates, missing-value policies.
3. Two-step flow: `POST /datasets/{id}/cleaning-previews` then `POST /cleaning-previews/{id}/apply` with approvals.
4. Define "high-impact" numerically (for example any row deletion, or more than 5% of rows or cells changed) and require approval for those.
5. Never auto-delete outliers; never fill key columns without a rule or approval.
6. Quarantine rows that cannot be parsed safely.
7. Each operation logs type, parameters, timestamp, affected rows and cells, and approver in `cleaning_operations`.
8. Save the result as a new dataset version (Parquet) with `parent_version_id`.
9. Post-cleaning validation (required columns present, types valid).
10. Build the cleaning review UI (before/after, approve/reject).
11. Unit tests for every transformation and edge case.

Deliverables: preview, approve, apply, validate, with a full audit log.
Gate: the raw file is unchanged and the user can inspect exactly what changed.

---

## Phase 5: Deterministic analytics and KPI library (1 week)
**Level: intermediate to advanced**

Tasks
1. Write the KPI spec first (`docs/KPI_DEFINITIONS.md`):
   - Revenue: sum of the total column, or quantity x price if no total.
   - Units sold: sum of quantity.
   - Order count: distinct order ID.
   - AOV: revenue / distinct orders.
   - Treatment of returns, refunds, negative quantities, cancelled orders.
   - Single currency in the MVP; flag mixed values.
2. Implement the KPIs with a version number on each definition.
3. Period comparison with explicit windows. Relative ranges ("last six months") anchor to the dataset's maximum date, and the anchor is displayed.
4. Group-by metrics (category, product, region) and time series.
5. Contribution analysis: category change divided by total change; define handling of new or vanished categories and zero baselines.
6. Add a non-LLM endpoint `POST /datasets/{id}/metrics/query` that returns typed JSON (values, date range, units, filters, assumptions, missing fields) and persists to `analysis_results`.
7. Build a synthetic sales dataset and fixtures with hand-calculated answers.
8. Tests: same input gives the same output; edge cases (empty period, zero baseline, null values).

Deliverables: tested analytics services and metrics endpoint.
Gate: every KPI has a documented formula and passing tests.

---

## Phase 6: Dashboards, reports and exports (1 week)
**Level: advanced frontend plus backend**

Tasks
1. Define the dashboard JSON schema (KPI card, line chart, bar chart, table only).
2. Spec validator: fields, metrics, aggregations, chart types and filters must exist in the persisted results.
3. Build reusable components with Recharts. Add a data-table alternative for each chart (accessibility).
4. Dashboard page showing date range, units and active filters. Values come only from backend results.
5. Save and reload dashboards (`dashboards` table).
6. Report view: KPIs, quality notes, findings placeholder.
7. Exports: cleaned CSV and a simple report (PDF or HTML). Escape cells starting with `=`, `+`, `-`, `@` to prevent formula injection. Use short-lived signed URLs. Add `POST /projects/{id}/exports`.
8. Keyboard and label checks for core controls.

Deliverables: dashboard from the metrics endpoint, saved config, exports.
Gate: a reloaded dashboard shows values identical to the analytics API output.

> Checkpoint: this is a shippable product without AI. If time is short, stop here and release.

---

## Phase 7: Agent orchestration and natural-language analysis (1-2 weeks)
**Level: advanced**

Tasks
1. Pydantic schemas for the analysis plan and for each tool's input and output.
2. Tool registry (approved tools only): `get_schema`, `profile_dataset`, `validate_dataset`, `preview_cleaning`, `calculate_kpi`, `compare_periods`, `group_metric`, `create_dashboard_spec`, `generate_report`. The agent can preview cleaning but never apply it; `apply_cleaning` is user-only.
3. A single orchestrator loop using LLM tool calling. Add LangGraph later only if branching or checkpointing is needed.
4. Context policy: send only schema, aggregates and small capped samples to the model, never full raw rows. Treat column names and cell values as untrusted. Show a notice that data goes to a third-party LLM provider.
5. Budgets: for example 8 tool calls, 60 s timeout, token cap, row cap per run.
6. Bounded retries for transient errors only. Never retry non-idempotent actions blindly.
7. Ask a clarifying question when a required column or metric definition is missing (status `needs_input`).
8. Persist every step to `agent_events` with the request ID.
9. Validate every LLM output against its schema before use; the LLM may summarize numbers but never generate them.
10. Build the analysis workspace UI with run progress.

Deliverables: natural-language analysis through registered tools.
Gate: for supported questions the right tools run, reported values equal the deterministic results, and missing data is admitted.

---

## Phase 8: Recommendations and evaluation (4-6 days)
**Level: advanced**

Tasks
1. Recommendation schema: title, finding, evidence references, interpretation, action, confidence, limitations.
2. Require evidence IDs for each finding; separate facts, hypotheses and actions.
3. Forbid causal claims without suitable analysis.
4. Build the evaluation set: missing data, contradictory data, flat trends, outliers, tool failures, and prompt-injection text inside cells.
5. Metrics: numeric agreement, tool-selection accuracy, unsupported-claim rate, evidence traceability.
6. In CI, run evals against recorded or mocked LLM responses so they are free and deterministic; run live evals on demand.
7. Manual review pass; refine prompts and schemas.
8. Add a human-approval boundary for any future action that changes an external system.

Deliverables: evidence-linked recommendations and a repeatable eval suite.
Gate: every recommendation traces to results, states limitations, and invents no causes or impacts.

---

## Phase 9: Security, resilience, deployment and launch (1 week plus buffer)
**Level: advanced**

Tasks
1. Secret audit: nothing in client bundles, logs or Git history; rotate any exposed key.
2. Verify authentication and ownership on every endpoint (automated route sweep).
3. Review storage: private buckets, signed URLs only, expiry tested.
4. Request size limits, rate limits, timeouts, resource caps. Check memory use at the maximum upload (50 MB, about 100k rows); consider DuckDB if Pandas is too heavy.
5. Structured logs with request IDs, stable error codes, no raw sensitive records.
6. Retention job and delete-project cascade (files, versions, exports).
7. Use the Supabase connection pooler; set production CORS to the real frontend origin.
8. Health and readiness checks; backup and restore instructions.
9. Run the full test suite plus Playwright end-to-end tests (upload, clean, analyze, dashboard, export, unauthorized access).
10. Production smoke test; write the deployment doc and runbook; add basic monitoring and error tracking.
11. Collect early feedback; track time to first dashboard and the unsupported-claim rate.

Deliverables: deployed MVP, security and test checklist, runbook.
Gate: a user completes the full workflow in production, unauthorized access is blocked, and failures surface safely.

---

## Summary table

| # | Phase | Level | Time |
|---|---|---|---|
| 0 | Foundation and tooling | Basic | 2-4 days |
| 1 | Database, auth, project CRUD | Basic-Intermediate | 4-6 days |
| 2 | Upload, validation, storage | Intermediate | 1 week |
| 3 | Profiling and quality report | Intermediate | 4-6 days |
| 4 | Column mapping, cleaning, validation | Intermediate | 1-1.5 weeks |
| 5 | Analytics and KPI library | Intermediate-Advanced | 1 week |
| 6 | Dashboards, reports, exports | Advanced | 1 week |
| 7 | Agent orchestration | Advanced | 1-2 weeks |
| 8 | Recommendations and evaluation | Advanced | 4-6 days |
| 9 | Security, deployment, launch | Advanced | 1 week + buffer |

Total: about 10-13 weeks part-time. Cleaning (Phase 4) and the agent (Phase 7) are the most likely to run over.
