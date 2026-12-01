# Setup Guide: Environment Variables and Database

Covers the local environment and Supabase migrations through Phase 2.3.
Supabase's dashboard labels and key names change from time to time, so if a
name below differs from what you see, follow the dashboard and keep the same
purpose.

---

## 1. Rules before you start

1. Real secrets live only in untracked files (`.env`, `.env.local`) or your host's secret manager.
2. Commit only `.env.example` files containing variable names with placeholder values.
3. Anything prefixed `NEXT_PUBLIC_` is shipped to the browser. Never put a secret there.
4. The service-role / secret key and database password are server-only.

`.gitignore` must contain:

```
.env
.env.*
!.env.example
frontend/.env.local
backend/.env
.venv/
node_modules/
```

---

## 2. Create the Supabase project

1. Sign in at supabase.com and create a new project. Choose the region closest to your backend host.
2. Set a strong database password and store it in your password manager.
3. When it finishes provisioning, collect these from Project Settings:
   - **Project URL** (API settings)
   - **Anon / publishable key** (safe for the browser, protected by RLS)
   - **Service-role / secret key** (server only)
   - **Database connection strings** (Connect panel): direct, session pooler, transaction pooler
   - **JWT settings**: either a JWT secret (older projects) or JWKS signing keys (newer projects)
4. Auth settings: enable Email provider. For early development you may disable "confirm email"; turn it back on before launch.

---

## 3. Environment files

### 3.1 `backend/.env.example`

```
# --- App ---
APP_ENV=development
APP_VERSION=0.1.0
LOG_LEVEL=INFO
CORS_ALLOWED_ORIGINS=http://localhost:3000

# --- Supabase ---
SUPABASE_URL=https://YOUR-PROJECT-REF.supabase.co
SUPABASE_SERVICE_ROLE_KEY=replace-me
# Use ONE of the next two, depending on your project's JWT signing setup:
SUPABASE_JWKS_URL=https://YOUR-PROJECT-REF.supabase.co/auth/v1/.well-known/jwks.json
SUPABASE_JWT_SECRET=
SUPABASE_JWT_AUDIENCE=authenticated

# --- Database (pooler connection) ---
DATABASE_URL=postgresql+psycopg://postgres.YOUR-PROJECT-REF:YOUR-PASSWORD@aws-0-REGION.pooler.supabase.com:5432/postgres

# --- Storage ---
STORAGE_BUCKET_RAW=raw-uploads
STORAGE_BUCKET_CLEANED=cleaned-data
STORAGE_BUCKET_EXPORTS=exports
SIGNED_URL_TTL_SECONDS=300

# --- Limits ---
MAX_UPLOAD_MB=50
MAX_ROWS=200000
MAX_UNCOMPRESSED_XLSX_MB=200
PROCESSING_TIMEOUT_SECONDS=120

# --- LLM / agent ---
# Provider profile: groq, euri, or ollama (local default, no key).
LLM_PROVIDER=ollama
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
GROQ_BASE_URL=https://api.groq.com/openai/v1
EURI_API_KEY=
EURI_BASE_URL=https://api.euron.one/api/v1/euri
EURI_MODEL=gpt-4.1
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=llama3.1:latest
AGENT_MAX_TOOL_CALLS=8
AGENT_TIMEOUT_SECONDS=60
AGENT_MAX_OUTPUT_TOKENS=2000
AGENT_MAX_RUN_TOKENS=20000
AGENT_MAX_RETRIES=2
```

Copy it and fill it in: `cp backend/.env.example backend/.env`.

### 3.2 `frontend/.env.example`

```
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_SUPABASE_URL=https://YOUR-PROJECT-REF.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=replace-me
```

Copy it: `cp frontend/.env.example frontend/.env.local`.

### 3.3 Notes on specific variables

- **`DATABASE_URL`**
  - Use the **session pooler** (port 5432 on the pooler host) for a long-running backend. It also works on IPv4 networks.
  - The direct connection can be IPv6 only; some hosts cannot reach it.
  - If you use the **transaction pooler** (port 6543, typical for serverless), prepared statements are not supported. With SQLAlchemy and psycopg set `prepare_threshold=None` in connect args; with asyncpg set `statement_cache_size=0`.
  - Use the `postgresql+psycopg://` scheme for SQLAlchemy with psycopg 3.
  - URL-encode special characters in the password (`@` becomes `%40`).
