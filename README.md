# InsightFlow AI

InsightFlow AI is a business-intelligence workspace that turns uploaded sales
data into traceable metrics, dashboards, and recommendations. The repository has
completed local Phase 6.5: the Next.js frontend, Supabase
JWT/project boundary, hardened CSV/XLSX validation, owner-scoped raw upload
persistence, private Parquet materialization, tracked ingestion runs,
owner-scoped run polling, profiling, deterministic cleaning previews,
immutable version history, documented deterministic sales KPIs, saved
dashboards, and deterministic dashboard reports are available. The metrics
endpoint is backend-only; exports and the agent remain planned work.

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

The API listens on <http://localhost:8000>. Verify the public Phase 0 contract:

```bash
curl http://localhost:8000/api/v1/health
```

Expected response:

```json
{ "status": "ok", "version": "0.1.0" }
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
stored metric warnings and assumptions, and report limitations. Findings are an
explicit empty placeholder with `pending_phase_8` status; the report never
recomputes a KPI, generates causal text, or copies sample insights. The
protected `/projects/{project_id}/reports` page selects a saved dashboard,
renders the report in the calm document layout, and keeps the export action
disabled until Phase 6.6.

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
operations are deterministic, approval-gated, and auditable.

## Data retention and deletion

MVP data remains stored until the user deletes the project or dataset. Project
deletion is owner-only and cascades dependent metadata through the database
foreign keys; another user's project is returned as not found. Export links are
short-lived, using the configured signed-URL TTL. Supabase platform backups may
have their own retention period.
