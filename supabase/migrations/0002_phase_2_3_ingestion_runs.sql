-- InsightFlow AI Phase 2.3 schema extensions for tracked ingestion runs.
-- Raw storage_path values remain immutable; this field points to the separate
-- derived Parquet artifact and is never returned by the API.

alter table public.dataset_versions
  add column if not exists parquet_storage_path text;

-- 0001 created the check constraint from the inline run_type expression. Drop
-- and recreate that versioned constraint so existing databases can add the
-- ingestion type without changing the original migration.
alter table public.runs
  drop constraint if exists runs_run_type_check;

alter table public.runs
  add constraint runs_run_type_check
  check (run_type in ('profiling', 'cleaning', 'analysis', 'ingestion'));