- **JWT verification.** Use `SUPABASE_JWKS_URL` if your project uses asymmetric signing keys (verify with RS256 or ES256). Use `SUPABASE_JWT_SECRET` (HS256) on older projects. Always check signature, expiry and audience.
- **`SUPABASE_SERVICE_ROLE_KEY`** bypasses RLS. Backend only. If it ever leaks, rotate it in the dashboard immediately.
- **`CORS_ALLOWED_ORIGINS`** must list exact origins (comma-separated), never `*` in production.
  - In development (`APP_ENV=development|dev|local`) the backend also accepts any loopback port and private-network IPv4 origins, so a phone or second laptop can use the app over the LAN without editing this list.
  - When the frontend is opened from a non-loopback host, it reuses that hostname for `NEXT_PUBLIC_API_BASE_URL` (for example `http://10.69.162.151:8000/api/v1`), so the same env value works locally and over the LAN.
- **Blog media links.** `BLOG_MEDIA_SIGNING_SECRET` signs private image capability URLs and falls back to `EXPORT_SIGNING_SECRET`. Set `PUBLIC_API_BASE_URL` only when the browser reaches the API from a different origin; otherwise the frontend resolves signed relative media paths against its configured API base.

### 3.4 Loading config safely (backend)

Use `pydantic-settings` so a missing variable fails at startup instead of at runtime:

```python
# backend/app/core/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    cors_allowed_origins: str = "http://localhost:3000"
    supabase_url: str
    supabase_service_role_key: str
    supabase_jwks_url: str | None = None
    supabase_jwt_secret: str | None = None
    supabase_jwt_audience: str = "authenticated"
    database_url: str
    max_upload_mb: int = 50
    max_rows: int = 200_000
    anthropic_api_key: str | None = None  # required from Phase 7

settings = Settings()
```

Never log the settings object.

---

## 4. Database setup with migrations

Use the Supabase CLI so the schema is versioned in Git.

### 4.1 Install and initialise

```bash
# install the CLI (npm example; other methods are in Supabase docs)
npm install -g supabase     # or: npx supabase ...

cd your-repo
supabase init               # creates supabase/config.toml and supabase/migrations/
supabase login
supabase link --project-ref YOUR-PROJECT-REF
```

Optional local stack (needs Docker): `supabase start` runs Postgres, Auth and Storage locally, which is ideal for tests.

### 4.2 Create the first migration

```bash
supabase migration new initial_schema
```

Paste the SQL below into the generated file in `supabase/migrations/`.

The repository already contains the reviewed migrations
`0001_initial_schema.sql` and `0002_phase_2_3_ingestion_runs.sql`. Apply them
in filename order with the Supabase migration workflow. The second migration
adds `dataset_versions.parquet_storage_path` and permits the `ingestion` run
type; it does not alter or replace raw storage references.

