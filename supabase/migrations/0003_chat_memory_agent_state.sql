-- InsightFlow AI Phase Chat: conversations, messages, agent memory and state persistence.

create table if not exists public.conversations (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.projects(id) on delete cascade,
  owner_id uuid not null,
  title text,
  status text not null default 'active' check (status in ('active', 'completed', 'archived')),
  metadata_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_conversations_project_id on public.conversations(project_id);
create index if not exists idx_conversations_owner_id on public.conversations(owner_id);
create index if not exists idx_conversations_updated_at on public.conversations(updated_at desc);

create table if not exists public.messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  role text not null check (role in ('user', 'assistant', 'system')),
  content text not null,
  content_type text not null default 'text' check (content_type in ('text', 'thought', 'tool_call', 'tool_result', 'file')),
  metadata_json jsonb not null default '{}'::jsonb,
  token_count integer,
  created_at timestamptz not null default now()
);

create index if not exists idx_messages_conversation_id on public.messages(conversation_id, created_at);

create table if not exists public.agent_tasks (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  project_id uuid not null references public.projects(id) on delete cascade,
  owner_id uuid not null,
  task_type text not null check (task_type in ('upload_process', 'clean_validate', 'analyze', 'create_dashboard', 'create_report')),
  status text not null default 'pending' check (status in ('pending', 'running', 'waiting_human', 'completed', 'failed', 'cancelled')),
  progress_percent integer not null default 0 check (progress_percent between 0 and 100),
  current_step text,
  state_json jsonb not null default '{}'::jsonb,
  result_json jsonb,
  error_json jsonb,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_agent_tasks_conversation_id on public.agent_tasks(conversation_id);
create index if not exists idx_agent_tasks_status on public.agent_tasks(status);
create index if not exists idx_agent_tasks_owner_id on public.agent_tasks(owner_id);

create table if not exists public.agent_thoughts (
  id uuid primary key default gen_random_uuid(),
  task_id uuid not null references public.agent_tasks(id) on delete cascade,
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  thought_type text not null check (thought_type in ('thought', 'action', 'tool_call', 'observation', 'summary')),
  content text not null,
  metadata_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists idx_agent_thoughts_task_id on public.agent_thoughts(task_id, created_at);
create index if not exists idx_agent_thoughts_conversation_id on public.agent_thoughts(conversation_id, created_at);

create table if not exists public.agent_memories (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null,
  project_id uuid references public.projects(id) on delete cascade,
  memory_type text not null check (memory_type in ('short_term', 'long_term', 'preference', 'insight', 'pattern')),
  content text not null,
  importance_score real not null default 0.5 check (importance_score between 0 and 1),
  access_count integer not null default 0,
  last_accessed_at timestamptz,
  metadata_json jsonb not null default '{}'::jsonb,
  expires_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_agent_memories_owner_id on public.agent_memories(owner_id);
create index if not exists idx_agent_memories_project_id on public.agent_memories(project_id);
create index if not exists idx_agent_memories_type on public.agent_memories(memory_type);
create index if not exists idx_agent_memories_importance on public.agent_memories(importance_score desc);

alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.agent_tasks enable row level security;
alter table public.agent_thoughts enable row level security;
alter table public.agent_memories enable row level security;
