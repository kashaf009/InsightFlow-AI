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