```sql
-- 0001_initial_schema.sql

create extension if not exists pgcrypto;  -- gen_random_uuid()

-- Projects ------------------------------------------------------------
create table public.projects (
  id          uuid primary key default gen_random_uuid(),
  owner_id    uuid not null references auth.users(id) on delete cascade,
  name        text not null check (char_length(name) between 1 and 120),
  created_at  timestamptz not null default now()
);
create index projects_owner_idx on public.projects(owner_id);

-- Datasets ------------------------------------------------------------
create table public.datasets (
  id                     uuid primary key default gen_random_uuid(),
  project_id             uuid not null references public.projects(id) on delete cascade,
  name                   text not null,
  source_filename        text not null,
  original_storage_path  text not null,
  row_count              integer,
  column_count           integer,
  schema_json            jsonb,
  column_mapping         jsonb,
  created_at             timestamptz not null default now()
);
create index datasets_project_idx on public.datasets(project_id);

-- Dataset versions (raw = v1, each cleaning run adds a version) ----------
create table public.dataset_versions (
  id                 uuid primary key default gen_random_uuid(),
  dataset_id         uuid not null references public.datasets(id) on delete cascade,
  version            integer not null check (version >= 1),
  kind               text not null check (kind in ('raw', 'cleaned')),
  storage_path       text not null,
  parent_version_id  uuid references public.dataset_versions(id),
  cleaning_run_id    uuid,  -- FK added below
  row_count          integer,
  created_at         timestamptz not null default now(),
  unique (dataset_id, version)
);
create index dataset_versions_dataset_idx on public.dataset_versions(dataset_id);

-- Runs (processing, cleaning and analysis share one table) -------------
create table public.runs (
  id                  uuid primary key default gen_random_uuid(),
  project_id          uuid not null references public.projects(id) on delete cascade,
  dataset_id          uuid references public.datasets(id) on delete cascade,
  dataset_version_id  uuid references public.dataset_versions(id),
  run_type            text not null check (run_type in ('profiling', 'cleaning', 'analysis')),
  status              text not null default 'queued'
                      check (status in ('queued', 'running', 'needs_input',
                                        'succeeded', 'failed', 'interrupted')),
  request_text        text,
  plan_json           jsonb,
  summary_json        jsonb,
  error_code          text,
  started_at          timestamptz,
  finished_at         timestamptz,
  created_at          timestamptz not null default now()
);
create index runs_project_idx on public.runs(project_id, created_at desc);
create index runs_dataset_idx on public.runs(dataset_id);

alter table public.dataset_versions
  add constraint dataset_versions_cleaning_run_fk
  foreign key (cleaning_run_id) references public.runs(id);

-- Cleaning audit log ----------------------------------------------------
create table public.cleaning_operations (
  id              uuid primary key default gen_random_uuid(),
  run_id          uuid not null references public.runs(id) on delete cascade,
  operation_type  text not null,
  parameters_json jsonb not null default '{}'::jsonb,
  affected_rows   integer,
  affected_cells  integer,
  approved_by     uuid references auth.users(id),
  created_at      timestamptz not null default now()
);
create index cleaning_ops_run_idx on public.cleaning_operations(run_id);

-- Analysis results ------------------------------------------------------
create table public.analysis_results (
  id            uuid primary key default gen_random_uuid(),
  run_id        uuid references public.runs(id) on delete cascade,
  dataset_id    uuid not null references public.datasets(id) on delete cascade,
  result_type   text not null,
  payload_json  jsonb not null,
  created_at    timestamptz not null default now()
);
create index analysis_results_run_idx on public.analysis_results(run_id);
create index analysis_results_dataset_idx on public.analysis_results(dataset_id);

-- Dashboards ------------------------------------------------------------
create table public.dashboards (
  id          uuid primary key default gen_random_uuid(),
  project_id  uuid not null references public.projects(id) on delete cascade,
  dataset_id  uuid not null references public.datasets(id) on delete cascade,
  title       text not null,
  spec_json   jsonb not null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index dashboards_project_idx on public.dashboards(project_id);

-- Agent events ----------------------------------------------------------
create table public.agent_events (
  id          uuid primary key default gen_random_uuid(),
  run_id      uuid not null references public.runs(id) on delete cascade,
  request_id  text,
  step_name   text not null,
  status      text not null,
  event_json  jsonb,
  created_at  timestamptz not null default now()
);
create index agent_events_run_idx on public.agent_events(run_id, created_at);

-- Exports ---------------------------------------------------------------
create table public.exports (
  id            uuid primary key default gen_random_uuid(),
  project_id    uuid not null references public.projects(id) on delete cascade,
  run_id        uuid references public.runs(id) on delete set null,
  storage_path  text not null,
  expires_at    timestamptz,
  created_at    timestamptz not null default now()
);
create index exports_project_idx on public.exports(project_id);

-- Row Level Security: deny by default ------------------------------------
-- FastAPI connects with a privileged role and enforces ownership itself.
-- RLS stays enabled with no browser policies as defense in depth.
alter table public.projects            enable row level security;
alter table public.datasets            enable row level security;
alter table public.dataset_versions    enable row level security;
alter table public.runs                enable row level security;
alter table public.cleaning_operations enable row level security;
alter table public.analysis_results    enable row level security;
alter table public.dashboards          enable row level security;
alter table public.agent_events        enable row level security;
alter table public.exports             enable row level security;
```

Because there are no policies, the anon and authenticated roles cannot read these tables directly. If you later let the browser read a table, add an explicit policy, for example:

```sql
create policy "owner can read own projects"
  on public.projects for select
  to authenticated
  using (owner_id = (select auth.uid()));
```

### 4.3 Apply the migration

```bash
supabase db push        # applies pending migrations to the linked remote project
```

