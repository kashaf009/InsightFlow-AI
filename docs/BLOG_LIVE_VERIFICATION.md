# Blog live verification runbook

This covers the environment-dependent steps that automated tests cannot do:
applying the blog schema, creating the private media bucket, checking the list
query plans against live Postgres, and running the end-to-end acceptance flow.

Nothing here commits credentials. Use your Supabase project's SQL editor or a
`psql` session whose connection string comes from an environment variable (for
example `$SUPABASE_DB_URL`). Never paste a database password or service-role
key into a tracked file.

## Recovery invariant

Analysis and blog runs share `agent_tasks`. Startup recovery must filter by
`task_type`; `ANALYSIS_TASK_TYPES` belongs to the analysis orchestrator and
`BLOG_TASK_TYPES` belongs to the blog graph. If a blog conversation ever shows
`NO_FILE` / “There is no file to analyze”, it means the wrong worker recovered a
blog task, not that the user forgot an upload. Before browser QA, run the
offline dry run:

```bash
python3 scripts/repair_blog_recovery.py
```

It prints only task/conversation IDs. Use `python3 scripts/repair_blog_recovery.py
--apply` with the backend stopped to repair damaged rows; the exact misleading
message is kept unless `--remove-error-messages` is also passed. The full
invariant is documented in `docs/SETUP_ENV_AND_DATABASE.md` §9.1.

## 1. Apply the migration

The migration is idempotent (`if not exists`), but **never edit an
already-applied migration**; put later changes in a new numbered file.

SQL editor: paste the contents of `supabase/migrations/0007_blog_agent.sql`
and run it. From a shell with the database URL in the environment:

```bash
psql "$SUPABASE_DB_URL" -v ON_ERROR_STOP=1 \
  -f supabase/migrations/0007_blog_agent.sql
```

Confirm the earlier migrations (`0001`–`0006`) were applied first; `0007`
adds `conversations.surface` and the three blog tables referenced by those
indexes. The static check still passes locally:

```bash
make check-migrations
```

## 2. Create the private bucket

Run in the SQL editor (or the same `psql` session). Do **not** add public
storage policies; the browser only receives short-lived HMAC capability links.

```sql
insert into storage.buckets (id, name, public)
values ('blog-media', 'blog-media', false)
on conflict (id) do nothing;

select id, public from storage.buckets where id = 'blog-media';
-- expected: blog-media | f
```

## 3. Verify the schema

```sql
select tablename, rowsecurity
from pg_tables
where schemaname = 'public'
  and tablename in ('conversations', 'blog_documents', 'blog_sources', 'blog_images')
order by tablename;
-- rowsecurity must be true for all four rows.

select indexname
from pg_indexes
where schemaname = 'public'
  and indexname in (
    'idx_conversations_surface_updated',
    'idx_blog_documents_owner_updated',
    'idx_blog_documents_project_updated',
    'idx_blog_documents_conversation_version',
    'idx_blog_documents_task_id',
    'idx_blog_sources_blog_id',
    'idx_blog_images_blog_id',
    'idx_blog_images_owner_id'
  )
order by indexname;
-- expect all eight rows.

select column_name, column_default
from information_schema.columns
where table_schema = 'public'
  and table_name = 'conversations'
  and column_name = 'surface';
-- expected: surface | 'chat'::text
```

## 4. Gather real IDs for the query plans

Run one acceptance article first (section 6) so the tables have rows; plans on
empty tables can legitimately choose sequential scans. Then fetch real IDs and
paste them into the `EXPLAIN` statements below. These are not secrets.

```sql
select id as conversation_id, project_id, owner_id
from public.conversations
where surface = 'blog'
order by updated_at desc
limit 1;

select id as document_id, conversation_id, owner_id
from public.blog_documents
order by updated_at desc
limit 1;
```

Refresh planner statistics after data is loaded:

```sql
analyze public.conversations;
analyze public.blog_documents;
analyze public.blog_sources;
analyze public.blog_images;
```

