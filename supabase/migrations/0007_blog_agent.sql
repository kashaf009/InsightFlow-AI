-- InsightFlow AI: blog generation agent.
--
-- Blog sessions reuse conversations/messages/tasks/thoughts/memory, but are
-- separated from the analysis workspace with conversations.surface. Article
-- output, sources, and generated images get their own tables so a blog can be
-- versioned without duplicating chat infrastructure.

-- Keep blog drafts out of the analysis sidebar.
alter table public.conversations
  add column if not exists surface text not null default 'chat';

alter table public.conversations
  drop constraint if exists conversations_surface_check;
alter table public.conversations
  add constraint conversations_surface_check
  check (surface in ('chat', 'blog'));

create index if not exists idx_conversations_surface_updated
  on public.conversations(surface, updated_at desc, id);

-- The blog pipeline is a first-class durable task.
alter table public.agent_tasks
  drop constraint if exists agent_tasks_task_type_check;
alter table public.agent_tasks
  add constraint agent_tasks_task_type_check
  check (task_type in (
    'upload_process',
    'clean_validate',
    'analyze',
    'create_dashboard',
    'create_report',
    'blog_generate',
    'blog_revise'
  ));

create table if not exists public.blog_documents (
  id                   uuid primary key default gen_random_uuid(),
  owner_id             uuid not null,
  project_id           uuid not null references public.projects(id) on delete cascade,
  conversation_id      uuid not null references public.conversations(id) on delete cascade,
  task_id              uuid references public.agent_tasks(id) on delete set null,
  version              integer not null default 1 check (version >= 1),
  supersedes_id        uuid references public.blog_documents(id) on delete set null,
  status               text not null default 'draft'
                       check (status in ('draft', 'generating', 'ready', 'failed')),
  title                text not null default '',
  slug                 text not null default '',
  mode                 text not null default 'direct' check (mode in ('research', 'direct')),
  audience             text not null default '',
  tone                 text not null default '',
  language             text not null default 'en',
  target_word_count    integer not null default 1200
                       check (target_word_count between 100 and 20000),
  word_count           integer,
  reading_time_minutes integer,
  brief_json           jsonb not null default '{}'::jsonb,
  plan_json            jsonb not null default '{}'::jsonb,
  research_json        jsonb,
  outline_json         jsonb not null default '[]'::jsonb,
  seo_json             jsonb not null default '{}'::jsonb,
  quality_json         jsonb,
  content_markdown     text,
  content_html         text,
  cover_image_id       uuid,
  pdf_storage_path     text,
  pdf_version          integer not null default 1,
  warnings_json        jsonb not null default '[]'::jsonb,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now(),
  unique (conversation_id, version)
);

create index if not exists idx_blog_documents_owner_updated
  on public.blog_documents(owner_id, updated_at desc, id);
create index if not exists idx_blog_documents_project_updated
  on public.blog_documents(project_id, updated_at desc, id);
create index if not exists idx_blog_documents_conversation_version
  on public.blog_documents(conversation_id, version desc);
create index if not exists idx_blog_documents_task_id
  on public.blog_documents(task_id);

-- A published slug is unique inside one project; drafts may share a slug.
create unique index if not exists uq_blog_documents_project_slug_ready
  on public.blog_documents(project_id, slug)
  where status = 'ready' and slug <> '';

create table if not exists public.blog_sources (
  id               uuid primary key default gen_random_uuid(),
  blog_id          uuid not null references public.blog_documents(id) on delete cascade,
  source_key       text not null,
  url              text not null,
  title            text not null default '',
  domain           text not null default '',
  snippet          text not null default '',
  published_at     date,
  credibility      text not null default 'medium'
                   check (credibility in ('high', 'medium', 'low')),
  score            real not null default 0,
  used_in_sections jsonb not null default '[]'::jsonb,
  accessed_at      timestamptz not null default now(),
  created_at       timestamptz not null default now(),
  unique (blog_id, source_key)
);

create index if not exists idx_blog_sources_blog_id
  on public.blog_sources(blog_id, source_key);

create table if not exists public.blog_images (
  id              uuid primary key default gen_random_uuid(),
  blog_id         uuid not null references public.blog_documents(id) on delete cascade,
  owner_id        uuid not null,
  role            text not null default 'inline' check (role in ('cover', 'inline')),
  section_id      text,
  anchor          text,
  prompt          text not null,
  negative_prompt text,
  alt_text        text not null default '',
  caption         text not null default '',
  provider        text not null default 'euri',
  model           text not null default 'euri-image-fast',
  size            text not null default '1024x1024',
  storage_path    text,
  width           integer,
  height          integer,
  bytes           integer,
  status          text not null default 'ready' check (status in ('ready', 'failed')),
  error_code      text,
  created_at      timestamptz not null default now()
);

create index if not exists idx_blog_images_blog_id
  on public.blog_images(blog_id, created_at);
create index if not exists idx_blog_images_owner_id
  on public.blog_images(owner_id);

-- The cover points at an image owned by the same document. Added after both
-- tables exist to avoid a circular creation order.
alter table public.blog_documents
  drop constraint if exists blog_documents_cover_image_id_fkey;
alter table public.blog_documents
  add constraint blog_documents_cover_image_id_fkey
  foreign key (cover_image_id) references public.blog_images(id) on delete set null;

-- Private media bucket for generated images and rendered PDFs.
insert into storage.buckets (id, name, public)
values ('blog-media', 'blog-media', false)
on conflict (id) do update
  set name = excluded.name,
      public = false;

alter table public.blog_documents enable row level security;
alter table public.blog_sources enable row level security;
alter table public.blog_images enable row level security;
