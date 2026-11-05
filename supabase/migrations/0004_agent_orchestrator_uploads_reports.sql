-- InsightFlow AI Phase 10: unified agent orchestration, uploads, checkpoints, reports.

-- Uploaded files are first-class records so a refresh never loses a document.
create table if not exists public.uploads (
  id               uuid primary key default gen_random_uuid(),
  owner_id         uuid not null,
  project_id       uuid not null references public.projects(id) on delete cascade,
  conversation_id  uuid references public.conversations(id) on delete cascade,
  message_id       uuid references public.messages(id) on delete set null,
  dataset_id       uuid references public.datasets(id) on delete set null,
  original_filename text not null,
  content_type     text,
  size_bytes       integer check (size_bytes is null or size_bytes >= 0),
  storage_path     text,
  status           text not null default 'stored'
                   check (status in ('stored', 'processing', 'ready', 'failed')),
  error_code       text,
  metadata_json    jsonb not null default '{}'::jsonb,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);

create index if not exists idx_uploads_conversation_id
  on public.uploads(conversation_id, created_at);
create index if not exists idx_uploads_project_id on public.uploads(project_id);
create index if not exists idx_uploads_owner_id on public.uploads(owner_id);

-- Persisted reports are independent of the dashboard they were built from.
create table if not exists public.reports (
  id                  uuid primary key default gen_random_uuid(),
  owner_id            uuid not null,
  project_id          uuid not null references public.projects(id) on delete cascade,
  dataset_id          uuid not null references public.datasets(id) on delete cascade,
  conversation_id     uuid references public.conversations(id) on delete set null,
  analysis_run_id     uuid references public.runs(id) on delete set null,
  dashboard_id        uuid references public.dashboards(id) on delete set null,
  title               text not null check (char_length(title) between 1 and 160),
  content_json        jsonb not null,
  export_storage_path text,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

create index if not exists idx_reports_project_id on public.reports(project_id, created_at desc);
create index if not exists idx_reports_owner_id on public.reports(owner_id);
create index if not exists idx_reports_conversation_id on public.reports(conversation_id);

-- Checkpoint columns let a task resume after a restart without repeating work.
alter table public.agent_tasks
  add column if not exists step_index integer not null default 0;
alter table public.agent_tasks
  add column if not exists completed_steps jsonb not null default '[]'::jsonb;
alter table public.agent_tasks
  add column if not exists attempts integer not null default 0;
alter table public.agent_tasks
  add column if not exists lease_expires_at timestamptz;
alter table public.agent_tasks
  add column if not exists dataset_id uuid references public.datasets(id) on delete set null;
alter table public.agent_tasks
  add column if not exists analysis_run_id uuid references public.runs(id) on delete set null;
alter table public.agent_tasks
  add column if not exists dashboard_id uuid references public.dashboards(id) on delete set null;
alter table public.agent_tasks
  add column if not exists report_id uuid references public.reports(id) on delete set null;

create index if not exists idx_agent_tasks_lease on public.agent_tasks(status, lease_expires_at);

-- Artifacts stay linked to the conversation that produced them.
alter table public.dashboards
  add column if not exists conversation_id uuid references public.conversations(id) on delete set null;
alter table public.dashboards
  add column if not exists analysis_run_id uuid references public.runs(id) on delete set null;

create index if not exists idx_dashboards_conversation_id on public.dashboards(conversation_id);

-- Memory rows may belong to a conversation and keep a portable embedding payload.
alter table public.agent_memories
  add column if not exists conversation_id uuid references public.conversations(id) on delete cascade;
alter table public.agent_memories
  add column if not exists embedding_json jsonb;

create index if not exists idx_agent_memories_conversation_id
  on public.agent_memories(conversation_id);

alter table public.uploads enable row level security;
alter table public.reports enable row level security;