For local: `supabase db reset` rebuilds the local database from all migrations.

For every later schema change, create a new migration (`supabase migration new add_something`). Never edit a migration that has already been applied.

---

## 5. Storage buckets

Create three **private** buckets: `raw-uploads`, `cleaned-data`, `exports`. In the dashboard under Storage, or via SQL in a migration:

```sql
insert into storage.buckets (id, name, public)
values ('raw-uploads', 'raw-uploads', false),
       ('cleaned-data', 'cleaned-data', false),
       ('exports', 'exports', false)
on conflict (id) do nothing;
```

Conventions:
- Path layout: `{project_id}/{dataset_id}/v{version}/{filename}`.
- The backend uploads with the service-role key and hands the browser only short-lived signed URLs (`SIGNED_URL_TTL_SECONDS`).
- Do not add public policies to these buckets.

---

## 6. Verify the setup

Run these checks in order.

1. **Config loads:** start the backend; it should fail loudly if a required variable is missing.
   ```bash
   cd backend && uvicorn app.main:app --reload --port 8000
   curl http://localhost:8000/api/v1/health
   ```
2. **Database reachable:** add a readiness check that runs `select 1` using `DATABASE_URL`, or test with `psql "$DATABASE_URL" -c "select 1"`.
3. **Tables exist:** in the Supabase SQL editor run
   ```sql
   select table_name from information_schema.tables
   where table_schema = 'public' order by 1;
   ```
4. **RLS is on everywhere:**
   ```sql
   select tablename, rowsecurity from pg_tables where schemaname = 'public';
   ```
   Every row should show `true`.
5. **Auth round trip:** sign up in the frontend, copy the session token, and call a protected route with `Authorization: Bearer <token>`. A missing or tampered token must return 401.
6. **Isolation test:** create two users; confirm user B receives 404 or 403 for user A's project (automated test).
7. **Storage:** upload a small file through the backend, confirm it appears in the private bucket, and confirm a direct public URL fails.

---

## 7. Common problems

| Symptom | Likely cause and fix |
|---|---|
| `could not translate host name` or timeouts on the direct DB URL | Your network has no IPv6. Use the session pooler URL. |
| `prepared statement ... already exists` | Transaction pooler with prepared statements. Disable them (section 3.3) or use the session pooler. |
| `password authentication failed` | Wrong password, or special characters not URL-encoded. The pooler username is `postgres.PROJECT-REF`, not just `postgres`. |
| Browser CORS error | `CORS_ALLOWED_ORIGINS` lacks the exact frontend origin (scheme, host, port). Development builds also accept loopback/private-LAN origins automatically; if you changed `APP_ENV` to production locally, add the origin explicitly. Run `make check-local-api` to test the exact preflight. |
| `Could not reach the InsightFlow API` on first load | The API was still starting, or a `--reload` watcher restarted it mid-request. Reads retry automatically (250 ms, 750 ms) and the error panel has **Try again**. Start the backend before the frontend; for browser QA use `make run-stable`, then `make run-frontend`. If `curl` works but the browser fails, run `make check-local-api`. |
| 401 on valid sign-in | JWT audience, algorithm or key mismatch (JWKS vs HS256 secret). |
| Upload says the data service is not ready | Apply all migrations, including `0002_phase_2_3_ingestion_runs.sql`, then restart the backend. The upload schema must include `dataset_versions.parquet_storage_path` and allow `runs.run_type = 'ingestion'`. |
| Browser can read nothing from tables | Expected. RLS has no policies; data goes through FastAPI. |
| Env change ignored in Next.js | Restart `next dev`; `NEXT_PUBLIC_` values are inlined at build time. |
| `I couldn't complete the request. There is no file to analyze...` appears in a **blog** chat | A stale startup recovery run handed a blog task to the analysis pipeline. This is a recovery bug, not an upload mistake. See §9.1. |

---

## 8. Production checklist

- Separate Supabase projects for development and production, with different keys.
- Set variables in the host's secret manager, not in files.
- Confirm no secret appears in the frontend bundle (search the build output for the service-role key).
- Turn email confirmation back on.
- Enable database backups appropriate to your plan and document the restore steps.
- Rotate keys if any were ever pasted into chat, logs or a commit.

---

## 9. Blog agent setup

