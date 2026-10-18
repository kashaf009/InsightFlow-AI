# InsightFlow AI

InsightFlow AI is a business-intelligence workspace that turns uploaded sales
data into traceable metrics, dashboards, and recommendations. The repository is
currently in **Phase 2.1 (upload contracts and file hardening)**: the Next.js
frontend, Supabase JWT/project boundary, and an offline-testable CSV/XLSX
validation service are available. Raw storage, dataset persistence, analytics,
and the agent are still planned work.

## Prerequisites

- Git
- Node.js 24.15.0 (read `.nvmrc`; `nvm use` is recommended)
- Python 3.12
- [`uv`](https://docs.astral.sh/uv/) for the locked backend environment
- Docker, only for the container workflow

The local validation suite does not require Supabase credentials or an LLM key.
Protected project routes and the browser sign-in flow do require the public
Supabase settings and server-side JWT/database settings described in the
environment templates. If Python 3.12 is not installed globally, `uv` can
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
{"status":"ok","version":"0.1.0"}
```

Start the frontend in a second terminal:

```bash
make run-frontend
```

Open <http://localhost:3000>. The page exposes the current sign-in and project
workspace flow; upload storage and downstream analysis remain clearly outside
the implemented scope.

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

The health route is public by design. Project routes require Supabase JWT
verification and ownership checks. The backend's Phase 2.1 validator accepts
only hardened CSV/XLSX candidates, rejects unsafe or malformed input with stable
errors, and does not persist or modify source bytes. The upload endpoint,
private-storage adapter, and dataset records are the next Phase 2 slices. The
application will not let an LLM invent metric values or execute arbitrary code;
those rules are defined in the PRD and guide all later phases.

## Data retention and deletion

MVP data remains stored until the user deletes the project or dataset. Project
deletion is owner-only and cascades dependent metadata through the database
foreign keys; another user's project is returned as not found. Export links are
short-lived, using the configured signed-URL TTL. Supabase platform backups may
have their own retention period.