## 5. EXPLAIN the list queries

Replace `PROJECT_UUID`, `OWNER_UUID`, `CONVERSATION_UUID`, and `BLOG_ID` with
the IDs from section 4. Each statement mirrors the exact filter and sort used
by the repository methods; the app does not add a `LIMIT` to these list reads.

```sql
-- ConversationRepository.list_for_owner(..., surface="blog")
explain (analyze, buffers)
select id, title, status, updated_at
from public.conversations
where project_id = 'PROJECT_UUID'
  and owner_id = 'OWNER_UUID'
  and surface = 'blog'
order by updated_at desc, id;
-- expect: Index Scan using idx_conversations_project_updated
--         or idx_conversations_surface_updated (no Sort on the full table).

-- BlogDocumentRepository.list_for_conversation
explain (analyze, buffers)
select id, version, status, word_count
from public.blog_documents
where conversation_id = 'CONVERSATION_UUID'
  and owner_id = 'OWNER_UUID'
order by version desc, id;
-- expect: Index Scan using idx_blog_documents_conversation_version.

-- BlogDocumentRepository.list_for_owner
explain (analyze, buffers)
select id, version, status, updated_at
from public.blog_documents
where owner_id = 'OWNER_UUID'
order by updated_at desc, id;
-- expect: Index Scan using idx_blog_documents_owner_updated.

-- The active-task and document lookups also read by project/task.
explain (analyze, buffers)
select id, status, updated_at
from public.blog_documents
where project_id = 'PROJECT_UUID'
  and owner_id = 'OWNER_UUID'
order by updated_at desc, id;
-- expect: Index Scan using idx_blog_documents_project_updated.

-- BlogSourceRepository.list_for_blog
explain (analyze, buffers)
select id, source_key, score
from public.blog_sources
where blog_id = 'BLOG_ID'
order by source_key;
-- expect: Index Scan using idx_blog_sources_blog_id.

-- BlogImageRepository.list_for_blog
explain (analyze, buffers)
select id, role, status, created_at
from public.blog_images
where blog_id = 'BLOG_ID'
order by created_at, id;
-- expect: Index Scan using idx_blog_images_blog_id.
```

Record the plans. A sequential scan is acceptable only while a table is small;
on a populated table it means the corresponding index is missing, not used by
the planner, or the statistics are stale (`analyze` again and re-check).

## 6. Run the acceptance flow

Start the backend with `make run-stable` (no `--reload`) — a reload
mid-generation cancels the task and presents as a network error. The script
documents all environment variables and never prints the token or signed media
URLs.

```bash
BLOG_ACCESS_TOKEN=... BLOG_PROJECT_ID=... \
  python3 scripts/blog_acceptance.py --yes
```

It exercises the real router, Tavily research, section writing, image
generation, preview, PDF export, revision lineage, state restore, and deletion
of rows and capability links. A passing run deletes its own session; a failing
run keeps it and prints the session ID for inspection.

## 7. Browser QA

After the acceptance run (or with `BLOG_ACCEPTANCE_KEEP=1`), sign in and open
`/blog`:

- The shell is blog-only: no Chat / Dashboards / Reports navigation.
- The sidebar lists the session; the activity trace shows research, writing,
  QA, SEO, images, and finalization.
- Preview renders headings, links, sources, and images; images load through
  their short-lived capability links.
- The version picker shows both versions; selecting v1 disables Revise and
  Regenerate, and PDF export follows the viewed version.
- Reload restores session, trace, document, and preview without a `401` or a
  `NETWORK_ERROR`.
- Deleting the session removes it from the sidebar and leaves no broken media.

## 8. Evidence to capture

- Saved `EXPLAIN` output for the six queries above.
- Acceptance script output (it contains no credentials or signed URLs).
- Sanitized backend logs with request IDs for one generation and one revision.
- Screenshots of `/blog` preview, version picker, and deleted-session state.