The blog workspace needs one more migration, one private bucket, and a few
server-side keys. All values belong in `backend/.env`; the frontend needs no new
variables.

1. Apply migration `0007_blog_agent.sql`. It adds `blog_documents`,
   `blog_sources`, `blog_images`, the `conversations.surface` discriminator, and
   the list-query indexes (`owner`/`updated_at`, `project`/`updated_at`,
   `conversation`/`version`, `task_id`, image and source foreign keys). Never
   edit an already-applied migration; create a new one for later changes.
2. Add a fourth **private** bucket, `blog-media`, alongside the three existing
   buckets:

   ```sql
   insert into storage.buckets (id, name, public)
   values ('blog-media', 'blog-media', false)
   on conflict (id) do nothing;
   ```

   Generated images and cached PDFs are written there with the service-role
   key. The browser only receives HMAC-signed capability links; set
   `BLOG_MEDIA_SIGNING_SECRET`, or let it fall back to
   `EXPORT_SIGNING_SECRET`. Do not add public policies.
3. In `backend/.env`, set `BLOG_ENABLED=true`, `EURI_API_KEY` (plus
   `EURI_BASE_URL` if you are not using the default), `TEXT_MODEL` and
   `IMAGE_MODEL`. Add `TAVILY_API_KEY` for research-backed briefs. The full
   budget, cache, and rate-limit block is documented in
   `backend/.env.example`; the defaults are safe for local use.
4. Restart the backend. Stale task recovery runs on startup, and expired or
   corrupted blog cache files under `BLOG_CACHE_DIR` are pruned on startup.
   Deleting a blog session removes its documents and its stored media.

If `BLOG_ENABLED=false`, blog endpoints return a safe `BLOG_DISABLED` envelope
instead of calling the LLM or storage. `BLOG_ENABLED=true` without the required
keys is treated as not configured and produces the same safe error.

### 9.1 Recovery invariant

Analysis and blog runs share the `agent_tasks` table. Startup recovery must
filter by `task_type`: `ANALYSIS_TASK_TYPES` for the analysis orchestrator and
`BLOG_TASK_TYPES` for the blog graph. `run_task()` also rejects blog tasks
defensively. Without that boundary, the analysis pipeline treats a blog brief as
a missing upload and writes `NO_FILE` into the blog conversation.

A `NO_FILE` error inside a blog conversation is therefore always a recovery bug,
never a user upload mistake. Old damaged rows can be inspected offline:

```bash
python3 scripts/repair_blog_recovery.py
```

The dry run prints only task and conversation IDs. It never prints credentials
or database URLs. With `--apply`, the script only touches failed blog tasks that
have a brief and document ID but no upload or dataset reference. It clears the
misleading error and either requeues the task for blog recovery or cancels it if
a newer blog run already superseded it. The misleading assistant message is
preserved by default; add `--remove-error-messages` to delete the exact message.
Stop the backend before applying so no worker races with the repair.

### 9.2 Live acceptance run

`scripts/blog_acceptance.py` is the executable form of the manual acceptance
script in `docs/blog_plan.md` §9.4. It uses only the Python standard library and
calls the real backend, Tavily, Euri, and storage. It checks routing, the graph
trace, sources, images, preview, PDF export, revision lineage, restore after a
reload, and deletion of rows and capability links.

Start the backend with `make run-stable` (no `--reload`): a reload during
generation cancels the task and looks like a network failure. You need a
signed-in user's Supabase access token and the UUID of a project they own.
Neither belongs in a file that is committed.

```bash
BLOG_ACCESS_TOKEN=... BLOG_PROJECT_ID=... \
  python3 scripts/blog_acceptance.py --yes
```

Optional: `BLOG_BASE_URL` (default `http://127.0.0.1:8000`),
`BLOG_ACCEPTANCE_TIMEOUT` (default 900 seconds), and `BLOG_ACCEPTANCE_KEEP=1`
to keep the generated session for inspection. Without `--keep`, a passing run
deletes its own session; a failing run always keeps it and prints the ID. The
script never prints the access token or signed media URLs.

The run costs two text generations, at least one image generation, and two PDF
renders. The default rate limit is `10/hour`, so one run is safe but repeated
runs may need a lower `blog_rate_limit` for the test account.

For the migration/bucket/index runbook and the browser QA checklist, see
`docs/BLOG_LIVE_VERIFICATION.md`.
