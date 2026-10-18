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
