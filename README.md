# InsightFlow AI

InsightFlow AI is a business-intelligence workspace that turns uploaded sales
data into traceable metrics, dashboards, and recommendations. The repository has
completed local Phase 6.7: the Next.js frontend, Supabase
JWT/project boundary, hardened CSV/XLSX validation, owner-scoped raw upload
persistence, private Parquet materialization, tracked ingestion runs,
owner-scoped run polling, profiling, deterministic cleaning previews,
immutable version history, documented deterministic sales KPIs, saved
dashboards, deterministic dashboard reports, and formula-safe CSV/HTML exports
with short-lived signed URLs are available. The metrics endpoint is
backend-only; the agent remains planned work.

## Prerequisites

- Git
- Node.js 24.15.0 (read `.nvmrc`; `nvm use` is recommended)
- Python 3.12
- [`uv`](https://docs.astral.sh/uv/) for the locked backend environment
- Docker, only for the container workflow

The local validation suite does not require Supabase credentials or an LLM key.
The browser auth flow requires the public Supabase URL and anon key; protected
project routes also require the server-side JWT/database settings described in
the environment templates. If Python 3.12 is not installed globally, `uv` can
provision the pinned runtime when network access is available.

## First checkout

Run these commands from the repository root:

```bash
make setup
```

This installs the backend from `backend/uv.lock` and the frontend from
`frontend/package-lock.json`. For future phases, copy the safe templates when
you need local configuration:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Do not put real secrets in either example file or commit the copied files.

## Run locally

Start the backend in one terminal:

```bash
make run
```

For browser QA or long-lived SSE streams, use `make run-stable` instead. It runs
the same API without the `--reload` watcher, which can otherwise drop an
in-flight request and appear as `Could not reach the InsightFlow API`.

The API listens on <http://localhost:8000>. Verify the public Phase 0 contract:

```bash
curl http://localhost:8000/api/v1/health
```

Expected response:

```json
{ "status": "ok", "version": "0.1.0" }
```

To check both the health contract and the browser CORS preflight:

```bash
make check-local-api
```

Start the frontend in a second terminal:

```bash
make run-frontend
```

Open <http://localhost:3000>. The public landing page links to the Supabase
authentication flow:

- `/login` — sign in with a Supabase email/password session
- `/signup` — create an account and handle email confirmation/resend
- `/auth/callback` — process the Supabase confirmation/session callback
- `/projects` — protected FastAPI-backed project workspace
- `/projects/{project_id}/datasets/upload` — protected CSV/XLSX upload UI with ingestion polling
- `/projects/{project_id}/dashboards` — protected dashboard list and metric-backed builder
- `/dashboards/{dashboard_id}` — protected saved dashboard view with charts, accessible tables, and metadata
- `/projects/{project_id}/reports` — protected deterministic dashboard report with KPI, quality, limitation, and findings-placeholder sections

Only the canonical `/login` and `/signup` routes are exposed. The protected
upload endpoint is:

```text
POST /api/v1/projects/{project_id}/datasets/upload
GET  /api/v1/projects/{project_id}/datasets?limit=20&offset=0
GET  /api/v1/datasets/{dataset_id}
GET  /api/v1/runs/{run_id}
GET  /api/v1/datasets/{dataset_id}/profile
POST /api/v1/datasets/{dataset_id}/profile/retry
GET  /api/v1/datasets/{dataset_id}/preview?page=1&page_size=10
GET  /api/v1/datasets/{dataset_id}/column-mapping
PUT  /api/v1/datasets/{dataset_id}/column-mapping
POST /api/v1/datasets/{dataset_id}/cleaning-previews
GET  /api/v1/cleaning-previews/{preview_id}
POST /api/v1/cleaning-previews/{preview_id}/apply
GET  /api/v1/datasets/{dataset_id}/versions
GET  /api/v1/datasets/{dataset_id}/versions/{version_id}/audit
GET  /api/v1/datasets/{dataset_id}/validation
POST /api/v1/datasets/{dataset_id}/metrics/query
POST /api/v1/projects/{project_id}/dashboards
GET  /api/v1/projects/{project_id}/dashboards?limit=20&offset=0
GET  /api/v1/dashboards/{dashboard_id}
PUT  /api/v1/dashboards/{dashboard_id}
DELETE /api/v1/dashboards/{dashboard_id}
GET  /api/v1/dashboards/{dashboard_id}/report
POST /api/v1/projects/{project_id}/exports
GET  /api/v1/exports/{export_id}
GET  /api/v1/exports/{export_id}/download?expires=...&signature=...
```

The upload accepts one CSV/XLSX multipart file and an optional `worksheet` form
field. Local development stores immutable raw and derived objects below
`.data/storage`. For production, set `STORAGE_BACKEND=supabase` and provide the
server-only Supabase service-role key; the raw and cleaned-data buckets remain
private and storage paths are never returned to the browser. A successful upload
creates a queued `ingestion` run and returns its safe ID. FastAPI processes the
raw object in a background task, writes a separate Parquet artifact to the
private cleaned-data bucket, and exposes `queued`, `running`, `succeeded`,
`failed`, or `interrupted` status through the polling endpoint. The raw upload is
never replaced or modified.

After the derived Parquet artifact is available, the backend queues a separate
owner-scoped profiling run and persists its deterministic quality result. The
profile endpoint reports `not_ready`, `queued`, `running`, `succeeded`,
`failed`, or `interrupted`; the retry endpoint starts a new profile run after a
failure. The preview endpoint returns bounded, deterministic pages from the
private Parquet artifact and never exposes storage paths. The authenticated
frontend views are available at:

```text
/projects/{project_id}/datasets/{dataset_id}/profile
/projects/{project_id}/datasets/{dataset_id}/preview
/projects/{project_id}/datasets/{dataset_id}/columns
/projects/{project_id}/datasets/{dataset_id}/cleaning
/projects/{project_id}/datasets/{dataset_id}/validation
/projects/{project_id}/datasets/{dataset_id}/versions
```

The profile view renders only persisted backend profile values and labels
anomalies as possible issues. The preview view uses the API's stable page and
page-size contract, with horizontal scrolling for wide tables and no prototype
sample rows.

Cleaning previews are calculated from the latest immutable dataset version by
default and persisted behind the same owner boundary. An optional
`source_version_id` previews against any earlier owned version, which allows a
new branch to be created from the raw upload after later cleanings exist.
High-impact changes require an explicit approval before the apply run creates a
separate cleaned Parquet version; the raw upload remains unchanged. Apply runs
are available through the existing `/api/v1/runs/{run_id}` polling endpoint.

The version history endpoint lists every immutable version in order, flags the
current latest version, and never returns storage paths. The per-version audit
endpoint returns the exact approval flag, approver, preview ID, source version,
tracked run, and one ordered operation record per applied transformation, so the
owner can inspect precisely what changed and from which version.

The metrics endpoint runs deterministic, non-LLM sales analytics over the
latest immutable version, or an explicit `version_id`. It supports revenue,
units sold, distinct order count, and average order value; absolute, relative
(anchored to the dataset maximum date) and comparison periods; exact dimension
filters; bounded category/product/region grouping; day/week/month series; and
contribution analysis. Every successful query writes one `analysis` run and one
`analysis_results` row with `result_type = "metrics_query"` and returns the
result ID. Missing fields and mixed currencies are reported as unavailable
metrics with reason codes, never as invented values. The formulas, policies,
bounds, and limitations are documented in `docs/KPI_DEFINITIONS.md` (metric
version `1.0`).

Dashboards store only a bounded dashboard specification (`docs/DASHBOARD_SPEC.md`)
that references persisted `metrics_query` result IDs; the API reloads those
stored payloads and returns the KPI/line/bar/table data, so a reload cannot
recompute or drift from the analytics output. Create, list, load, update, and
delete routes all enforce the project-owner boundary. A missing result leaves the
saved layout readable with an explicit unavailable reason rather than a
fabricated value. The authenticated dashboard route lists only the owner's saved
dashboards and provides a builder that runs one explicit metrics query per widget,
shows the returned stored values and warnings, supports keyboard reordering, and
saves the validated spec through the API. The saved dashboard view resolves widget
data again from persisted results, renders KPI cards, Recharts line/bar views, and
real data tables, and exposes a `Chart view` / `View as table` toggle so every
chart has an accessible identical-value table alternative.

The dashboard report route composes a document-style report from the same
persisted results plus the stored dataset profile. It returns KPI summaries,
profile quality notes (rows, columns, missing values, duplicates, anomalies),
stored metric warnings and assumptions, report limitations, and verified
recommendations from the latest succeeded analysis with their provenance (or an
explicit unavailable state). The report never recomputes a KPI, generates causal
text, or copies sample insights. Recommendations are advisory only and require
human approval. The protected `/projects/{project_id}/reports` page selects a
saved dashboard, renders the report in the calm document layout, and opens an
export dialog for a standalone HTML report or a CSV of an immutable dataset
version.

The analysis workspace renders each verified recommendation as separate measured
fact, hypothesis, and suggested-next-step content, followed by evidence result
IDs, limitations, confidence, and an `Advisory only — requires human approval`
boundary. Withheld and unavailable sets explain their state. The UI provides no
recommendation execution or approval control; review and action remain with the
human operator.

Exports are written to the private exports bucket (`exports` by default) and are
never served from a public object path. `POST /api/v1/projects/{project_id}/exports`
accepts `kind = "report"` with `dashboard_id`, or `kind = "csv"` with
`dataset_id` plus an optional `dataset_version_id` (defaults to the latest owned
version). Unrelated or mixed selections are rejected with
`EXPORT_INVALID_REQUEST`; another user's project, dataset, version, or dashboard
is returned as not found. CSV exports use stable column order, UTF-8, RFC 4180
quoting, deterministic null handling, and apostrophe-prefixing for headers and
cells that begin with `=`, `+`, `-`, or `@` to prevent spreadsheet formula
injection. HTML reports contain inline CSS only, escaped text, persisted values,
dataset/metric versions, timestamps, limitations, verified recommendations from
the latest succeeded analysis with their provenance, or an explicit unavailable
findings state. Recommendations are advisory only and require human approval.
Reports load no scripts or external assets. PDF and XLSX exports are not
implemented.

`GET /api/v1/exports/{export_id}` returns a fresh short-lived download URL for an
owned export and refreshes its stored expiry. The default TTL is 300 seconds
(`SIGNED_URL_TTL_SECONDS`, bounded 30–3600). In Supabase mode the URL is a real
Storage signed URL; in local mode it is an HMAC capability URL validated by
`GET /api/v1/exports/{export_id}/download`. The capability signature covers the
export ID, expiry, and private object key, is compared in constant time, and the
route rejects tampered, expired, or unknown links. Responses never expose
storage paths, the signing secret, or provider credentials. CSV exports are
bounded to 200,000 rows and 25 MB by default (`EXPORT_MAX_ROWS`, `EXPORT_MAX_MB`)
and fail with `EXPORT_TOO_LARGE` before creating a row or object when a limit is
exceeded. Failed object writes or metadata persistence leave no partial export.
Local capability URLs require `EXPORT_SIGNING_SECRET`; set
`PUBLIC_API_BASE_URL` when the API origin seen by the browser differs from the
request base URL. Live Supabase signed-URL verification remains a separately
authorized integration check.

### Phase 6 gate

Phase 6.7 closes the dashboard phase with an offline, deterministic gate. The
test `test_phase6_gate_two_reloads_match_persisted_payload_exactly` creates a
persisted metrics result, saves a dashboard with KPI, line, bar, and table
widgets, reloads it twice, and asserts the full response is identical while each
widget's values, units, warnings, filters, date range, assumptions, versions, and
unavailable reason equal the stored `analysis_results.payload_json`. The export
gate asserts CSV formula escaping and that a local signed download stops working
after its expiry. Additional tests require a valid JWT on every protected
dashboard, report, and export route and verify two-user isolation.

Accessibility pass: form fields are labelled and error-linked, the export dialog
traps and restores focus, chart view toggles expose `aria-pressed` and a
same-value table alternative, data tables have captions and scoped headers, long
titles wrap, and reduced-motion disables pulse animations. No migration was
added or applied. An authenticated-browser screenshot comparison and live
Supabase signed-URL check remain environment-dependent evidence gaps, not
claimed passes.

### Agent tools

Phase 7.1 adds the versioned analysis-plan and registered-tool contracts in
`backend/app/schemas/agent.py`, documented in `docs/AGENT_TOOLS.md`. The agent
may call only ten registered tools; `apply_cleaning` is never callable. Every
tool input and output is a strict bounded model, metric results must carry a
persisted `result_id`, and a non-`ok` result cannot carry a payload. The
provider adapter targets OpenAI-compatible endpoints and supports Groq, Euri,
and a local Ollama server; tests run offline against mocked responses.

Phase 7.3 adds the bounded orchestrator in `backend/app/services/agent.py` and
the provider adapter in `backend/app/services/llm.py`. One run reads an
owner-scoped schema snapshot, validates a JSON plan, rejects forbidden or
unknown tools before execution, runs steps through the closed registry, retries
only idempotent reads, and enforces tool-call, wall-clock, and token budgets.
The final answer may cite only persisted `result_id` values produced by that
run; a number that does not appear in those results is rejected. The default
provider profile is local Ollama (`llama3.1:latest`, no key). No route,
migration, or frontend change was added in this slice.

Phase 7.4 adds the analysis API and workspace. `POST
/api/v1/datasets/{dataset_id}/analyses` queues one analysis run,
`GET /api/v1/analyses/{analysis_id}` returns the run, its ordered steps, and the
grounded answer, and `POST /api/v1/analyses/{analysis_id}/dashboard` turns one
cited observation into a saved dashboard. Every route requires a Supabase JWT and
project ownership; another user's analysis returns 404. The prompt context
contains the dataset schema plus persisted profile aggregates only — no raw rows
in the base context — and tools that need samples return bounded, capped values in
their own results. The run reuses the existing `runs` (`run_type = "analysis"`,
`analysis_id` is the run ID) and `agent_events` tables, so no migration was added;
events are sanitized before persistence and the API never returns tool payloads or
raw rows. `needs_input` is a terminal run status that carries a clarifying
question and no error code. The `/projects/[projectId]/analyses` workspace shows
the question composer, honest progress, the recorded tool-step list, an answer
with persisted-result evidence, the `needs_input` clarification state, a safe
failure state, and the third-party-LLM notice.

Phase 7.5 adds the deterministic evaluation gate in
`backend/tests/test_agent_evaluation.py`, driven by the fixed cases in
`backend/tests/fixtures/agent/evaluation_cases.json`. The eight cases cover a
supported KPI question, a period comparison, a grouping question, a missing
column, an ambiguous metric definition, a flat dataset, a tool failure, and
prompt-injection text inside a cell. Each case runs offline against a scripted
LLM and asserts the selected tools, numeric agreement with the persisted
deterministic result, `needs_input` correctness, safe failure, and the absence
of unsupported causal language. The injection case proves the plan prompt
contains no cell text, while a malicious answer that follows the cell text and
reports an unpersisted `999999.00` is rejected by the grounding guard. The
workspace outcome tests cover the answer, `needs_input`, and failure states and
confirm the evidence links and third-party-LLM notice. The gate is offline-only;
a live provider check remains an on-demand manual step and is not claimed as a
pass.


Cleaning preview operation summaries also include up to five bounded
before/after samples per operation, with the source row number when a value
changed and JSON-safe values only. The validation endpoint runs five
deterministic checks against the latest version: required mapping, mapped-column
presence, analytical column types, row availability, and stored-artifact
readiness. It returns `ready` or `action_required` with one explicit result per
check; it does not compute a score, modify data, or infer anything not present in
the confirmed mapping and stored Parquet schema.

### Supabase auth setup

Copy `frontend/.env.example` to `frontend/.env.local` and set the public
Supabase URL and anon/publishable key. In the Supabase dashboard:

1. Enable the Email provider.
2. Configure the Site URL for the frontend origin.
3. Add the callback URL to the Auth redirect allow-list, for example
   `http://localhost:3000/auth/callback`.
4. Keep email confirmation enabled when testing the confirmation screen.

Supabase Auth owns identity, password storage, sessions, refresh tokens, and
confirmation emails. The browser sends only the resulting Bearer access token
to FastAPI; FastAPI verifies it and scopes project access by user ownership.
No custom parallel token format is used.

## Checks

`make test` is the single repository test command. It runs backend and frontend
tests, migration static checks, lint, type-check, and format checks:

```bash
make test
```

The individual quality commands are also available:

```bash
make lint
make format
make check-migrations
```

These checks use locked, offline backend dependencies after `make setup`.

## Docker

Build the local image and run the FastAPI service in a reproducible container:

```bash
make docker-build
make docker-run
```

The image exposes port 8000. Verify the API with the same `curl` command above.
The frontend stays a separate Node.js service: run it locally with
`make run-frontend`, or deploy it separately. Production should normally keep
frontend and backend services separate.

## Deployment preparation

No hosting provider, domain, region, or paid service has been selected yet.
There is intentionally no deployment command that changes a remote system.
Before Phase 0.5, choose providers and place credentials in their secret stores
or in untracked local environment files. Never paste credentials into chat or
commit them. See [`docs/DECISIONS.md`](docs/DECISIONS.md) and
[`docs/SETUP_ENV_AND_DATABASE.md`](docs/SETUP_ENV_AND_DATABASE.md) for the
planned configuration names.

## Repository map

```text
frontend/       Next.js App Router application
backend/        FastAPI application and locked Python environment
supabase/       Database migrations (added in the database phase)
docs/           Product, lifecycle, setup, and decision documents
PROGRESS.md     Canonical implementation progress record
```

## Current scope

The health route is public by design. `/login`, `/signup`, and `/auth/callback`
use the browser-safe Supabase client with persistent sessions and token refresh.
`/projects` and the authenticated `/projects/[projectId]` overview require a
Supabase session, while the backend project routes require
Supabase JWT verification and ownership checks. The backend's Phase 2 validator
accepts only hardened CSV/XLSX candidates, rejects unsafe or malformed input with
stable errors, returns safe request-correlated error envelopes, and does not
modify source bytes. Invalid multipart uploads are verified to leave no storage
or database side effects. Phase 2.2 persists owner-scoped dataset metadata and
raw version 1 through private storage adapters. Phase 2.3 adds deterministic
PyArrow conversion, separate private Parquet artifacts, safe ingestion-run
metadata, startup recovery of stale runs as `interrupted`, and owner-scoped
polling. Phase 3.1 adds deterministic profile contracts and an offline-tested
Parquet profiler; Phase 3.2 adds persisted profiling runs/results and an
owner-scoped paginated preview API; Phase 3.3 adds the authenticated profile and
preview frontend routes with real loading, empty, not-ready, failure, and
session-expired states.
The application will not let an LLM invent metric values or execute arbitrary
code; those rules are defined in the PRD and guide all later phases. Cleaning
operations are deterministic, approval-gated, and auditable. Phase 6 adds
owner-scoped CSV/HTML export creation, private export objects, and short-lived
signed downloads without adding a database migration or changing an existing
API contract.

## Blog Generation

The Blog Generation agent is a separate workspace at `/blog` with its own shell,
sessions, versioned documents, sources, images, and PDF output. It does not add
tabs to the data-analysis workspace. A brief is routed to either research or
direct drafting; the LangGraph pipeline plans sections, writes them in parallel,
merges and quality-checks the draft, adds SEO metadata and optional images, then
finalizes a versioned article. The preview renders sanitized Markdown, and older
versions stay readable through the version picker.

### Configuration

Copy `backend/.env.example` to `backend/.env` and set the blog block. The required
values for generation are:

| Variable | Purpose |
| --- | --- |
| `BLOG_ENABLED` | Feature switch; `false` returns a safe `BLOG_DISABLED` error |
| `EURI_API_KEY`, `EURI_BASE_URL` | Euri credentials shared with the analysis agent |
| `TEXT_MODEL`, `IMAGE_MODEL` | `ChatOpenAI` text model and SDK image model |
| `TAVILY_API_KEY` | Research adapter (optional for direct drafting) |
| `BLOG_MEDIA_BUCKET`, `BLOG_MEDIA_SIGNING_SECRET` | Private image/PDF storage and signed links |
| `BLOG_CACHE_DIR`, `BLOG_CACHE_TTL_HOURS` | File-backed cache root and TTL |
| `BLOG_MAX_*`, `BLOG_RATE_LIMIT`, `BLOG_PDF_RATE_LIMIT` | Budgets and request limits |

Text and image generation are locked to the Euri endpoint at
`https://api.euron.one/api/v1/euri` with `euri-*` model names; legacy
`BLOG_IMAGE_BASE_URL` / `BLOG_IMAGE_API_KEY` overrides are rejected. Tavily is
used only for web research.

No new browser variables are needed; the frontend reuses
`NEXT_PUBLIC_API_BASE_URL` and the Supabase auth variables from
`frontend/.env.example`.

### Run and verify

Apply `supabase/migrations/0007_blog_agent.sql`, create the private
`blog-media` bucket, then start the backend with `make run-stable` and the
frontend with `make run-frontend`. Sign in and open `/blog`, or follow the Blog
card on the landing page. Without the `--reload` watcher, the SSE stream remains
stable across session switches.

```bash
python -m pytest tests -q -k blog
npm test --prefix frontend -- --run
```

## Data retention and deletion

MVP data remains stored until the user deletes the project or dataset. Project
deletion is owner-only and cascades dependent metadata through the database
foreign keys; another user's project is returned as not found. Export links are
short-lived, using the configured signed-URL TTL. Deleting a blog session removes
its versioned documents and the private images and cached PDFs from the blog
media bucket. Supabase platform backups may have their own retention period.
