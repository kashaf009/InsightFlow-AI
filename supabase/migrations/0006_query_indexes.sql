-- InsightFlow AI: indexes for the owner-scoped list/read paths.
--
-- These cover the exact filter + sort shapes used by the API repositories so
-- Postgres can satisfy "newest first" pages from an index instead of sorting
-- the full owner/project slice:
--   * conversations list  -> project_id + updated_at desc
--   * dashboards list     -> project_id + updated_at desc
--   * reports list        -> (project_id, owner_id) / owner_id + updated_at desc
--   * uploads panels      -> conversation/project + owner_id + created_at
--   * active task lookup  -> conversation_id + created_at desc

create index if not exists idx_conversations_project_updated
  on public.conversations(project_id, updated_at desc, id);

create index if not exists idx_dashboards_project_updated
  on public.dashboards(project_id, updated_at desc, id);

create index if not exists idx_reports_project_owner_updated
  on public.reports(project_id, owner_id, updated_at desc, id);

create index if not exists idx_reports_owner_updated
  on public.reports(owner_id, updated_at desc, id);

create index if not exists idx_uploads_conversation_owner_created
  on public.uploads(conversation_id, owner_id, created_at, id);

create index if not exists idx_uploads_project_owner_created
  on public.uploads(project_id, owner_id, created_at desc, id);

create index if not exists idx_agent_tasks_conversation_created
  on public.agent_tasks(conversation_id, created_at desc);
