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
