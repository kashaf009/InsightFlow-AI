-- InsightFlow AI Phase 1 schema.
-- FastAPI is the data-access and ownership enforcement point. RLS is enabled
-- without browser policies as deny-by-default defense in depth.

create extension if not exists pgcrypto;

-- Projects ---------------------------------------------------------------
create table if not exists public.projects (
  id         uuid primary key default gen_random_uuid(),
  owner_id   uuid not null references auth.users(id) on delete cascade,
  name       text not null check (char_length(name) between 1 and 120),
  created_at timestamptz not null default now()
);

create index if not exists projects_owner_idx
  on public.projects(owner_id);

-- Datasets ----------------------------------------------------------------
create table if not exists public.datasets (
  id                    uuid primary key default gen_random_uuid(),
  project_id            uuid not null references public.projects(id) on delete cascade,
  name                  text not null,
  source_filename       text not null,
  original_storage_path text not null,
  row_count             integer check (row_count is null or row_count >= 0),
  column_count          integer check (column_count is null or column_count >= 0),
  schema_json           jsonb,
  column_mapping        jsonb,
  created_at            timestamptz not null default now()
);

create index if not exists datasets_project_idx
  on public.datasets(project_id);

-- Immutable dataset versions: raw v1 plus one version per applied cleaning.
create table if not exists public.dataset_versions (
  id                uuid primary key default gen_random_uuid(),
  dataset_id        uuid not null references public.datasets(id) on delete cascade,
  version           integer not null check (version >= 1),
  kind              text not null check (kind in ('raw', 'cleaned')),
  storage_path      text not null,
  parent_version_id uuid references public.dataset_versions(id) on delete set null,
  cleaning_run_id   uuid,
  row_count         integer check (row_count is null or row_count >= 0),
  created_at        timestamptz not null default now(),
  unique (dataset_id, version)
);

create index if not exists dataset_versions_dataset_idx
  on public.dataset_versions(dataset_id);

-- Runs cover profiling, cleaning, and analysis so history is queryable in one
-- place. The status set is intentionally finite for safe polling behavior.
create table if not exists public.runs (
  id                 uuid primary key default gen_random_uuid(),
  project_id         uuid not null references public.projects(id) on delete cascade,
  dataset_id         uuid references public.datasets(id) on delete cascade,
  dataset_version_id uuid references public.dataset_versions(id) on delete set null,
  run_type           text not null check (run_type in ('profiling', 'cleaning', 'analysis')),
  status             text not null default 'queued'
                     check (status in ('queued', 'running', 'needs_input', 'succeeded',
                                       'failed', 'interrupted')),
  request_text       text,
  plan_json          jsonb,
  summary_json       jsonb,
  error_code         text,
  started_at         timestamptz,
  finished_at        timestamptz,
  created_at         timestamptz not null default now()
);

create index if not exists runs_project_idx
  on public.runs(project_id, created_at desc);

create index if not exists runs_dataset_idx
  on public.runs(dataset_id);

alter table public.dataset_versions
  drop constraint if exists dataset_versions_cleaning_run_fk;

alter table public.dataset_versions
  add constraint dataset_versions_cleaning_run_fk
  foreign key (cleaning_run_id) references public.runs(id) on delete set null;

-- Cleaning audit log ------------------------------------------------------
create table if not exists public.cleaning_operations (
  id              uuid primary key default gen_random_uuid(),
  run_id          uuid not null references public.runs(id) on delete cascade,
  operation_type  text not null,
  parameters_json jsonb not null default '{}'::jsonb,
  affected_rows   integer check (affected_rows is null or affected_rows >= 0),
  affected_cells  integer check (affected_cells is null or affected_cells >= 0),
  approved_by     uuid references auth.users(id) on delete set null,
  created_at      timestamptz not null default now()
);

create index if not exists cleaning_ops_run_idx
  on public.cleaning_operations(run_id);

-- Deterministic analysis results -----------------------------------------
create table if not exists public.analysis_results (
  id          uuid primary key default gen_random_uuid(),
  run_id      uuid references public.runs(id) on delete cascade,
  dataset_id  uuid not null references public.datasets(id) on delete cascade,
  result_type text not null,
  payload_json jsonb not null,
  created_at  timestamptz not null default now()
);

create index if not exists analysis_results_run_idx
  on public.analysis_results(run_id);

create index if not exists analysis_results_dataset_idx
  on public.analysis_results(dataset_id);

-- Saved dashboard specifications -----------------------------------------
create table if not exists public.dashboards (
  id         uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.projects(id) on delete cascade,
  dataset_id uuid not null references public.datasets(id) on delete cascade,
  title      text not null check (char_length(title) between 1 and 160),
  spec_json  jsonb not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists dashboards_project_idx
  on public.dashboards(project_id);

-- Agent traceability ------------------------------------------------------
create table if not exists public.agent_events (
  id         uuid primary key default gen_random_uuid(),
  run_id     uuid not null references public.runs(id) on delete cascade,
  request_id text,
  step_name  text not null,
  status     text not null,
  event_json jsonb,
  created_at timestamptz not null default now()
);

create index if not exists agent_events_run_idx
  on public.agent_events(run_id, created_at);

-- Export records point to private storage objects and short-lived URLs.
create table if not exists public.exports (
  id           uuid primary key default gen_random_uuid(),
  project_id   uuid not null references public.projects(id) on delete cascade,
  run_id       uuid references public.runs(id) on delete set null,
  storage_path text not null,
  expires_at   timestamptz,
  created_at   timestamptz not null default now()
);

create index if not exists exports_project_idx
  on public.exports(project_id);

-- RLS is deliberately enabled with no browser policies. All application
-- reads and writes go through FastAPI, which verifies JWT ownership.
alter table public.projects            enable row level security;
alter table public.datasets            enable row level security;
alter table public.dataset_versions    enable row level security;
alter table public.runs                enable row level security;
alter table public.cleaning_operations enable row level security;
alter table public.analysis_results   enable row level security;
alter table public.dashboards          enable row level security;
alter table public.agent_events        enable row level security;
alter table public.exports             enable row level security;

-- Private storage buckets. If a bucket already exists, force it to remain
-- private instead of silently preserving an unsafe public setting.
insert into storage.buckets (id, name, public)
values
  ('raw-uploads', 'raw-uploads', false),
  ('cleaned-data', 'cleaned-data', false),
  ('exports', 'exports', false)
on conflict (id) do update
  set name = excluded.name,
      public = false;
