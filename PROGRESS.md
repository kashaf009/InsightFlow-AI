# Project progress

## Current focus

- **Active phase:** Phase 9 — Security, resilience, deployment and launch (9.1 complete, 9.2 in progress)
- **Next sub-phase:** Phase 9.3 — Structured logging, retention/deletion, and production hardening.
- **Status:** Deployment sub-phase 0.5 is deferred at the user's request. Phase 1 and the local Phase 2 gate are complete on `feature/dev`; the user reported the live two-user Supabase authorization gate passed. Phase 2.1–2.6 are complete locally. Phase 3 offline verification passes; authenticated desktop/mobile screenshot comparison remains an environment gap, and 3.4 remains an open verification slice. Phase 4.1–4.5 are complete locally; 4.5's only open item is authenticated screenshot comparison. Phase 5 is complete locally with documented KPI formulas, hand-calculated fixtures, a deterministic service, period/group/series/contribution analytics, a persisted metrics API and edge-case verification. Phase 6 is planned as seven slices; 6.1 added the versioned spec and validator, 6.2 added owner-scoped persistence plus read-time resolution of stored widget data, 6.3 added the authenticated dashboard workspace and metric-backed builder, 6.4 added the saved dashboard view with Recharts charts and accessible tables, and 6.5 added the persisted-data report endpoint and the protected reports page with an explicit findings placeholder. 6.6 added formula-safe CSV and standalone HTML exports, private export persistence, and short-lived signed downloads with a local HMAC capability route. 6.7 closed the phase with an accessibility pass, a protected-route security sweep, a deterministic two-reload value gate, export formula/expiry checks, and the full test/build/migration run. Phase 6 is complete and pushed to `origin/feature/dev`. The additive create/update routes were approved by the user. 6.3 also adds the bounded owner-scoped project dataset list required for dataset selection. Phase 6 uses only persisted analytics results; no LLM or fabricated values are introduced. Phase 7 is complete locally: 7.1–7.5 delivered the closed tool registry, bounded orchestrator, analysis API/workspace, and the fixed offline evaluation gate. The evaluation gate is offline-only; a live-provider check remains an on-demand manual gap and is not claimed as a pass. Phase 8 is planned as five slices: a strict recommendation contract, per-item evidence/limitation/causal enforcement, fixed recommendation datasets, mocked-LLM CI metrics, and workspace/report surfaces with a manual review. 8.1 and 8.2 are complete locally: recommendations are generated in a separate bounded LLM call, every item is validated against the run's persisted results, unsupported items are withheld with a visible limitation, and the verified set is persisted in the analysis envelope and included in dashboard reports from the latest succeeded analysis. Recommendations stay advisory: they are surfaced in the workspace and dashboard reports and can never execute an external action. `main` is the release branch and `feature/dev` is the development branch for future commits.
- **Blockers:** GitHub's remote default branch is still `dev` (`origin/HEAD` confirms this). The GitHub CLI is now installed and authenticated, but the default branch has not been changed from this workspace. The legacy remote `dev` branch should be deleted after `main` is set as default. Hosted deployment will require a user-selected provider and credentials, so it is deferred to sub-phase 0.5. Live authenticated browser verification (including the Phase 3.3, 4.5 and Phase 6 screenshot comparisons) remains pending because no user session/token is configured in this workspace. The Docker daemon is unavailable in this workspace, so `make docker-build` cannot be exercised here. Phase 3.4's fixture/integration gate slice remains open; it does not block the deterministic Phase 6 backend work and will not be reported as a pass until completed.
- **Deviation:** This file is named `PROGRESS.md` because `docs/AGENT.md` makes it the only progress record. `docs/AGENT.md` references `docs/PHASE.md`, but the repository file is `docs/PHASES.md`; that is the source used for this plan. Phase 0 is the first lifecycle phase because the plan is numbered 0–9. The user requested the public home UI before Phase 2.2 (recorded as 0.6) and Phase 2.6 before 2.2; neither changed the storage dependency order. The user requested Phase 4 before authenticated Phase 3 screenshot comparison; offline Phase 3 verification is complete while the browser evidence gap stays explicit. Phase 6 adds two additive dashboard routes (`POST /projects/{project_id}/dashboards` and `PUT /dashboards/{dashboard_id}`) that the PRD API outline omits but FR-051/FR-057 require for a user-built, saved dashboard; no existing route or contract changes. 6.3 also adds an additive `GET /projects/{project_id}/datasets` list because the builder needs an owner-scoped dataset selector; it does not change the upload or read contracts. The local export adapter needs an app-level signed download route because a filesystem cannot issue provider-signed URLs; the capability URL is HMAC-signed and expiring, and it never exposes a storage path. 6.5 adds the additive `GET /dashboards/{dashboard_id}/report` read route without changing existing dashboard contracts.

## Overview

| Phase | Scope                                             | Status                                                                    | Next action                                                                |
| ----- | ------------------------------------------------- | ------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| 0     | Foundation and tooling                            | [~] 0.4 and 0.6 complete on `feature/dev`; 0.5 deployment deferred        | Resume 0.5 only when hosting is selected                                   |
| 1     | Database, auth and project CRUD                   | [x] Complete; live two-user gate reported passed                          | Start Phase 2.1                                                            |
| 2     | Upload, validation and storage                    | [x] 2.1–2.6 complete locally; Phase 2 gate passes                         | Plan Phase 3.1–3.4 before implementation                                   |
| 3     | Profiling and data-quality report                 | [~] Offline gate passes; authenticated screenshot comparison pending      | Complete reference comparison when browser/session access is available     |
| 4     | Column mapping, cleaning and validation           | [~] 4.1–4.5 complete locally; authenticated screenshot comparison pending | Complete 4.5 reference comparison when browser/session access is available |
| 5     | Deterministic analytics and KPI library           | [x] Complete locally (5.1–5.5) and pushed                                 | Start Phase 6                                                              |
| 6     | Dashboards, reports and exports                   | [x] 6.1–6.7 complete and pushed; Phase 6 gate passes                        | Start Phase 7.1                                                            |
| 7     | Agent orchestration and natural-language analysis | [x] 7.1–7.5 complete locally; Phase 7 gate passes                         | Start Phase 8.1                                                            |
| 8     | Recommendations and evaluation                    | [x] 8.1–8.5 complete locally                                             | Begin Phase 9 security, resilience, deployment, and launch work          |
| 9     | Security, resilience, deployment and launch       | [~] 9.1 complete, 9.2 in progress                                         | Start Phase 9.3                                                            |

## Phase 0 — Foundation and tooling

**Goal:** Establish a reproducible monorepo with a runnable Next.js frontend, a runnable FastAPI backend, a tested health endpoint, local documentation, CI, and deployment-ready hello-world applications without introducing secrets.

**Gate:** A new developer starts both apps from the README alone.

### 0.1 — Repository, backend health, and reproducible Python baseline [x]

**Goal:** Create the repository baseline and a minimal, independently testable FastAPI service while preserving the required Python 3.12 toolchain and development-branch workflow.

**Steps:**

- [x] Verify the available Git, Python, Python package manager, Node, npm, and Docker runtimes; record the missing system `python3.12` command and use the project-local `uv` managed CPython 3.12.14 environment.
- [x] Initialize Git locally, create the development branch (originally `dev`, now `feature/dev`), and preserve the supplied project documentation.
- [x] Create the required `frontend/`, `backend/`, and `supabase/` application directories plus the backend package and test directories.
- [x] Add a root `.gitignore` covering `.env*` with tracked-example exceptions, Node/Python dependencies and caches, build output, and `*.parquet` test output; verify the existing root `.env` cannot be staged.
- [x] Pin Python 3.12 and create the backend `pyproject.toml` with FastAPI, Uvicorn, pytest, and Ruff configuration using `uv` and `backend/uv.lock`.
- [x] Implement `GET /api/v1/health` returning the documented `{status, version}` payload without requiring Supabase credentials.
- [x] Add a health endpoint test and a meaningful root `make test` entry point for the checks that exist at this stage.
- [x] Update this progress record with actual check output, then commit the completed sub-phase on `dev` with a `feat(0.1): ...` message.

**Files involved:** `PROGRESS.md`, `.gitignore`, `.python-version`, `Makefile`, `backend/pyproject.toml`, `backend/uv.lock`, `backend/app/`, `backend/tests/`, and any minimal package metadata required by the chosen Python toolchain.

**Acceptance criteria:**

- The working branch is `feature/dev` and only intended, non-secret files are tracked; `main` is the release branch.
- Python 3.12 is explicitly pinned; if unavailable locally, the gap is recorded and no false pass is claimed.
- `GET /api/v1/health` returns HTTP 200 and a stable status/version response.
- The backend test passes through `make test` (or the sub-phase is marked blocked if the pinned runtime is unavailable).
- No endpoint exposes credentials, stack traces, or absolute machine paths.

**Tests/checks:** `git branch --show-current`, `git status`, `git check-ignore .env`, backend pytest through `make test`, `uv run --locked --offline ruff check app tests`, and `uv run --locked --offline ruff format --check app tests`.

**Risks:** Python 3.12 may not be installed; dependency installation may need network access. The health-only app must not grow Supabase behavior ahead of Phase 1.

**Needed from the user:** Nothing for the local baseline. Do not provide secrets in chat.

### 0.2 — Frontend application skeleton [x]

**Goal:** Add the Next.js App Router frontend with TypeScript, Tailwind CSS, ESLint, Prettier, Vitest, and a minimal accessible landing page that runs without backend or Supabase credentials.

**Steps:**

- [x] Verify and pin a supported Node.js LTS version in `.nvmrc`.
- [x] Add the Next.js app using the repository's selected stack; generate the npm lockfile and avoid generated secrets.
- [x] Configure Tailwind CSS, ESLint, Prettier, and Vitest with scripts for lint, type-check, formatting, and tests.
- [x] Add a minimal page that identifies the app and the backend health contract without pretending authentication exists.
- [x] Add a frontend test and run frontend checks plus `make test`.
- [x] Update `PROGRESS.md`, commit the sub-phase locally on `feature/dev`, and push it to `origin/feature/dev`.

**Files involved:** `.nvmrc`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/next.config.*`, `frontend/src/`, and frontend tool configuration.

**Acceptance criteria:** The frontend installs from its lockfile, starts locally, type-checks, lints, and has at least one passing test; no Supabase service-role or LLM key reaches the browser bundle.

**Tests/checks:** frontend install, lint, type-check, Vitest, and `make test`.

**Risks:** Scaffolding defaults may add unwanted dependencies or conflict with the existing stack; keep only the documented tools.

**Needed from the user:** Nothing for local work.

### 0.3 — Local workflow, environment templates, Docker, and documentation [x]

**Goal:** Make local setup reproducible from the README and provide the required project-local commands and container build path.

**Steps:**

- [x] Add `backend/.env.example` and `frontend/.env.example` with placeholder names only and no real values.
- [x] Complete the root `Makefile` with `setup`, `test`, `lint`, `format`, `run`, `docker-build`, and `docker-run` commands whose behavior matches the actual files.
- [x] Add a Dockerfile that installs the required system/runtime dependencies and can build and run the project without absolute paths or secrets.
- [x] Write the README with exact setup, run, test, Docker, and deploy-preparation steps, including known local prerequisites.
- [x] Create `docs/DECISIONS.md` for Phase 0 limits, hosting choices or open choices, chart library, and the credential-free local mode.
- [x] Run the documented commands from a clean local state, fix failures, update `PROGRESS.md`, and commit.

**Files involved:** `README.md`, `.dockerignore`, `Makefile`, `Dockerfile`, `docker-start.sh`, `backend/Makefile`, `backend/.env.example`, `frontend/.env.example`, `frontend/next.config.ts`, `docs/DECISIONS.md`, and relevant app configuration.

**Acceptance criteria:** A new developer can follow README commands to install, run, test, and build the local apps; all environment examples are safe placeholders; Docker does not depend on this machine's absolute paths.

**Tests/checks:** `make setup`, `make test`, `make lint`, `make format` in check mode if configured, `make docker-build`, and a bounded local smoke run.

**Risks:** The Docker image intentionally runs the backend only; the frontend remains a separate Node.js service and this boundary is documented.

**Needed from the user:** A hosting preference can be supplied later; it is not needed to complete local setup.

### 0.4 — Continuous integration [x]

**Goal:** Run the same frontend and backend quality gates in CI on a clean checkout.

**Steps:**

- [x] Add a GitHub Actions workflow for backend lint/tests and frontend lint/type-check/tests using pinned or lockfile-resolved dependencies.
- [x] Ensure CI does not require Supabase, hosted services, or private credentials for Phase 0 checks.
- [x] Validate workflow syntax and reproduce its commands locally.
- [x] Update `PROGRESS.md` and commit.

**Files involved:** `.github/workflows/ci.yml`, lockfiles, `Makefile`, and tool configuration.

**Acceptance criteria:** CI checks are deterministic, secret-free, and cover both apps; the workflow is green when run in the repository's supported environment.

**Tests/checks:** exact CI commands locally, YAML/configuration validation, and `make test`.

**Risks:** Hosted CI cannot be verified until a remote repository is connected; record that as an evidence gap rather than claiming a run.

**Needed from the user:** Repository access or a remote URL only if hosted CI execution is required.

### 0.5 — Hello-world deployment and CORS configuration [ ]

**Goal:** Deploy the two Phase 0 applications and prove the health check and frontend-to-backend origin configuration without exposing secrets.

**Steps:**

- [ ] Confirm the hosting providers, domains/origins, deployment regions, and cost-free/local-test constraints with the user.
- [ ] Configure hosted environment variables using the providers' secret stores, never tracked files.
- [ ] Deploy the frontend and backend hello-world applications.
- [ ] Configure and test production CORS for the real frontend origin and verify `/api/v1/health` remotely.
- [ ] Record URLs, non-secret configuration, and evidence in the README/`PROGRESS.md`; commit the documentation update.

**Files involved:** `README.md`, `docs/DECISIONS.md`, backend CORS/configuration, deployment configuration, and `PROGRESS.md`.

**Acceptance criteria:** Both apps are reachable at documented URLs, the remote health check works, CORS allows only the intended frontend origin, and no secret appears in Git, logs, or bundles.

**Tests/checks:** provider build/deploy checks, remote health request, browser smoke test, and secret/configuration audit.

**Risks:** This sub-phase changes remote systems and may incur cost; it remains blocked until the user explicitly chooses providers and authorizes the work.

**Needed from the user:** Hosting provider(s), remote repository/CI target if applicable, and credentials placed in local/provider secret stores. Never paste credentials into chat.

### 0.6 — UI reference baseline and public home landing [x]

**Goal:** Establish the shared UI-reference workflow and implement the public
home route to match the user-provided `UI/insightflow_ai_home` prototype without
introducing fake product behavior.

**Steps:**

- [x] Inspect `UI/UI.md`, `UI/calm_editorial_intelligence/DESIGN.md`, and the
      home page `code.html`/`screen.png` before implementation.
- [x] Add a mandatory UI-reference rule to `docs/AGENT.md` for all future
      frontend pages, components, routes, and interactions.
- [x] Replace the previous root authentication gate with the public home
      landing composition: reference header, hero, sample preview, KPI tiles,
      chart/table toggle, benefits, and footer.
- [x] Match the reference typography, palette, spacing, responsive behavior,
      icons, buttons, focus states, and reduced-motion behavior.
- [x] Keep demo values visibly labeled `Sample data`; do not connect them to
      projects, uploads, or analytics APIs.
- [x] Update the Tailwind scan paths and verify the route with frontend checks
      and a production build.

**Files involved:** `docs/AGENT.md`, `frontend/src/app/page.tsx`,
`frontend/src/app/globals.css`, `frontend/src/features/marketing/`,
`frontend/tailwind.config.ts`, and `PROGRESS.md`.

**Acceptance criteria:**

- `/` renders the public home composition from the matching UI reference.
- Newsreader, Plus Jakarta Sans, and Material Symbols are loaded for the
  reference typography and icon treatment.
- The sample revenue chart switches to the matching accessible table view using
  real React state.
- Desktop content uses the requested 10rem side margins while compact layouts
  retain usable 20px gutters.
- No fake upload, authentication success, pipeline state, or analytics API call
  is introduced by the marketing preview.
- Existing backend and project API behavior remains unchanged.

**Tests/checks:** `npm run lint --prefix frontend`,
`npm run type-check --prefix frontend`, `npm run format:check --prefix frontend`,
`npm test --prefix frontend -- --run`, `npm run build --prefix frontend`, and
root `make test`.

**Risks:** The supplied UI prototypes are local reference assets and are not
production routes. Header/footer destinations remain in-page anchors until the
corresponding auth, pricing, privacy, and terms routes are implemented.

**Needed from the user:** Nothing for the local UI baseline. No remote system or
credential was required.

## Phase 1 — Database, auth and project CRUD

**Goal:** Establish Supabase schema, authentication, ownership enforcement, project CRUD, error envelopes, and retention/deletion decisions.

**Gate:** User A cannot read, update, or delete user B's project (automated test).

**Planned sub-phases:** 1.1 schema/RLS migration; 1.2 JWT verification and request/error middleware; 1.3 ownership and project CRUD API; 1.4 frontend sign-in and Projects page; 1.5 retention/deletion decisions and authorization integration gate.

### 1.1 — Schema, RLS migration, and private buckets [x]

**Goal:** Add the first versioned Supabase migration for project metadata, dataset/version/run records, audit records, dashboards, agent events, exports, deny-by-default RLS, and private storage buckets.

**Steps:**

- [x] Create `supabase/migrations/0001_initial_schema.sql` with UUID keys, foreign keys, deliberate cascade behavior, timestamps, indexes, and the data model required by the PRD.
- [x] Enable RLS on every application table without browser policies; document that FastAPI is the ownership enforcement point.
- [x] Create the raw, cleaned, and exports storage buckets as private buckets with conflict-safe SQL.
- [x] Add a local migration verification path that does not require production credentials; run a Supabase CLI/local database check when the tool is available.
- [x] Update `PROGRESS.md`, commit the migration, and record any unavailable local Supabase verification honestly.

**Files involved:** `supabase/migrations/0001_initial_schema.sql`, `docs/SETUP_ENV_AND_DATABASE.md`, and `PROGRESS.md`.

**Acceptance criteria:** The migration is rerunnable through the Supabase migration workflow, defines all Phase 1 tables and indexes, enables deny-by-default RLS everywhere, and creates private buckets without secrets.

**Tests/checks:** SQL structure/static checks, Supabase CLI migration validation if installed, and `make test`.

**Risks:** Future schema changes still require explicit remote authorization. The Supabase CLI was run through `npx` for this migration; the local host does not have a global CLI or `psql` installation.

**Needed from the user:** Nothing for the local migration. A Supabase project and explicit authorization are needed before applying it remotely.

### 1.2 — JWT verification and request/error middleware [x]

**Goal:** Add server-side configuration, request IDs, stable error envelopes, and Supabase JWT verification for protected FastAPI routes without exposing secrets.

**Steps:**

- [x] Add settings loading with safe defaults for the public health route and required protected-route configuration.
- [x] Implement JWT signature, expiry, audience, and algorithm validation using JWKS or the configured legacy secret.
- [x] Add reusable current-user and request-ID dependencies/middleware.
- [x] Return `{error: {code, message, next_step, request_id}}` for authentication and validation failures without stack traces.
- [x] Add unit tests for missing, expired, malformed, wrong-audience, and valid mocked tokens.

**Files involved:** `backend/app/config/`, `backend/app/middlewares/`, `backend/app/api/endpoints/`, `backend/app/core/`, `backend/tests/`, `backend/.env.example`, `backend/pyproject.toml`, `backend/uv.lock`, and `PROGRESS.md`.

**Acceptance criteria:** Protected routes reject unauthenticated or invalid tokens with a stable 401 envelope; valid claims expose only the authenticated user ID; health remains public.

**Tests/checks:** Backend unit tests, Ruff, format checks, and `make test`.

**Risks:** The local suite uses deterministic HS256 fixtures; live Supabase session-token verification still needs an authenticated integration test and must not be claimed from the local fixtures.

**Needed from the user:** No secret in chat; a local untracked `.env` is needed only for live Supabase verification.

### 1.3 — Ownership and project CRUD API [x]

**Goal:** Implement authenticated create/list/view/delete project routes with database persistence and reusable ownership checks.

**Steps:**

- [x] Add the selected database/session configuration and repository layer without allowing browser direct database access.
- [x] Define Pydantic request/response schemas and validation limits for project names.
- [x] Implement `POST /projects`, `GET /projects`, `GET /projects/{project_id}`, and `DELETE /projects/{project_id}` under `/api/v1`.
- [x] Enforce owner checks so another user's project behaves as not found and deletion cascades according to the migration.
- [x] Add route tests for success, validation errors, missing resources, and two-user isolation using a test database or repository fixture.

**Files involved:** `backend/app/api/endpoints/projects.py`, `backend/app/db/`, `backend/app/schemas/projects.py`, `backend/app/config/settings.py`, `backend/tests/test_projects.py`, and `PROGRESS.md`.

**Acceptance criteria:** Authenticated users can manage only their own projects; inputs and errors are validated; no route returns another user's project.

**Tests/checks:** FastAPI integration tests, ownership tests with two users, and `make test`.

**Risks:** The local two-user suite uses isolated SQLite; live Supabase project CRUD still needs a real authenticated session and should be verified before the Phase 1 gate.

**Needed from the user:** Supabase credentials only for live integration verification.

### 1.4 — Frontend sign-in and Projects page [~]

**Goal:** Add Supabase email sign-in/session handling and a project workspace UI that calls FastAPI with the current access token.

**Steps:**

- [x] Add the browser-safe Supabase client using only public URL/anon configuration.
- [x] Build sign-in, loading, invalid-credentials, sign-out, and session-expired states.
- [x] Build Projects list/create/delete flows against the protected API.
- [x] Keep service-role, database, JWT-secret, and LLM keys out of the browser bundle.
- [x] Add frontend tests for the observable auth/project states and run the production build.

**Files involved:** `frontend/src/app/`, `frontend/src/features/`, `frontend/src/lib/api/`, `frontend/src/lib/supabase/`, and frontend tests.

**Acceptance criteria:** A signed-in user can create and list their own projects; unauthenticated users are directed to sign in; loading, empty, error, and session-expired states are visible.

**Tests/checks:** ESLint, TypeScript, Vitest, production build, and `make test`.

**Risks:** Hosted Supabase email confirmation and redirect URLs need provider configuration. The current local environment check still reports `NEXT_PUBLIC_SUPABASE_ANON_KEY` missing, so live sign-in/project verification is not claimed.

**Needed from the user:** Supabase public URL/anon key in an untracked frontend environment file for live sign-in testing.

### 1.5 — Retention, deletion decisions, and authorization gate [x]

**Goal:** Make retention/deletion behavior explicit and prove cross-user isolation across the Phase 1 routes.

**Steps:**

- [x] Record retention periods and deletion semantics in `docs/DECISIONS.md`.
- [x] Verify project deletion removes dependent metadata according to the migration and does not leave accessible files; storage-object deletion remains part of Phase 2 storage tests because no upload objects exist yet.
- [x] Run the two-user authorization matrix for read, update, and delete behavior; the user reported the live Supabase matrix passed.
- [x] Run the complete Phase 1 gate and update the README/setup instructions.
- [x] Mark Phase 1 complete only after all checks pass and the work is committed.

**Files involved:** `docs/DECISIONS.md`, `README.md`, backend integration tests, migration files, and `PROGRESS.md`.

**Acceptance criteria:** User A cannot read, update, or delete User B's project; retention and deletion behavior is documented; the full Phase 1 gate is reproducible.

**Tests/checks:** Full `make test`, migration verification, two-user authorization tests, and a protected-route smoke test.

**Risks:** Storage-object deletion is deferred to Phase 2 because upload/storage objects do not exist yet. The live two-user result is recorded from the user's manual verification report.

**Needed from the user:** A Supabase project and test accounts only for live integration and end-to-end verification.

## Phase 2 — Upload, validation and storage

**Goal:** Import hardened CSV/Excel files into immutable raw storage and tracked dataset versions.

**Gate:** Valid files import without data loss; invalid files give clear errors.

**Planned sub-phases:** 2.1 upload contracts and file hardening; 2.2 private storage and raw dataset persistence; 2.3 Parquet conversion and background runs; 2.4 upload UI and polling; 2.5 invalid-input test matrix; 2.6 frontend signup/signin entry routes.

### 2.6 — Frontend signup and signin entry routes [x]

**Goal:** Add explicit public authentication entry points at `/signup` and `/login`,
while preserving the existing Supabase session boundary and protected FastAPI
project flow.

**Steps:**

- [x] Add `/login` with email/password sign-in, loading, invalid-credentials,
      email-confirmation, provider-error, and session-expired states.
- [x] Add `/signup` with email, password, confirmation/password-rule guidance,
      duplicate-email, weak-password, email-confirmation, and success states.
- [x] Add links between `/login` and `/signup`, plus a safe redirect to the
      originally requested protected route after authentication.
- [x] Keep Supabase public URL and anon/publishable key browser-safe; never expose
      service-role/database/JWT/LLM secrets.
- [x] Add the shared Supabase session provider, `/auth/callback`, `/projects`
      protection, `/forgot-password`, auth utility tests, production build, and
      README setup instructions. Keep only the canonical `/login` and `/signup`
      routes; do not add duplicate `/sign-in` or `/sign-up` aliases.

**Files involved:** `frontend/src/app/login/`, `frontend/src/app/signup/`,
`frontend/src/app/auth/callback/`, `frontend/src/app/forgot-password/`,
`frontend/src/app/projects/`, `frontend/src/features/auth/`,
`frontend/src/lib/auth/`, `frontend/src/lib/supabase/`, frontend tests,
`frontend/.env.example`, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:** A visitor can reach `/login` or `/signup` directly; a
successful Supabase session redirects to a safe requested protected page;
signup explains email confirmation and supports resend; invalid/duplicate/
weak-password states are clear; browser reload preserves the Supabase session;
`/projects` passes the latest Supabase access token to the FastAPI project API;
and protected backend routes still require a verified Bearer session.

**Tests/checks:** Frontend lint, type-check, Vitest, production build, auth
redirect/error utility tests, and `make test`.

**Latest verification:** Frontend lint, type-check, formatting, 8 frontend
tests, production build, and root `make test` pass. Live Supabase email delivery,
confirmation-click, and browser two-user verification still require the user's
Supabase Email provider, redirect allow-list, and test accounts; no credentials
or remote auth mutation were performed from this workspace.

**Risks:** This is a user-requested auth-entry addition to Phase 2 even though
the Supabase auth boundary was introduced in Phase 1; the existing Phase 1
project ownership rules remain unchanged.

**Needed from the user:** Supabase Email provider enabled and local public URL/
anon or publishable key in `frontend/.env.local`; no secret in chat.

### 2.1 — Upload contracts and file hardening [x]

**Goal:** Establish a dependency-light, offline-testable validation boundary for
CSV and XLSX uploads before any file is persisted or processed by later Phase 2
storage/background-work slices.

**Steps:**

- [x] Add a typed upload-validation result with safe filename, detected format,
      dimensions, worksheet metadata, encoding/delimiter details, and check results.
- [x] Add stable, user-readable validation errors for unsupported extensions,
      missing or mismatched MIME types, signature mismatches, empty files, invalid
      encodings, ambiguous delimiters, malformed rows, size/row-limit violations,
      invalid headers, and unavailable worksheets.
- [x] Sanitize untrusted filenames without allowing path traversal, control
      characters, hidden filenames, or unbounded length.
- [x] Harden XLSX inspection by rejecting macro-enabled workbooks, checking the
      ZIP structure and uncompressed-size limit before parsing, bounding physical
      worksheet dimensions, requiring an explicit worksheet when a workbook has
      multiple sheets, and reading cached cell values rather than formula
      expressions.
- [x] Add representative CSV/XLSX fixtures and regression tests for valid files
      and the required invalid-input matrix; keep tests independent of Supabase and
      network services.
- [x] Update backend settings, `.env.example`, dependency lockfiles, and this
      progress record without adding secrets or changing the remote database.

**Files involved:** `backend/app/config/settings.py`, `backend/app/core/errors.py`,
`backend/app/schemas/uploads.py`, `backend/app/services/filename.py`,
`backend/app/services/file_validation.py`, `backend/app/services/excel_hardening.py`,
`backend/app/services/__init__.py`, `backend/pyproject.toml`, `backend/uv.lock`,
`backend/.env.example`, `backend/tests/test_upload_validation.py`, `Dockerfile`,
`README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- Only CSV and XLSX inputs are accepted; `.xlsm` and macro-enabled workbooks are
  rejected before workbook processing.
- Validation checks extension, normalized MIME type, content signature, UTF-8
  decoding, delimiter, parseability, consistent columns, file size, row count,
  and sanitized filename.
- XLSX validation enforces the uncompressed ZIP and physical row/column limits,
  exposes available sheets, validates a requested sheet, and never returns
  formula expressions as cell values.
- Invalid input raises stable codes with safe messages and recovery guidance;
  no parser traceback, secret, raw record, or machine path is exposed.
- Valid input returns dimensions and metadata without modifying the original
  bytes, and all checks pass through the offline test suite.

**Tests/checks:** `uv run --locked --offline pytest tests/test_upload_validation.py`,
`uv run --locked --offline ruff check app tests`,
`uv run --locked --offline ruff format --check app tests`, and root `make test`.

**Latest verification:** `make test` passes with 35 backend tests and 3 frontend
tests. `make docker-build` and a container health smoke test pass. The backend
suite reports one pre-existing Starlette/httpx deprecation warning; no new
warnings were introduced by upload validation.

**Risks:** XLSX parsing adds the project-local `openpyxl` dependency. Raw storage,
dataset persistence, Parquet conversion, background runs, and the upload UI are
deliberately deferred to 2.2–2.4. Live Supabase storage is not required for this
sub-phase.

**Needed from the user:** Nothing for the local validator and its tests. No
remote migration or storage operation is authorized by this sub-phase.

### 2.2 — Private storage and raw dataset persistence [x]

**Goal:** Add an owner-scoped multipart upload endpoint that validates a CSV/XLSX
file, stores the immutable original through a private-storage adapter, and
persists the dataset plus raw version-1 metadata without exposing storage keys.

**Steps:**

- [x] Add SQLAlchemy models and repositories for `datasets` and
      `dataset_versions`, matching the existing Supabase migration and SQLite test
      boundary.
- [x] Add a storage adapter protocol with a safe local filesystem implementation
      for development/tests and an optional Supabase private-bucket implementation
      selected by configuration.
- [x] Add owner-scoped `POST /api/v1/projects/{project_id}/datasets/upload`
      multipart handling with worksheet selection, validator integration, safe
      UUID-based object keys, and stable error envelopes.
- [x] Persist source filename, dimensions, schema metadata, raw version 1, and
      the original storage reference only after the object write succeeds.
- [x] Delete the object when metadata persistence fails; never return raw storage
      paths or service-role credentials to the browser.
- [x] Add owner-scoped `GET /api/v1/datasets/{dataset_id}` so the upload result
      can be read back through the same authorization boundary.
- [x] Add offline tests for valid CSV/XLSX upload, ownership isolation, storage
      failure cleanup, database failure cleanup, duplicate dataset access, and
      original-byte immutability.

**Files involved:** `backend/app/api/endpoints/datasets.py`,
`backend/app/config/settings.py`, `backend/app/core/errors.py`,
`backend/app/core/ownership.py`, `backend/app/db/models.py`,
`backend/app/db/repositories/datasets.py`, `backend/app/schemas/datasets.py`,
`backend/app/services/storage.py`, `backend/app/main.py`, `backend/.env.example`,
`backend/pyproject.toml`, `backend/uv.lock`, `backend/tests/test_datasets.py`,
`README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- An authenticated owner can upload a valid CSV/XLSX to an existing project and
  receives dataset metadata plus a raw version-1 identifier.
- The original bytes are stored unchanged in a private/configured adapter and
  the dataset records source filename, upload time, row count, column count,
  schema metadata, and raw storage reference.
- Another user receives the standard not-found response for both upload-target
  projects and dataset metadata; no resource existence is disclosed.
- Storage and database failures return safe errors and do not leave an orphaned
  object or committed metadata record.
- The API never returns a service-role key, signed URL, absolute local path, or
  raw storage key to the browser.
- Tests remain offline and `make test` passes. Real Supabase Storage verification
  remains a separate authorized integration check.

**Tests/checks:** focused dataset tests, Ruff, format checks, root `make test`,
and a local FastAPI multipart smoke request using the test storage adapter.

**Latest verification:** `make test` passes with 40 backend tests and 8 frontend
tests. Focused dataset tests pass with 4 cases covering valid persistence,
ownership isolation, storage failure, and database-failure cleanup. A real
Supabase Storage request was not run. `make docker-build` was attempted but
could not run because the local Docker daemon socket was unavailable.

**Risks:** The local adapter is not a production substitute for Supabase
Storage; production must set `STORAGE_BACKEND=supabase` and server-only storage
credentials. No remote migration is needed because the existing migration
already defines the Phase 2 metadata tables and private buckets.

**Needed from the user:** Nothing for the offline implementation. Supabase
Storage credentials and explicit authorization are needed only for live storage
verification.

### 2.3 — Parquet conversion and background runs [x]

**Goal:** Convert each immutable raw upload into a private, type-preserving
Parquet artifact through a tracked background run, while preserving the raw
bytes and exposing only owner-scoped run status to the browser.

**Implemented design:** Added nullable `parquet_storage_path` to
`dataset_versions` and extended `runs.run_type` with `ingestion`. The raw
storage reference remains immutable, the derived artifact has a durable
server-side reference, and the upload endpoint returns `201` with a queued
ingestion run without claiming conversion has completed.

**Steps:**

- [x] Confirm the two schema extensions above and add a versioned local
      migration; update the setup/database documentation and static migration
      checks without applying anything to the remote Supabase project.
- [x] Add SQLAlchemy `Run`/status models and owner-scoped repositories for
      creating queued runs, making the `queued → running → succeeded|failed`
      transitions, recording timestamps and safe summaries, and marking stale
      `running` work as `interrupted`.
- [x] Extend the private storage boundary with safe read support and a
      separate derived-artifact destination (using the existing private derived
      bucket convention), covering both local test storage and the optional
      server-only Supabase adapter without exposing object keys.
- [x] Add a deterministic Parquet conversion service: read the already
      validated CSV/XLSX bytes, use the selected worksheet and cached Excel values,
      preserve column order and row values, enforce the configured row/column
      limits, and write only the derived artifact. Conversion must never mutate or
      replace the original upload.
- [x] Refactor upload persistence so the raw object, dataset/version metadata,
      and queued ingestion run are created with safe cleanup on database failure;
      schedule the conversion with FastAPI `BackgroundTasks` using a fresh database
      session, then update the version artifact reference and run summary on
      success.
- [x] Add `GET /api/v1/runs/{run_id}` with the existing JWT and project-owner
      boundary. Return status, timestamps, run type, dataset/version IDs, and
      sanitized summary/error fields only; never return raw or derived storage
      paths, service credentials, parser traces, or raw records.
- [x] Handle conversion failures by marking the run `failed` with a stable
      error code, deleting any partial Parquet object, and retaining the immutable
      raw dataset for retry/support. On process startup, mark previously running
      ingestion runs as `interrupted` without preventing the public health route
      from starting when the database is not configured.
- [x] Add focused fixtures and regression tests for CSV/XLSX conversion,
      cached-formula values, type/row/column preservation, raw-byte immutability,
      run transitions and polling, two-user isolation, failure cleanup, and stale
      run recovery. Update the README and progress evidence with the actual local
      checks.

**Files involved:** `supabase/migrations/0002_phase_2_3_ingestion_runs.sql`,
`backend/app/db/models.py`, `backend/app/db/repositories/datasets.py`,
`backend/app/db/repositories/runs.py`, `backend/app/schemas/datasets.py`,
`backend/app/schemas/runs.py`, `backend/app/services/storage.py`,
`backend/app/services/parquet.py`, `backend/app/services/run_tasks.py`,
`backend/app/api/endpoints/datasets.py`, `backend/app/api/endpoints/runs.py`,
`backend/app/main.py`, `backend/app/config/settings.py`,
`backend/pyproject.toml`, `backend/uv.lock`, `backend/tests/test_datasets.py`,
`backend/tests/test_parquet.py`, `backend/tests/test_runs.py`,
`docs/SETUP_ENV_AND_DATABASE.md`, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- A valid upload stores the original bytes unchanged, creates raw version 1,
  creates one queued ingestion run, and returns its safe ID/status without a
  storage path or false success claim.
- The background run reads only the private raw object, writes a separate
  private Parquet artifact, records its reference server-side, and transitions
  through the documented statuses with timestamps and a safe summary.
- CSV and XLSX fixtures retain the validated row count, column order, values,
  and supported types; formulas are represented by cached values and no
  cleaning or normalization is introduced in this conversion step.
- The run status endpoint and dataset readback enforce project ownership;
  another user receives the standard not-found response and learns nothing
  about the run or its files.
- Validation, storage, database, conversion, and background failures produce
  stable error information, clean up partial derived objects, retain the raw
  source, and never expose traces, secrets, raw rows, or absolute paths.
- `make test`, the focused Parquet/run tests, Ruff, format checks, and local
  migration checks pass. Remote Supabase Storage/run verification remains
  explicitly unclaimed until separately authorized.

**Tests/checks:** `uv run --locked --offline pytest tests/test_parquet.py
tests/test_runs.py tests/test_datasets.py`, `uv run --locked --offline ruff
check app tests`, `uv run --locked --offline ruff format --check app tests`,
`python3 scripts/check_migration.py`, and root `make test`. Attempt
`make docker-build` when the Docker daemon is available; record it as an
environment gap rather than a false pass when it is not.

**Risks:** FastAPI `BackgroundTasks` are intentionally the MVP mechanism and
in-flight work can be lost on process restart; startup recovery makes that
state visible as `interrupted` but does not provide a durable queue. Pandas,
PyArrow, and Excel conversion increase the locked dependency footprint and
must remain within the upload resource caps. The schema migration and live
Supabase adapter require a separately authorized remote verification.

**Needed from the user:** Confirm the recommended `ingestion` run type and
`parquet_storage_path` schema additions before implementation. No local
credentials are needed; Supabase database/storage credentials and explicit
authorization are needed only for a live migration/storage/run check.

### 2.4 — Upload UI and ingestion polling [x]

**Goal:** Build the authenticated upload experience for an owned project using the
`UI/insightflow_ai_upload_data` reference, then keep the user informed until the
backend ingestion run reaches a terminal state.

**Steps:**

- [x] Add typed frontend API helpers for multipart dataset upload and owner-scoped
      run polling, preserving the backend error envelope and request ID.
- [x] Add a protected project-specific upload route reachable from the Projects
      workspace; preserve the existing Supabase session boundary and safe redirect
      behavior.
- [x] Rebuild the reference drop zone as typed React/Tailwind UI: file picker,
      drag-and-drop, CSV/XLSX acceptance, file removal, client-side size/type guard,
      keyboard operation, and visible focus states.
- [x] Support the backend's XLSX worksheet-required response with a worksheet
      selection control when available; do not pretend that a workbook is accepted
      before the user selects a worksheet.
- [x] Show upload progress and lifecycle states for selected, uploading, queued,
      running, succeeded, failed, interrupted, session-expired, and retry paths.
- [x] Expand a non-fabricated checks/details section from returned dataset schema
      metadata; label backend-derived values as actual upload metadata and keep any
      explanatory copy separate from sample/demo data.
- [x] On successful ingestion, show the dataset metadata and a single primary
      `View data` action without exposing private storage paths or internal traces.
- [x] Add focused frontend tests for upload request construction, error-envelope
      mapping, polling terminal states, and safe session-expiry handling.
- [x] Run frontend lint, type-check, format check, tests, production build, and
      root `make test`; update this record with actual evidence before committing the
      completed sub-phase.

**Files involved:** `PROGRESS.md`, `README.md`, `backend/app/core/errors.py`,
`backend/app/services/excel_hardening.py`, `backend/tests/test_upload_validation.py`,
`frontend/src/app/projects/`, `frontend/src/features/datasets/`,
`frontend/src/features/projects/`, `frontend/src/features/workspace/`,
`frontend/src/lib/api/`, relevant frontend tests, and minimal Tailwind-first UI
composition needed to reproduce the supplied upload reference. No remote Supabase
change was performed for 2.4.

**Acceptance criteria:**

- A signed-in project owner can open the upload route, choose or drop one CSV/XLSX,
  remove it, and submit it through the authenticated backend endpoint.
- The UI visibly distinguishes selection, upload, queued/running ingestion,
  success, validation failure, processing failure, interruption, and session expiry.
- XLSX worksheet selection is handled through real backend information, not demo
  options or fabricated success.
- Successful responses show dataset name, filename, row/column counts, raw version,
  and ingestion status while hiding all private storage references.
- Polling stops on `succeeded`, `failed`, or `interrupted`, and retry starts a new
  request without stale status leaking into the next attempt.
- The page matches the supplied calm editorial reference at desktop and mobile
  widths, uses one primary action, and remains keyboard-usable with labeled controls.

**Tests/checks:** focused frontend API tests; `npm run lint --prefix frontend`;
`npm run type-check --prefix frontend`; `npm run format:check --prefix frontend`;
`npm test --prefix frontend -- --run`; `npm run build --prefix frontend`; and root
`make test`.

**Latest verification:** `make lint` passes; `make test` passes with 52 backend
tests and 11 frontend tests; frontend production build passes and includes the
dynamic upload route; the backend upload-validation suite now verifies safe
worksheet details. The existing Starlette/httpx deprecation warning remains.
Live Supabase authentication, storage, and browser upload interaction still need
the user's configured environment and test account; no secrets or remote changes
were used.

**Risks:** Browser upload progress is not provided by `fetch` without a separate
XHR abstraction, so the progress indicator represents request and ingestion
lifecycle states rather than inventing byte percentages. The route is production-
compiled and keyboard-structured, but live desktop/mobile screenshot comparison
requires an authenticated browser session that is not configured here.

**Needed from the user:** Nothing for the local implementation. Live verification
still needs a configured Supabase browser session, backend JWT/database settings,
and an authorized storage environment; no secrets should be pasted into chat.

### 2.5 — Invalid-input test matrix [x]

**Goal:** Prove that invalid CSV/XLSX uploads fail safely and deterministically at
the validation and multipart API boundaries without writing storage objects or
dataset metadata.

**Steps:**

- [x] Audit the validator's stable error-code branches against the Phase 2 upload
      requirements and preserve valid boundary cases.
- [x] Expand offline coverage for missing, unsupported, and macro-enabled file
      extensions; filename path/control/hidden-name sanitization; MIME parameters and
      mismatches; CSV empty, encoding, delimiter, header, duplicate-column, malformed
      row, and size/row-limit cases.
- [x] Expand XLSX coverage for invalid ZIP structure, macro payload/content type,
      malformed XML, corrupted compressed members, empty/header-only workbooks,
      duplicate headers, worksheet selection, and row/column/archive limits.
- [x] Add multipart endpoint checks for the standard error envelope, request IDs,
      worksheet details, corrupted workbooks, missing files, and the absence of
      storage/database side effects after validation failure.
- [x] Add the successful selected-worksheet XLSX endpoint case and verify that
      worksheet metadata and original source bytes are preserved.
- [x] Map corrupted compressed XLSX members to the stable `UNPARSEABLE_XLSX`
      error instead of allowing a decompression exception to escape.
- [x] Run focused tests, Ruff, format checks, migration checks, and the complete
      repository test command; update this record with actual evidence.

**Files involved:** `backend/app/services/excel_hardening.py`,
`backend/app/services/file_validation.py`, `backend/tests/test_upload_validation.py`,
`backend/tests/test_datasets.py`, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- Every required invalid-input category returns a stable, user-readable code,
  message, recovery step, and request ID at the API boundary.
- Invalid uploads never create a raw storage object, dataset, dataset version, or
  ingestion run.
- Safe worksheet details may be returned for selection errors, but raw bytes,
  parser traces, storage keys, absolute paths, and secrets never appear.
- Valid CSV/XLSX boundary cases remain accepted, and source bytes remain
  unchanged.
- Corrupted XLSX compression is reported as `UNPARSEABLE_XLSX`, not as an
  internal exception.

**Tests/checks:** `uv run --locked --offline pytest
tests/test_upload_validation.py tests/test_datasets.py`,
`uv run --locked --offline ruff check app tests`,
`uv run --locked --offline ruff format --check app tests`,
`python3 scripts/check_migration.py`, `make lint`, and `make test`.

**Latest verification:** Focused validation/dataset tests pass with 73 tests.
`make lint` passes. `make test` passes with 99 backend tests and 11 frontend
tests; migration static checks pass. The existing Starlette/httpx deprecation
warning remains and is unrelated to Phase 2.5. No remote migration, storage
operation, or credentialed browser verification was performed.

**Risks:** The MVP still uses the existing FastAPI background-task mechanism for
ingestion and the local test storage adapter; production Supabase Storage and
live browser verification remain separate authorized checks.

**Needed from the user:** Nothing for the offline test matrix. Live Supabase
authentication, storage, and browser verification still require the configured
environment and explicit authorization.

## Phase 3 — Profiling and data-quality report

**Goal:** Persist deterministic schema, quality, anomaly, and preview results and expose them in the UI.

**Gate:** Profile numbers match manually verified fixtures; nothing is fabricated.

**Planned sub-phases:** 3.1 profile service; 3.2 persisted profile/preview API; 3.3 quality report UI; 3.4 fixture and integration coverage.

### 3.1 — Deterministic profile service [x]

**Goal:** Calculate a typed, deterministic quality profile from the immutable
Parquet artifact without changing source values or presenting unsupported
interpretations as facts.

**Steps:**

- [x] Define the profile response contract for dataset dimensions, column order,
      inferred types, missing counts/percentages, exact duplicate rows, numeric
      summaries, categorical summaries, and detected anomalies.
- [x] Add a profile service that reads only the owner-authorized derived Parquet
      artifact, preserves source column order, and returns JSON-safe values.
- [x] Implement missingness and duplicate calculations with explicit empty-data
      behavior and stable rounding/serialization rules.
- [x] Implement descriptive statistics for numeric columns and bounded
      frequency summaries for categorical columns without leaking raw records.
- [x] Detect date and number conversion failures plus suspicious values using
      deterministic rules; label all findings as detected anomalies rather than
      confirmed errors.
- [x] Add hand-calculated CSV/Parquet fixtures and unit tests for mixed types,
      nulls, duplicate rows, empty datasets, invalid conversions, and stable output.

**Files involved:** `backend/app/services/profile.py`,
`backend/app/schemas/profiles.py`, `backend/tests/test_profile.py`, and any
small shared serialization/configuration changes required by the service.

**Acceptance criteria:**

- The same Parquet input produces byte-equivalent profile JSON across repeated
  runs.
- Row/column counts, missingness, duplicate counts, type labels, and summary
  values match manually verified fixtures.
- Anomalies are explicit, bounded, and marked as detected; no causal claim or
  fabricated business interpretation is emitted.
- Empty and unsupported columns return safe, typed results rather than parser
  traces or `NaN`/infinity values.
- The service never mutates the raw upload or the derived Parquet artifact.

**Tests/checks:** `uv run --locked --offline pytest tests/test_profile.py`,
Ruff, backend format checks, and root `make test`.

**Risks:** Pandas/PyArrow inference can vary if values are coerced implicitly;
the service must use explicit conversion policies and normalize JSON output.

**Needed from the user:** Nothing for the offline deterministic service.

### 3.2 — Persisted profile and paginated preview API [x]

**Goal:** Persist the profile behind the existing owner/run boundary and expose
safe profile and row-preview endpoints backed by real dataset artifacts.

**Steps:**

- [x] Add the SQLAlchemy model/repository boundary for persisted profile
      results, using the existing `analysis_results` table with a `profile`
      result type and a tracked `profiling` run.
- [x] Add the owner-scoped profile lifecycle: create or reuse one profiling
      run after Parquet materialization, record safe summaries/errors, and keep raw
      ingestion success independent from profile failure.
- [x] Implement `GET /api/v1/datasets/{dataset_id}/profile` with explicit
      `queued`, `running`, `succeeded`, and `failed` responses and no private
      storage references.
- [x] Implement `GET /api/v1/datasets/{dataset_id}/preview` with bounded page
      size, stable ordering, total-row metadata, JSON-safe cell serialization,
      empty results, and a safe not-ready response while Parquet is unavailable.
- [x] Enforce the existing project-owner boundary for both endpoints and return
      the standard error envelope with request IDs for invalid pagination,
      missing datasets, unavailable artifacts, and processing failures.
- [x] Add focused API tests for profile persistence/readback, preview paging,
      empty data, not-ready data, invalid limits, and two-user isolation.
- [x] Add a versioned migration only if the existing schema cannot support the
      persisted result/run relationship; do not apply any remote migration.

**Files involved:** `backend/app/db/models.py`,
`backend/app/db/repositories/profiles.py`, `backend/app/api/endpoints/profiles.py`,
`backend/app/schemas/profiles.py`, `backend/app/services/run_tasks.py`,
`backend/app/main.py`, backend tests, and a new Supabase migration only if
required after inspecting the existing schema.

**Acceptance criteria:**

- A completed ingestion can produce one owner-scoped profiling result that is
  persisted and read back through `GET /datasets/{id}/profile`.
- Preview rows come from the stored Parquet artifact, not browser mock data,
  and page boundaries are deterministic.
- Another user receives the standard not-found response for profile and preview
  access and learns nothing about the dataset or storage keys.
- No endpoint exposes raw/Parquet paths, parser traces, secrets, or unbounded
  raw data.
- Profile failures remain visible and retryable without corrupting the raw
  upload or claiming a successful profile.

**Tests/checks:** focused profile/preview endpoint tests, migration static
checks if a migration is added, Ruff, format checks, and root `make test`.

**Risks:** Background profiling can be interrupted like ingestion; the run
status and retry behavior must make that limitation explicit rather than
silently returning stale data.

**Needed from the user:** Nothing for the offline API implementation. A live
Supabase migration/storage/profile verification remains separately authorized.

### 3.3 — Profile and preview frontend [~]

**Goal:** Build the authenticated dataset overview/profile and preview routes
from the matching `UI/` references, using only backend-derived values and
real loading, empty, and failure states.

**Reference-first requirement:** Before editing frontend files, inspect
`UI/insightflow_ai_data_overview_profile/code.html`, its `screen.png`,
`UI/insightflow_ai_dataset_preview/code.html`, its `screen.png`, `UI/UI.md`,
and `docs/DESIGN.md`. The production implementation must use the existing
workspace shell and Tailwind conventions, not prototype CDN scripts or fake
state switchers.

**Steps:**

- [x] Add typed frontend API clients for the profile and paginated preview
      contracts, including request-ID/error-envelope mapping and session expiry.
- [x] Add protected project-scoped dataset profile and preview routes with safe
      redirects and a shared dataset header/tab navigation matching the references.
- [x] Recreate the calm editorial layout: breadcrumbs, serif dataset title,
      metadata/status, four summary tiles, columns table, possible-issues panel,
      and the compact distribution/quality section where backend data supports it.
- [x] Recreate the preview table with sticky headers, horizontal scroll,
      bounded page-size selection, deterministic pagination, and safe cell display.
- [x] Keep the single primary-action hierarchy, typography, palette, spacing,
      icon treatment, focus states, responsive shell, and reduced-motion behavior
      aligned with the supplied references.
- [x] Show backend-derived loading skeletons, empty profile/preview states,
      failed requests with next steps/request IDs, and a clear not-ready state while
      profiling or ingestion is still running.
- [!] Add frontend tests for the observable populated, loading, empty, error,
  pagination, and session-expired states; the API/client contract tests cover
  profile, preview, retry, pagination, and session-expired responses, but this
  workspace has no browser component test renderer configured yet. No fabricated
  sample dataset values were added to authenticated screens.
- [!] Compare rendered profile and preview routes with the supplied desktop and
  mobile screenshots before marking the UI slice complete. The routes compile,
  serve, and were reviewed against the supplied references, but this workspace
  has no configured authenticated browser or headless screenshot runtime.

**Files involved:** `frontend/src/app/projects/[projectId]/datasets/`,
`frontend/src/features/datasets/`, `frontend/src/lib/api/datasets.ts`, new
profile/preview components and tests, plus only the shared shell/styles needed
to match the references.

**Acceptance criteria:**

- An authenticated owner can open the profile and preview routes from the
  dataset workflow and sees only values returned by FastAPI.
- The profile page matches the reference hierarchy at desktop and mobile widths
  without copying prototype-only controls or `href="#"` links.
- The preview page matches the reference table behavior, supports keyboard
  operation, and keeps the table usable at compact widths through scrolling.
- Loading, empty, error, not-ready, and session-expired states are visible and
  actionable; request IDs are shown only when returned by the API.
- No service-role, database, JWT-secret, LLM key, raw storage path, or fake
  success state reaches the browser.

**Tests/checks:** frontend lint, type-check, format check, Vitest, production
build, manual desktop/mobile reference comparison, and root `make test`.

**Risks:** The supplied screenshots contain illustrative values and prototype
controls; production UI must preserve the visual composition while replacing
every value and state with real API-backed behavior.

**Needed from the user:** Nothing for local UI work. Live screenshot comparison
with a real authenticated dataset requires the user's configured Supabase
environment and test account.

**Latest local verification:** Frontend API tests pass (15 tests total),
frontend lint, type-check, formatting, production build, and root `make test`
pass (108 backend tests, 15 frontend tests). The production server returned HTTP
200 for both project-scoped profile and preview routes. No sample dataset values
were added to authenticated screens. The visual screenshot comparison remains an
environment gap until an authenticated browser is available.

### 3.4 — Fixture, integration, and gate verification [ ]

**Goal:** Prove that persisted profile values and preview rows remain truthful
from fixture input through the authenticated API and frontend.

**Steps:**

- [ ] Add a reusable deterministic sales-quality fixture with hand-calculated
      dimensions, missingness, duplicates, numeric/categorical summaries, and
      anomaly expectations.
- [ ] Add end-to-end-ish offline coverage from stored Parquet through profile
      persistence/readback and paginated preview serialization.
- [ ] Add regression coverage for raw-byte immutability and profile retry/failure
      cleanup, including interrupted profiling runs.
- [ ] Run the complete Phase 3 check list and inspect the rendered routes at
      desktop and mobile widths.
- [ ] Update `README.md` and this record with actual API routes, commands,
      evidence, environment gaps, and the Phase 3 gate result.

**Files involved:** backend/frontend fixtures and tests, `README.md`,
`PROGRESS.md`, and only the migration/setup docs needed to describe the final
local behavior.

**Acceptance criteria:**

- Fixture answers are manually verified and match the API response exactly.
- Profile and preview ownership, error, empty, and not-ready behavior are
  covered without network or Supabase credentials.
- `make test` and all Phase 3 checks pass before the phase is marked complete.
- The Phase 3 gate is not marked complete if any displayed number is fabricated
  or any live verification gap is presented as a pass.

**Tests/checks:** focused backend/frontend tests, `make lint`, `make test`,
`python3 scripts/check_migration.py`, frontend production build, and the
manual reference comparison required by `docs/AGENT.md`.

**Risks:** Live Supabase and browser verification may remain unavailable; record
that evidence gap explicitly and do not block the offline gate on credentials.

**Needed from the user:** Nothing for the offline gate. Live remote verification
requires explicit authorization and configured credentials.

## Phase 4 — Column mapping, cleaning and validation

**Goal:** Confirm canonical mappings and provide preview-then-apply, audited, versioned cleaning with validation.

**Gate:** The raw file is unchanged and the user can inspect exactly what changed.

**Planned sub-phases:** 4.1 mapping suggestions and confirmation; 4.2 deterministic cleaning functions; 4.3 preview/approval/apply API; 4.4 versioning and audit log; 4.5 validation and cleaning UI.

### 4.1 — Mapping suggestions and confirmation [x]

**Goal:** Suggest canonical sales fields from the persisted profile/schema, let the owner
review or edit those suggestions, and save only an explicit owner-confirmed mapping.

**Steps:**

- [x] Define the canonical mapping contract for date, revenue, quantity, unit price,
      order ID, product, category, and region, including nullable fields and suggestion
      confidence/reasons.
- [x] Implement deterministic alias/type-based suggestions without changing source
      values or treating a suggestion as confirmed.
- [x] Add owner-scoped read and confirmation endpoints; validate that mapped columns
      exist in the dataset and reject duplicate source-column assignments.
- [x] Persist the confirmed mapping in `datasets.column_mapping` with a stable schema
      version and confirmation timestamp; preserve empty/unmapped fields explicitly.
- [x] Add focused tests for aliases, inferred-type fallback, ambiguous/no-match
      suggestions, invalid columns, duplicate assignments, ownership isolation, and
      readback after confirmation.
- [x] Run the fast backend test/lint/format checks, update this record, and commit
      only 4.1. Do not start cleaning logic or UI in this slice.

**Files involved:** `backend/app/services/mapping.py`, `backend/app/schemas/mapping.py`,
`backend/app/db/repositories/datasets.py`, `backend/app/api/endpoints/mapping.py`,
`backend/app/main.py`, `backend/app/core/errors.py`, `backend/tests/test_mapping.py`,
`PROGRESS.md`, and README/API documentation only if the final route changes require it.

**Acceptance criteria:**

- A dataset owner can read deterministic suggestions for all canonical fields.
- Suggestions expose confidence and a safe reason, but are not persisted as confirmed
  until the owner submits a mapping.
- A confirmed mapping is owner-scoped, rejects unknown/duplicate source columns, and
  round-trips from the database with explicit nulls for unmapped fields.
- Another user receives the standard not-found response and learns nothing about the
  dataset or its mapping.
- Raw upload bytes, Parquet artifacts, profile values, and dataset versions are not
  modified by mapping confirmation.

**Tests/checks:** `uv run --locked --offline pytest tests/test_mapping.py`, Ruff,
backend format check, and `make test` if the focused checks pass.

**Risks:** Alias matching can be ambiguous; the service must return low-confidence or
null suggestions rather than silently choosing a conflicting column. Mapping is
metadata only and must not begin cleaning or type conversion.

**Needed from the user:** Nothing for the local implementation. No migration is needed
because `datasets.column_mapping` already exists; no remote database operation is
performed.

### 4.2 — Deterministic cleaning functions [x]

**Goal:** Implement pure, tested transformations for whitespace, column names, explicit
date/number parsing, duplicates, and missing-value policies without applying changes.

**Steps:**

- [x] Define operation schemas, parameters, affected row/cell counts, and quarantine
      outputs.
- [x] Implement pure transformations against Parquet tables with stable ordering and
      JSON-safe summaries.
- [x] Cover key-column safeguards, anomaly labels, parse failures, and outlier policy.
- [x] Add hand-calculated transformation fixtures and tests.

**Files involved:** `backend/app/services/cleaning.py`, schemas, tests, and shared
serialization helpers.

**Acceptance criteria:** Same input and rules produce the same preview; no operation
silently deletes outliers or fills key columns.

**Tests/checks:** Focused cleaning tests, Ruff, format check, and `make test`.

**Risks:** Implicit coercion could change values; all parsing formats and missing-value
policies must be explicit.

**Needed from the user:** Nothing for the offline deterministic implementation.

**Latest local verification:** Added typed cleaning rules and pure Arrow-table
transformations for whitespace trimming, snake-case header normalization, explicit
date/number parsing, duplicate and IQR-outlier flagging, and explicit missing-value
policies. Parse failures can be quarantined with source-row reasons; key-column
fills are blocked unless an approved apply path opts in; outliers are never
deleted. Focused cleaning tests pass (6 tests), `make lint` passes, and `make test`
passes with 131 backend tests and 20 frontend tests. The implementation is
committed on `feature/dev`; Phase 4.3 is next.

### 4.3 — Cleaning preview, approval, and apply API [x]

**Goal:** Expose a two-step preview/apply flow with explicit approval for high-impact
operations and safe run lifecycle behavior.

**Steps:**

- [x] Add preview request/response contracts and owner-scoped preview persistence.
- [x] Add `POST /datasets/{id}/cleaning-previews` with no data mutation.
- [x] Add `POST /cleaning-previews/{id}/apply` with approval requirements and run IDs.
- [x] Add failure, retry, interruption, and artifact cleanup behavior.
- [x] Add API tests for ownership, no-op previews, high-impact approval, and failures.

**Files involved:** cleaning endpoints, models/repositories, run tasks, schemas, tests,
and a migration only if the existing schema cannot support the preview lifecycle.

**Acceptance criteria:** Preview never mutates the raw or cleaned artifact; apply is
blocked without required approval and returns a safe tracked run.

**Tests/checks:** Focused API/run tests, migration checks if needed, and `make test`.

**Risks:** Background work can be interrupted; stale states must be visible and retryable.

**Needed from the user:** Explicit authorization before any remote migration.

**Latest local verification:** Added persisted cleaning previews through the existing
`runs` and `analysis_results` tables, owner-scoped preview readback, explicit
high-impact approval, tracked cleaning runs, immutable cleaned Parquet versions,
operation audit rows, and cleanup on failed apply. Focused API tests pass (4 tests);
backend Ruff passes. No remote migration or Supabase operation was performed.

### 4.4 — Versioning and audit log [x]

**Goal:** Save applied cleaning as a new Parquet dataset version with parent linkage and
complete operation metadata.

**Steps:**

- [x] Persist operation type, parameters, affected counts, approver, timestamps, and
      source/result references.
- [x] Create cleaned versions with `parent_version_id` while leaving raw v1 immutable.
- [x] Add version-history readback and deletion/rollback-safe behavior.
- [x] Test exact audit and raw-byte immutability.

**Files involved:** models/migrations, repositories, run tasks, schemas, endpoints, tests,
and setup documentation.

**Acceptance criteria:** Every applied change is inspectable and linked to the exact
source version and approval.

**Tests/checks:** Focused persistence tests, migration static checks, and `make test`.

**Risks:** Partial writes can orphan artifacts; metadata and storage writes need cleanup.

**Needed from the user:** Explicit authorization before any remote migration.

**Latest local verification:** Added owner-scoped `GET /datasets/{id}/versions`
and `GET /datasets/{id}/versions/{version_id}/audit` readback with no migration:
the audit response reports the exact source version, preview ID, approval flag,
approver, tracked run, and one ordered operation record per applied change.
Previews can now target an explicit owned `source_version_id`, which keeps raw v1
usable for a fresh branch after later cleanings exist. Audit rows are stamped in
plan order by one microsecond so readback is deterministic when the database clock
would tie rows in one transaction. Six new API tests cover history ordering and
latest flags, exact preview-to-audit equality, raw-version audits, cross-user
isolation, missing auth, historical branching, raw Parquet byte immutability, and
failed applies writing no version or audit rows. `make test` passes with 141
backend tests and 24 frontend tests; Ruff lint, format check, and migration static
checks pass. Rollback is documented as immutable restore-as-new-version in
`docs/DECISIONS.md`; no remote database operation was performed.

### 4.5 — Validation and cleaning UI [~]

**Goal:** Build the reference-first mapping/cleaning/validation workflow with before/after
previews, approval controls, version history, and real backend states.

**Steps:**

- [x] Inspect matching `UI/` references and `docs/DESIGN.md` before frontend edits.
- [x] Add mapping editor and confirmation state from the 4.1 API.
- [x] Add cleaning review, before/after diff, approval dialog, and validation status.
- [x] Add loading, empty, error, interrupted, session-expired, and mobile states.
- [x] Add component/API tests for the four screens and their API clients.
- [!] Compare rendered mapping, cleaning, validation, and versions routes with the
  supplied desktop/mobile screenshots. The routes build and were reviewed against
  the references, but this workspace has no configured authenticated browser or
  headless screenshot runtime.
- [x] Backend contracts for the screens: bounded before/after preview samples and
      a deterministic owner-scoped `GET /api/v1/datasets/{dataset_id}/validation`
      endpoint. No migration was added.

**Files involved:** reference assets, frontend feature/routes/API clients/tests, and
`README.md` only for final route documentation.

**Acceptance criteria:** The user can inspect and explicitly approve each applicable
change; raw v1 is visibly immutable and no prototype values are presented as real data.

**Tests/checks:** Frontend lint, type-check, format, tests, production build, and manual
reference comparison.

**Risks:** Prototype controls may imply behavior not yet backed by the API; keep future
features disabled until their backend contracts exist.

**Needed from the user:** Authenticated browser/session access for live screenshot and
interaction verification.

**Phase 4 plan log:** 2026-10-23 — Planned all five sub-phases before implementation;
4.1 was implemented as the first active slice. Verification on 2026-10-23:
`make test` passed with 121 backend tests and 20 frontend tests; backend Ruff and
format checks also passed. No cleaning logic, UI, migration, or remote database
operation was started.

**Phase 4.5 implementation log:** 2026-10-30 — Implemented the reference-matched
columns, cleaning, validation, and versions screens under the shared dataset shell,
with typed API clients, loading/empty/error/not-ready/session-expired states, a
preview-built cleaning plan, before/after samples, an explicit high-impact approval
gate, run polling, lineage, and per-version audit readback. Backend additions were
bounded to evidence: at most five JSON-safe before/after samples per preview
operation and an owner-scoped read-only validation endpoint with five deterministic
checks. No migration or remote database operation was performed. `make test` passes
with 150 backend tests and 41 frontend tests; frontend lint, type-check, Prettier,
production build, backend Ruff, format, and migration static checks pass. The only
open item is authenticated desktop/mobile screenshot comparison, which needs a
browser session not present in this workspace.

## Phase 5 — Deterministic analytics and KPI library

**Goal:** Implement documented, versioned, deterministic sales KPIs, comparisons, grouping, contribution, and the non-LLM metrics endpoint.

**Gate:** Every KPI has a documented formula and passing tests.

**Planned sub-phases:** 5.1 KPI definitions and fixtures; 5.2 deterministic KPI service; 5.3 period comparison, grouping, time series and contribution; 5.4 persisted typed metrics API; 5.5 edge-case verification and phase gate.

**Scope decisions (user-confirmed 2026-10-30):**

- Phase 5 is backend and documentation only; charts and dashboards remain Phase 6.
- Returns and negative values are net-included by default and flagged in warnings and assumptions; the caller may request exclusion explicitly.
- Mixed currency blocks revenue and average order value only; units sold and order count still return.
- Metrics read the latest immutable version by default, falling back to raw version 1; an explicit `version_id` overrides.
- No database migration is expected: `runs` already supports the `analysis` type and `analysis_results` stores typed payloads.

### 5.1 — KPI definitions and hand-calculated fixtures [x]

**Goal:** Document every v1 KPI formula, policy and edge case before writing runtime code,
and add deterministic fixtures whose expected values are calculated by hand.

**Steps:**

- [x] Write `docs/KPI_DEFINITIONS.md` v1: revenue (total column, else quantity x
      unit price), units sold, order count, average order value; metric version numbers;
      required mapped fields; returns/refunds/negative-quantity policy; mixed-currency
      rule; percent-change and contribution formulas; zero-baseline, new/vanished group,
      null, duplicate-row and date-anchor rules; rounding and precision.
- [x] Record the phase-5 scope decisions in `docs/DECISIONS.md`, including the
      limitation that cancelled orders cannot be detected without a status column.
- [x] Add `backend/tests/phase5_fixtures.py` with a synthetic sales CSV, a
      group-shift CSV, a mixed-currency CSV, a missing-fields CSV, and expected
      KPI/comparison/contribution values derived by hand.
- [x] Add fixture checks that independently recompute the expected totals with
      `Decimal` arithmetic so a wrong hand calculation fails the test.
- [x] Run the fast backend checks, update this record, and commit only 5.1.

**Files involved:** `docs/KPI_DEFINITIONS.md`, `docs/DECISIONS.md`,
`backend/tests/phase5_fixtures.py`, `backend/tests/test_analytics_fixtures.py`,
`PROGRESS.md`.

**Acceptance criteria:** every KPI has one documented formula and version; every
fixture value has a hand-derived expected result; the limitation list is explicit.

**Tests/checks:** `make -C backend lint`, `make -C backend format`,
`uv run --locked --offline pytest tests/test_analytics_fixtures.py`.

**Risks:** a fixture that encodes an implementation mistake instead of the spec;
the independent Decimal recomputation and the written derivation comments mitigate it.

**Needed from the user:** none.

### 5.2 — Deterministic KPI service [x]

**Goal:** Implement the four v1 KPIs over an immutable Parquet version with explicit
coercion, policies, warnings and assumptions, without touching raw data.

**Steps:**

- [x] Add `backend/app/services/analytics.py` with a version constant, canonical
      field resolution, deterministic date/number/currency parsing, and the four KPI
      calculations using `Decimal` arithmetic.
- [x] Implement the returns policy (`net` default, `exclude` optional) with counts
      of negative revenue/quantity rows and zero-revenue rows surfaced as warnings.
- [x] Implement mixed-currency detection on revenue or unit price values and mark
      only revenue-dependent metrics unavailable with `MIXED_CURRENCY`.
- [x] Return missing mapped fields as unavailable metrics with a `missing_fields`
      list instead of inventing values or failing the whole query.
- [x] Add focused tests for hand-verified values, null/duplicate/negative handling,
      native and text cell types, single and mixed currency, missing fields, and
      repeated-call determinism.
- [x] Run the backend checks, update this record, and commit only 5.2.

**Files involved:** `backend/app/services/analytics.py`,
`backend/app/schemas/analytics.py`, `backend/tests/test_analytics.py`,
`backend/tests/phase5_fixtures.py`, `PROGRESS.md`.

**Acceptance criteria:** the four KPIs match the documented formulas for every
fixture; no metric value is invented; results are deterministic for identical input.

**Tests/checks:** `make -C backend lint`, `make -C backend format`, focused pytest,
then the full backend suite.

**Risks:** text values from CSV materialization and native Excel types need one
coercion path; currency symbols may be ambiguous, so raw tokens are reported rather
than guessed.

**Needed from the user:** none.

### 5.3 — Period comparison, grouping, time series and contribution [x]

**Goal:** Add explicit and anchored-relative periods, dimension grouping, bounded
time series, and contribution with zero-baseline and new/vanished group handling.

**Steps:**

- [x] Implement absolute and relative ranges anchored to the dataset maximum date,
      with the anchor returned; support `offset` so "previous six months" is expressible.
- [x] Reject invalid or overlapping comparison periods unless overlap is explicitly
      allowed; reject ranges with no valid parsed dates.
- [x] Implement group-by category/product/region with a top-20 bound plus an
      "other" bucket, and day/week/month series bounded to 500 buckets.
- [x] Implement percent change with `null` and a `zero_baseline` reason when period A
      is zero; implement contribution percentages and suppress them when the total delta
      is near zero (`max(0.01, 1% of |period A total|)`), showing absolute deltas.
- [x] Mark new and vanished groups explicitly while keeping their contribution
      percentages when the total delta is usable.
- [x] Add hand-calculated tests for comparison, contribution, zero baseline, zero
      total delta, new/vanished groups, group bounds and time-series boundaries.
- [x] Run the backend checks, update this record, and commit only 5.3.

**Files involved:** `backend/app/services/analytics.py`,
`backend/app/schemas/analytics.py`, `backend/tests/test_analytics.py`,
`backend/tests/phase5_fixtures.py`, `PROGRESS.md`.

**Acceptance criteria:** every comparison, group and contribution value matches the
documented rules; ambiguous periods are rejected rather than silently reinterpreted.

**Tests/checks:** `make -C backend lint`, `make -C backend format`, focused pytest,
then the full backend suite.

**Risks:** relative-range boundaries are easy to get wrong; the spec fixes the
inclusive/exclusive rules and the fixtures pin them.

**Needed from the user:** none.

### 5.4 — Persisted typed metrics API [x]

**Goal:** Expose the non-LLM `POST /api/v1/datasets/{dataset_id}/metrics/query`
endpoint with typed JSON, owner-scoped version selection and persisted results.

**Steps:**

- [x] Add request/response schemas with bounded metrics, filters, groups, buckets
      and range options; unknown fields are rejected.
- [x] Add an owner-scoped analytics repository that resolves the latest or explicit
      version and persists one succeeded `analysis` run plus one `analysis_results`
      row (`result_type="metrics_query"`).
- [x] Implement the endpoint: 404 for an unowned dataset or version, 409 when the
      Parquet artifact is not ready, 200 with typed unavailable metrics for missing
      fields or mixed currency, and the standard error envelope otherwise.
- [x] Return the resolved version, anchor date, date range, filters, assumptions,
      warnings, missing fields, metric version and `result_id`.
- [x] Add endpoint tests for happy path, persistence readback, two-user isolation,
      explicit version, not-ready artifact, invalid ranges and repeated-query equality.
- [x] Update `README.md` route documentation, run the checks, and commit only 5.4.

**Files involved:** `backend/app/schemas/analytics.py`,
`backend/app/db/repositories/analytics.py`,
`backend/app/api/endpoints/metrics.py`, `backend/app/main.py`,
`backend/tests/test_metrics_api.py`, `README.md`, `PROGRESS.md`.

**Acceptance criteria:** the endpoint returns only persisted, deterministic values;
another user's dataset or version is not revealed; each successful query is stored.

**Tests/checks:** `make -C backend lint`, `make -C backend format`, focused pytest,
full `make test`.

**Risks:** persistence per query grows the results table; retention stays a Phase 9
concern, and the bounded request shape keeps each payload small.

**Needed from the user:** none.

### 5.5 — Edge-case verification and phase gate [x]

**Goal:** Prove the KPI library against the documented edge cases and record the
phase-gate evidence.

**Steps:**

- [x] Add edge-case fixtures/tests for empty periods, zero orders, zero baseline,
      all-negative data, single row, duplicate rows, leap day, max buckets, unparseable
      dates/numbers and unmapped required fields.
- [x] Add a determinism check that strips identifiers/timestamps and compares two
      identical queries, plus a row-cap performance sanity check.
- [x] Run `make test` and every Phase 5 gate check; record actual output.
- [x] Update `PROGRESS.md` status, overview and log; commit the verification slice.
- [x] Report the gate condition by condition and ask before pushing.

**Files involved:** `backend/tests/test_analytics.py`,
`backend/tests/test_metrics_api.py`, `backend/tests/phase5_fixtures.py`,
`PROGRESS.md`, `README.md`.

**Acceptance criteria:** every documented KPI and edge case has a passing test; the
gate report cites real command output.

**Tests/checks:** `make test`, plus the focused analytics suites.

**Risks:** browser or hosted-service verification is not part of this gate; no live
data or remote system is touched.

**Needed from the user:** none for the offline gate.

## Phase 6 — Dashboards, reports and exports

**Goal:** Render only validated persisted analytics results in a saved, reloadable dashboard; provide a document-style report view; and create formula-safe CSV/HTML exports downloaded through short-lived signed URLs.

**Gate:** A reloaded dashboard shows values identical to the analytics API output.

**Planned sub-phases:** 6.1 dashboard specification schema and validator; 6.2 owner-scoped dashboard CRUD API; 6.3 reference-first dashboard workspace and builder; 6.4 saved dashboard view with charts and accessible data tables; 6.5 report read endpoint and reports page; 6.6 formula-safe CSV/report exports and short-lived signed URLs; 6.7 accessibility, security audit and Phase 6 gate.

**Scope decisions for this phase:**

- The dashboard specification is versioned (`spec_version: 1`) and allows only four widget types: KPI card, line chart, bar chart, and table. It references persisted `analysis_results` rows with `result_type = "metrics_query"`; it never stores copied metric numbers and never recomputes values in the browser.
- The builder may call the existing `POST /api/v1/datasets/{dataset_id}/metrics/query` to create a persisted result, then saves its `result_id` in the spec. Loading a dashboard resolves those stored payloads server-side, so a reload cannot drift from the analytics output.
- A dashboard has at most 12 widgets. References must belong to the dashboard's dataset and owner. A valid spec may reference an unavailable metric (for example mixed currency); the widget renders the stored reason instead of a number.
- Reports are composed from a saved dashboard's persisted results plus the stored quality profile. Findings/recommendations are an explicitly labeled empty placeholder until Phase 8; Phase 6 must not invent them.
- Exports are CSV of a chosen immutable dataset version and a deterministic HTML report. PDF is deferred; the PRD permits HTML. Both are written to the private `exports` bucket and downloaded through a short-lived signed URL.
- Formula injection is prevented for CSV headers and cells beginning with `=`, `+`, `-`, or `@` by prefixing an apostrophe. Quoting, embedded commas/newlines, Unicode, and nulls are handled deterministically.
- No migration is planned. The existing `dashboards` and `exports` tables, `analysis_results`, `datasets`, `dataset_versions`, and `profiles` coverage are sufficient. Export kind and filename are derived server-side and are not returned as storage paths.
- The PRD API outline has no direct dashboard create/update route. This phase adds two additive routes, `POST /api/v1/projects/{project_id}/dashboards` and `PUT /api/v1/dashboards/{dashboard_id}`, plus a read-only report route; no existing route or contract changes. The user must confirm this additive API decision before 6.2.
- The local storage adapter cannot produce provider-signed URLs. For local development and tests, the API issues an HMAC-signed, expiring capability URL and validates it on a public download route. Supabase mode uses a real Storage signed URL. No capability token or storage path is logged.
- Recharts is the chart library named by the PRD and is installed only when the dashboard view needs it (6.4), with the lockfile committed in the same slice.
- Carried evidence gaps: Phase 3.4 and the authenticated screenshots for 3.3/4.5 remain open. Phase 6 will not claim those as complete, and its own screenshot comparison will be recorded honestly if no authenticated browser is available.

### 6.1 — Dashboard specification schema and validator [x]

**Goal:** Define the versioned dashboard JSON contract and prove that every widget can be validated against persisted analytics results before anything is stored or rendered.

**Steps:**

- [x] Write `docs/DASHBOARD_SPEC.md` v1: spec version, title/dataset/widget bounds, the four widget types, required fields per type, supported metric/dimension/granularity references, table-alternative mapping, date-range/anchor/filter context, unavailable-value behavior, and stable validation error codes.
- [x] Add Pydantic request/response models with `extra="forbid"`, a bounded widget list (maximum 12), unique widget IDs, bounded titles, and explicit chart-type-to-data-shape rules.
- [x] Add a pure validator that loads the referenced owner-scoped `analysis_results` rows in one bounded query, rejects foreign/missing results, rejects a result from another dataset, and checks that the requested metric, series, group block, and comparison block actually exist in the stored payload.
- [x] Return a normalized spec plus a per-widget resolution summary (result ID, metric, unit, available flag, reason code, context) without copying or editing any stored number.
- [x] Add stable error codes for invalid spec shape, unknown widget type, duplicate widget ID, too many widgets, foreign/missing result, dataset mismatch, unsupported metric, and missing series/group data.
- [x] Add hand-built tests for valid KPI/line/bar/table specs, extra/unknown fields, bounds, duplicate IDs, foreign result, cross-dataset result, unavailable metric, missing series/groups, unknown metric, and deterministic normalization.

**Files involved:** `docs/DASHBOARD_SPEC.md`, `backend/app/schemas/dashboards.py`, `backend/app/services/dashboards.py`, `backend/app/db/repositories/dashboards.py`, `backend/app/core/errors.py`, `backend/tests/test_dashboard_spec.py`, and `PROGRESS.md`.

**Acceptance criteria:**

- A spec referencing only owned, same-dataset persisted result IDs validates and normalizes deterministically.
- A spec that names a metric or data block absent from the persisted payload is rejected with a stable error, not silently rendered.
- Another user's result, a missing result, or a result from another dataset produces the standard not-found/validation envelope and reveals nothing.
- The validator never mutates the stored result payload and never computes a metric value.

**Tests/checks:** `uv run --locked --offline pytest tests/test_dashboard_spec.py`, backend Ruff lint/format, and root `make test`.

**Risks:** The metrics payload has several optional blocks; the validator must map each widget type to the exact block and must not treat an unavailable metric as a missing field. Spec growth must stay bounded.

**Needed from the user:** Nothing for this offline backend slice.

**Latest verification:** `uv run --locked --offline pytest tests/test_dashboard_spec.py -q` passes with 20 tests. The suite covers all four widget types, unavailable metrics, missing/foreign/cross-dataset results, non-metrics results, duplicate widget IDs, missing metric/series/group/comparison blocks, shape and bound rejections, title/ID normalization, and repeated-validation determinism. `make test` passes with 214 backend tests and 41 frontend tests; backend Ruff lint/format and migration static checks pass. No endpoint, migration, or remote operation was added.

### 6.2 — Owner-scoped dashboard CRUD API [x]

**Goal:** Persist, list, reload, update, and delete validated dashboards behind the existing JWT and project-owner boundary, returning only backend-resolved widget data.

**Steps:**

- [x] Add SQLAlchemy `Dashboard` mappings for the existing `dashboards` table and an owner-scoped repository with project/dataset joins.
- [x] Add `POST /api/v1/projects/{project_id}/dashboards` to validate and save a spec, `GET /api/v1/projects/{project_id}/dashboards` for bounded newest-first summaries, `GET /api/v1/dashboards/{dashboard_id}` for the spec plus resolved widget data, `PUT /api/v1/dashboards/{dashboard_id}` for a validated update, and `DELETE /api/v1/dashboards/{dashboard_id}`.
- [x] Revalidate the spec on read as well as write, and return an explicit unavailable widget state if a referenced result can no longer be resolved rather than a stack trace.
- [x] Verify that the project, dataset, and every referenced result are owned by the caller; another user's project, dataset, dashboard, or result returns the standard 404 envelope.
- [x] Return dashboard metadata (title, dataset name, created/updated timestamps, widget count) and the resolved per-widget data, but never raw storage paths, service credentials, or an unbounded result payload.
- [x] Add API tests for create/list/load/update/delete, ordering, title and spec validation, duplicate widget IDs, foreign result, cross-dataset result, two-user isolation, missing resources, and exact reload equality with the persisted metrics payload.
- [x] Document the additive routes and the reload contract in `README.md`.

**Files involved:** `backend/app/db/models.py`, `backend/app/db/repositories/dashboards.py`, `backend/app/api/endpoints/dashboards.py`, `backend/app/schemas/dashboards.py`, `backend/app/services/dashboards.py`, `backend/app/main.py`, `backend/app/core/errors.py`, `backend/tests/test_dashboards_api.py`, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- An owner can save a validated dashboard and reload it with widget values exactly equal to the stored metrics payload values.
- List/load/update/delete are owner-scoped; another user receives 404 for every dashboard operation and learns nothing about it.
- Invalid or stale specs fail safely with an actionable error; no partial dashboard row is written.
- No response exposes a storage path, credential, stack trace, or unbounded dataset content.
- No migration is added because the existing `dashboards` table supports the contract.

**Tests/checks:** focused dashboard API tests, Ruff lint/format, `python3 scripts/check_migration.py`, and root `make test`.

**Risks:** Revalidating on read can make a saved dashboard fail after a referenced result is deleted. The chosen behavior is an explicit unavailable widget, not silent substitution or a fabricated zero.

**Needed from the user:** The additive create/update routes were confirmed on 2026-10-31. No remote database operation is required.

**Latest verification:** Focused dashboard suites pass with 26 tests (20 spec + 6 API). The API suite covers create/reload equality, bounded newest-first listing, update, delete, normalized titles/specs, persisted metrics values, two-user isolation for every route and input, foreign result/dataset rejection, invalid title, missing auth, missing project, deleted-result unavailable rendering, invalid stored payload, and stable error codes. `make test` passes with 220 backend tests and 41 frontend tests; Ruff lint/format and migration static checks pass. No migration or remote database operation was performed.

### 6.3 — Reference-first dashboard workspace and builder [x]

**Goal:** Build the project dashboard list and a real builder at `/projects/{project_id}/dashboards` that creates persisted metric results and saves a validated dashboard spec, matching the supplied reference without prototype-only controls.

**Reference-first requirement:** Before editing frontend files, inspect `UI/insightflow_ai_dashboards/code.html` and `screen.png`, `UI/insightflow_ai_analysis/code.html` and `screen.png` for widget/filter patterns, `UI/calm_editorial_intelligence/DESIGN.md`, `UI/UI.md`, and `docs/DESIGN.md`. Reuse the existing workspace shell and Tailwind tokens; do not copy CDN scripts, fake sync labels, drag libraries, or illustrative values.

**Steps:**

- [x] Add typed frontend clients for dashboard list/create/load/update/delete and reuse the existing metrics client, preserving the error envelope, request ID, and session-expiry behavior.
- [x] Add the protected project-scoped dashboard route with safe redirects and a workspace entry point; show real saved-dashboard cards with title, widget count, dataset, and last-updated time.
- [x] Build loading skeletons, empty state with one primary `New dashboard` action, error state with next step/request ID, and session-expired state.
- [x] Build the builder: title, dataset selection, widget type (KPI/Line/Bar/Table), metric, optional group-by, granularity, comparison/contribution, and a preview built from the real metrics response. Persist the returned `result_id` in the widget.
- [x] Support add/remove/widget reorder with keyboard-accessible move controls; do not introduce a fake drag-and-drop claim. Save creates or updates a dashboard through the API.
- [x] Show unavailable metrics and warnings from the stored response instead of a number or a fabricated chart.
- [x] Add client/component tests for request construction, empty/loading/error states, widget preview, save/update payloads, invalid-title handling, session expiry, and keyboard reorder.
- [x] Run frontend lint, type-check, formatting, tests, production build, and root `make test`; compare the rendered layout with the reference at desktop and mobile widths where a browser is available, and record any gap.

**Files involved:** `frontend/src/app/projects/[projectId]/dashboards/`, `frontend/src/features/dashboards/`, `frontend/src/lib/api/dashboards.ts`, the existing workspace shell/navigation, frontend tests, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- A signed-in project owner can open the dashboards route, see only their saved dashboards, and create a new one from real metrics results.
- Every preview number and label comes from a FastAPI response; no illustrative dashboard value is presented as real.
- Save and update call the validated API and surface loading/success/error/session-expired states.
- Widget editing is keyboard usable, has visible focus states, and does not depend on a prototype-only drag interaction.
- The page matches the reference hierarchy and calm editorial visual language at desktop and compact widths.

**Tests/checks:** frontend lint, type-check, `format:check`, Vitest, production build, root `make test`, and the reference comparison noted above.

**Risks:** The reference shows automatic sync, AI activity, and drag reordering; those are not backed by Phase 6 APIs and must not be mocked. The builder creates multiple persisted metric results; each must be explicit and bounded.

**Needed from the user:** Nothing for local implementation. An authenticated browser is needed only to close the screenshot-comparison evidence gap.

**Latest verification:** Added the owner-scoped `GET /api/v1/projects/{project_id}/datasets` list needed for dataset selection, with bounded pagination and project-owner isolation. The dashboards route now lists saved dashboards, restores an existing spec, runs one explicit metrics query per added widget, previews only returned values/warnings/unavailable reasons, supports keyboard move controls, and creates or updates the validated spec. Frontend suites pass with 70 tests; backend passes 222 tests. `make test`, Ruff, Prettier, TypeScript, ESLint, migration static checks, and the production Next.js build all pass. No migration or remote database operation was performed. Authenticated desktop/mobile screenshot comparison remains an environment gap, so the layout was verified against the reference hierarchy and the rendered static markup rather than a signed-in browser.

### 6.4 — Saved dashboard view with charts and accessible data tables [x]

**Goal:** Render `/dashboards/{dashboard_id}` from persisted data with KPI cards, Recharts line/bar charts, tables, and a real data-table alternative for every chart.

**Reference-first requirement:** Inspect `UI/insightflow_ai_executive_growth_retention_dashboard/code.html` and `screen.png`, `UI/insightflow_ai_dashboards/code.html` and `screen.png`, `UI/calm_editorial_intelligence/DESIGN.md`, and `docs/DESIGN.md` before implementation.

**Steps:**

- [x] Add `recharts` with `npm install` and commit the updated `package-lock.json` in the same slice.
- [x] Add the protected `/dashboards/[dashboardId]` route and typed load call; keep safe redirects and session-expiry handling.
- [x] Render the dashboard header with serif title, dataset/version, date range, anchor date, last-updated time, active filters, metric version, warnings, and assumptions.
- [x] Render KPI cards from persisted metric values and units; show the stored unavailable reason when a metric cannot be calculated.
- [x] Render line widgets from persisted series buckets and bar widgets from persisted group items. Use Recharts only as a view layer over already-persisted numbers.
- [x] Add a real `View as table` / `View as chart` toggle for every chart with an accessible table alternative, keyboard operation, and the same values.
- [x] Add table widgets for persisted group/comparison data, with bounded rows, sticky headers, horizontal scroll, and no raw-row leakage.
- [x] Match the reference typography, palette, spacing, single-primary-action hierarchy, reduced-motion behavior, and responsive two-column/compact layout without copying fake live-sync labels or sample values.
- [x] Add tests for loading/empty/error states, KPI unavailable rendering, chart/table toggle presence and table values, table bounds, and no fabricated values.
- [x] Run frontend lint, type-check, formatting, tests, production build, and root `make test`; compare with the reference at desktop and mobile widths where possible.

**Files involved:** `frontend/src/app/dashboards/[dashboardId]/`, `frontend/src/features/dashboards/` chart/table components, `frontend/src/lib/api/dashboards.ts`, `frontend/package.json`, `frontend/package-lock.json`, tests, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- A saved dashboard reloads with KPI/chart/table values exactly equal to the persisted analytics payload, including units and unavailable reasons.
- Every chart has a working accessible table alternative with identical values.
- Date range, anchor date, filters, version, warnings, and assumptions are visible.
- No chart recomputes, smooths away, or invents values; empty and unavailable states are explicit.
- The view is usable at compact widths and with keyboard navigation.

**Tests/checks:** frontend lint, type-check, `format:check`, Vitest (84 frontend tests), production build, root `make test` (222 backend, 84 frontend), and reference comparison where a browser is available.

**Risks:** Recharts must not introduce nondeterministic animation that changes displayed values; animation is presentation only, and reduced-motion must disable it. Large group/series results are already bounded by the metrics API.

**Needed from the user:** Nothing for local implementation; authenticated browser access only for screenshot evidence.

### 6.5 — Report read endpoint and reports page [x]

**Goal:** Provide a deterministic, document-style report for a saved dashboard using persisted KPIs, quality notes, limitations, and an explicit empty findings placeholder, then render it at `/projects/{project_id}/reports`.

**Reference-first requirement:** Inspect `UI/insightflow_ai_reports_export/code.html` and `screen.png`, `UI/insightflow_ai_analysis/code.html`, `UI/calm_editorial_intelligence/DESIGN.md`, and `docs/DESIGN.md` before frontend edits.

**Steps:**

- [x] Add `GET /api/v1/dashboards/{dashboard_id}/report` returning a typed report payload: dashboard/dataset/version metadata, report timestamp, persisted KPI summaries, stored quality-profile notes, filtered warnings/assumptions, and a `findings` list that is explicitly empty with `pending_phase_8` status.
- [x] Compose only from persisted results and the stored profile; do not recompute KPIs and do not generate causal or recommendation text.
- [x] Enforce dashboard/dataset/project ownership and return the standard envelope for missing dashboards, missing profiles, or unreadable artifacts without exposing paths.
- [x] Add the protected project reports route with a saved-dashboard selector (or latest dashboard default), loading/empty/error/session-expired states, and a clear `No findings yet` placeholder.
- [x] Render summary KPI cards, methodology/quality notes, limitations, and the findings placeholder in the calm document layout; one primary export action remains disabled until 6.6 exists.
- [x] Add backend tests for persisted-value equality, profile note mapping, missing profile, two-user isolation, empty findings, and no fabricated text; add frontend state tests.
- [x] Run backend and frontend checks plus root `make test`.

**Files involved:** `backend/app/api/endpoints/reports.py`, `backend/app/schemas/reports.py`, `backend/app/services/reports.py`, `backend/app/db/repositories/dashboards.py`, `backend/app/main.py`, `backend/tests/test_reports.py`, `frontend/src/app/projects/[projectId]/reports/`, `frontend/src/features/reports/`, `frontend/src/lib/api/reports.ts`, tests, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- The report shows KPI values equal to the persisted dashboard result payloads.
- Quality notes come from the stored profile; missing profile data is shown as unavailable, not fabricated.
- Findings are an explicit placeholder that states recommendations arrive in a later phase.
- Another user receives 404 for the dashboard/report and learns nothing.
- The page matches the reference document hierarchy without copying sample insights, confidence scores, or export claims that are not backed by data.

**Tests/checks:** focused backend report tests (6), frontend lint/type-check/format/tests/build, and root `make test` (228 backend, 91 frontend).

**Risks:** The reference report is AI-synthesized and contains invented findings. None of that content may be copied; the production report is facts plus a labeled placeholder.

**Needed from the user:** Nothing for local implementation.

### 6.6 — Formula-safe exports and short-lived signed URLs [x]

**Goal:** Create CSV and HTML report exports through explicit endpoints, store them privately, and return short-lived signed download URLs with formula injection prevented.

**Steps:**

- [x] Add export settings: exports bucket name, signed-URL TTL, local signing secret, and optional public API base URL; add placeholders to `backend/.env.example` without real secrets.
- [x] Extend the storage adapter with signed-URL support: Supabase Storage `createSignedUrl`, and a local HMAC capability URL backed by a public, expiry-validating download route. Keep token signing/verification constant-time and never log tokens or paths.
- [x] Implement a deterministic CSV exporter for an owned dataset version: stable column order, UTF-8, RFC 4180 quoting, null handling, bounded row/size caps, and apostrophe-prefixing for headers/cells beginning with `=`, `+`, `-`, or `@`.
- [x] Implement a deterministic HTML report exporter from the 6.5 report payload with escaped text, persisted values, version/timestamp/limitations, and no external assets or scripts.
- [x] Add `POST /api/v1/projects/{project_id}/exports` with `kind` (`csv` or `report`), dataset/dashboard/version selection, bounded validation, private object write, `exports` row creation, and cleanup on failure.
- [x] Add `GET /api/v1/exports/{export_id}` returning a fresh short-lived signed URL and expiry for an owned export, plus the local capability download route that validates signature and expiry before streaming bytes.
- [x] Build the reports-page export dialog: choose CSV or HTML report, create, show filename/expiry, and provide a download action; cover loading/error/expired/session states. Do not claim Excel or 24-hour sample links.
- [x] Add tests for formula-leading headers/cells, commas/quotes/newlines/Unicode/nulls, row caps, report HTML escaping, ownership isolation, missing objects, expired/tampered tokens, TTL behavior, and absence of storage paths or secrets in responses/logs.
- [x] Document the export routes, formats, limits, and TTL in `README.md`.

**Files involved:** `backend/app/config/settings.py`, `backend/.env.example`, `backend/app/services/storage.py`, `backend/app/services/exports.py`, `backend/app/schemas/exports.py`, `backend/app/db/models.py`, `backend/app/db/repositories/exports.py`, `backend/app/api/endpoints/exports.py`, `backend/app/main.py`, `backend/tests/test_exports.py`, `frontend/src/features/reports/` export dialog, `frontend/src/lib/api/exports.ts`, tests, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- Only an owner can create and retrieve an export; another user receives 404 and learns nothing.
- CSV cells and headers beginning with `=`, `+`, `-`, or `@` are escaped; quoting and Unicode are deterministic.
- The report export contains only persisted values and the labeled findings placeholder.
- Download URLs expire, are not guessable, and reveal no storage path; a tampered or expired token fails safely.
- Failed export writes leave no `exports` row or partial object, and no response exposes a secret or absolute path.

**Latest verification:** Added `Export` mapping for the existing table (no migration), owner-scoped export persistence, deterministic CSV/HTML builders, a shared `build_owned_report` composition, and export create/read/local-download routes. The focused suite covers formula-leading headers/cells, commas/quotes/newlines/Unicode/nulls, latest-version selection, HTML escaping and persisted report values, two-user isolation, missing objects, tampered/expired capability tokens, TTL refresh, failed object writes and database cleanup, row/byte caps, invalid selections, and path/secret non-disclosure. Backend suite passes 240 tests. The reports page now opens an export dialog with HTML/CSV selection, immutable version selection, loading/error/session states, filename and expiry, download, and fresh-link refresh; frontend tests pass 102. Live Supabase signed-URL verification remains a separately authorized integration check.

**Tests/checks:** focused export tests, Ruff lint/format, migration static checks, frontend checks, and root `make test`. Live Supabase signed-URL verification remains a separately authorized integration check.

**Risks:** Large datasets can exceed memory if CSV generation is unbounded; the exporter must enforce row/size caps and fail with an actionable error. A public capability route is intentional and must be limited to signed, expiring export downloads.

**Needed from the user:** A local signing secret only if they want to exercise the local capability URL outside tests (place it in untracked `backend/.env`); Supabase credentials and authorization for live signed-URL verification.

### 6.7 — Accessibility, security audit and Phase 6 gate [x]

**Goal:** Prove the Phase 6 gate with real command output and verify the dashboard, report, and export surfaces are accessible, owner-scoped, and free of fabricated or leaked data.

**Gate result (local): PASSED.** The two-reload value test, protected-route auth tests, CSV formula/expiry gate, full `make test`, frontend checks, production build, and migration static checks all pass. No migration was added. Docker and authenticated-browser checks are recorded as environment gaps, not passes.

**Steps:**

- [x] Run a keyboard/label/focus/reduced-motion audit across the dashboard workspace, builder, saved view, reports page, and export dialog; fix missing labels, focus traps, toggle semantics, table captions, and compact-width overflow.
- [x] Run a security sweep: every new route requires a valid JWT and owner check; two-user tests cover dashboard CRUD, report read, export create/read, and local signed download; no response exposes storage paths, tokens, secrets, or stack traces.
- [x] Add the gate test: create a metrics result, save a dashboard from it, reload twice, and assert every widget value, unit, warning, filter, date range, and unavailable reason exactly equals the persisted `analysis_results` payload.
- [x] Verify CSV formula escaping and signed-URL expiry in the gate run, and confirm no migration was added or applied.
- [x] Run `make test`, all frontend checks, the production build, migration static checks, and `make docker-build` when the Docker daemon is available; record any environment gap honestly.
- [x] Update `README.md`, `docs/DECISIONS.md`, `docs/DASHBOARD_SPEC.md`, and this record; report each gate condition with evidence, mark Phase 6 complete only if all pass, and ask before pushing.

**Gate evidence:**

- `test_phase6_gate_two_reloads_match_persisted_payload_exactly` (dashboard API) asserts two reloads are byte-for-byte identical and every widget's values, units, warnings, filters, date range, assumptions, versions, and unavailable reason equal the stored `analysis_results.payload_json`.
- `test_phase6_gate_csv_formula_escaping_and_signed_url_expiry` (exports) asserts apostrophe escaping for `=`, `+`, `-`, `@` cells and a 403 `EXPORT_LINK_INVALID` after the capability URL expires.
- `test_phase6_gate_dashboard_routes_require_a_valid_token`, `test_phase6_gate_export_routes_require_a_valid_token`, and `test_report_requires_a_valid_token` cover missing-token rejection; existing two-user tests cover foreign dashboard CRUD, report read, export create/read, and local signed download.
- `make test`: 245 backend tests and 102 frontend tests pass, including Ruff, ESLint, TypeScript, Prettier, and migration static checks.
- `python3 scripts/check_migration.py`: passes; `supabase/migrations` still contains only `0001` and `0002`.
- `npm run build --prefix frontend`: production build passes.
- `make docker-build`: not run because the Docker daemon is unavailable in this workspace.
- Authenticated-browser screenshot comparison and live Supabase signed-URL verification remain environment gaps and are not claimed as passes.

**Files involved:** frontend/backend tests, accessibility-related components, `README.md`, `docs/DECISIONS.md`, `docs/DASHBOARD_SPEC.md`, `PROGRESS.md`, and no migration.

**Acceptance criteria:**

- The gate test proves a reloaded dashboard is value-identical to the persisted analytics output.
- All new routes have automated two-user authorization coverage.
- Formula injection, signed-URL expiry, and private-storage boundaries are tested.
- Frontend surfaces are keyboard usable and labeled, and the checks/build pass.
- Any remaining authenticated-browser screenshot gap is reported as a gap, not a pass.

**Tests/checks:** `make test`, frontend lint/type-check/format/tests/build, focused dashboard/report/export suites, `python3 scripts/check_migration.py`, optional `make docker-build`, and the reference comparison where a browser is available.

**Risks:** No authenticated browser is configured in this workspace, so the screenshot gate may remain an explicit evidence gap. The deterministic value gate is fully offline and must still pass.

**Needed from the user:** An authenticated browser/session and configured Supabase environment only for live screenshot and signed-URL verification. No secrets in chat.

## Phase 7 — Agent orchestration and natural-language analysis

**Goal:** Add a bounded, schema-validated, registered-tool orchestrator that coordinates deterministic analytics without applying cleaning.

**Gate:** Supported questions call the right tools, reported values equal deterministic results, and missing data is admitted.

**Planned sub-phases:** 7.1 analysis-plan and tool schemas; 7.2 tool registry, authorization and deterministic tool execution; 7.3 orchestrator loop, LLM adapter, budgets and retries; 7.4 context policy, run/event persistence, analysis API and workspace; 7.5 deterministic evaluation gate and Phase 7 close.

**Scope decisions for this phase:**

- The LLM only plans and explains. Every number in an analysis answer comes from a persisted deterministic tool result, and every numeric claim must reference a `result_id`. The model never computes, estimates, or repairs a metric.
- `apply_cleaning` is not a tool. The registry exposes only the ten PRD tools, and `preview_cleaning` returns a preview artifact; applying stays a user action on the existing approval endpoint.
- `create_dashboard_spec` and `validate_dashboard_spec` produce or check a spec draft against persisted results. They never persist a dashboard. Saving still happens through the user-facing dashboard route or the PRD's `POST /analyses/{analysis_id}/dashboard`.
- Analysis runs reuse the existing `runs` table with `run_type = "analysis"` and the existing `agent_events` table; `analysis_id` is the run ID. This needs no migration. Statuses use the existing `queued`, `running`, `needs_input`, `succeeded`, `failed`, `interrupted` values.
- The three analysis routes are already in the PRD API outline: `POST /api/v1/datasets/{dataset_id}/analyses`, `GET /api/v1/analyses/{analysis_id}`, and `POST /api/v1/analyses/{analysis_id}/dashboard`. No new route family is invented.
- The LLM provider stays behind a small adapter interface so tests run offline against recorded/mocked responses. The adapter targets OpenAI-compatible chat-completions endpoints, so the same code covers Groq, Euri, and a local Ollama server. The user confirmed Groq and Euri keys plus a local Ollama model (`llama3.1:latest`) are available; provider, base URL, model, and key come from server-side settings (`GROQ_*`, `EURI_*`, `OLLAMA_*`, `AGENT_*`). Keys stay in untracked `.env`. The provider is selected per environment; tests never call a live provider.
- Budgets start at the PRD values: 8 tool calls, 60-second wall clock, bounded output tokens per call, and a per-run token cap. Tool results sent back to the model carry aggregates and capped samples only.
- Every step, tool call, retry, and failure is written to `agent_events` with the request ID. Event payloads never contain raw rows, storage paths, tokens, secrets, or stack traces.
- Context policy: dataset text is passed as delimited data, never as instructions. Column names and cell values are untrusted. The workspace shows a notice that selected data is sent to a third-party LLM provider.
- Phase 7 produces no recommendations or causal findings. Those remain Phase 8. An analysis answer states limitations and missing data explicitly.
- Carried evidence gaps remain: Phase 3.4 and the authenticated screenshot comparisons for 3.3/4.5/Phase 6 stay open. Phase 7 will record its own screenshot comparison honestly if no authenticated browser is available.

### 7.1 — Analysis-plan and tool schemas [x]

**Goal:** Define the versioned analysis-plan contract and the input/output schema for every registered tool, so the orchestrator and registry can only exchange validated, bounded data.

**Steps:**

- [x] Write `docs/AGENT_TOOLS.md`: the ten registered tools, their exact inputs and outputs, authorization rules, bounds, the non-callable `apply_cleaning` boundary, budget constants, context policy, and stable error codes.
- [x] Add `backend/app/schemas/agent.py` with `extra="forbid"` models for the analysis plan (`plan_version: 1`, objective, at most 8 steps, each step naming one tool and validated arguments, rationale, required inputs, assumptions, limitations, and an optional clarifying question for `needs_input`).
- [x] Add one bounded input model per tool: `get_schema`, `profile_dataset`, `validate_dataset`, `preview_cleaning`, `calculate_kpi`, `compare_periods`, `group_metric`, `create_dashboard_spec`, `validate_dashboard_spec`, `generate_report`; reuse the existing metric, filter, date-range, cleaning-rule, and dashboard-spec types instead of duplicating them.
- [x] Add typed output models that carry only persisted deterministic data plus `status` (`ok`, `needs_input`, `error`), `summary`, `result_ids`, warnings, and a safe error code/next step; no raw rows, storage paths, or unbounded samples.
- [x] Add the `ToolName` literal and a registry-key contract that excludes `apply_cleaning`; unknown tool names fail schema validation.
- [x] Add stable agent error codes to `backend/app/core/errors.py` for unknown tool, invalid tool input, invalid plan, budget exceeded, timeout, invalid LLM output, needs input, tool failure, and analysis not found, each mapping to the existing envelope.
- [x] Add hand-built tests for valid plans, extra/unknown fields, step and argument bounds, each tool's required/forbidden arguments, unavailable-metric passthrough, `apply_cleaning` rejection, `needs_input` shape, and deterministic serialization.

**Files involved:** `docs/AGENT_TOOLS.md`, `backend/app/schemas/agent.py`, `backend/app/core/errors.py`, `backend/tests/test_agent_schemas.py`, and `PROGRESS.md`.

**Acceptance criteria:**

- Every tool has a strict, bounded input and output schema; unknown fields and unknown tools are rejected.
- The plan schema can represent a supported multi-step analysis and an explicit `needs_input` clarification without inventing data.
- `apply_cleaning` cannot be named by a plan step or tool call.
- Schemas reuse the existing analytics, cleaning, and dashboard types, so tool arguments cannot drift from the deterministic services.
- Nothing in this slice calls an LLM, opens a route, persists a run, or adds a migration.

**Tests/checks:** `uv run --locked --offline pytest tests/test_agent_schemas.py`, backend Ruff lint/format, and root `make test`.

**Risks:** Over-flexible tool arguments would let the orchestrator bypass deterministic validation. Each argument set must stay narrow, and the schema must not accept free-form SQL, Python, or raw-row payloads.

**Needed from the user:** Nothing for this offline schema slice. The provider profiles (Groq, Euri, local Ollama) are settled for 7.3.

**Latest verification:** `uv run --locked --offline pytest tests/test_agent_schemas.py -q` passes with 19 tests covering the ten registered tools, plan bounds and ordering, duplicate-step rejection, `apply_cleaning` rejection, strict extra-field rejection, preview-only cleaning bounds, result status/error/payload rules, persisted `result_id` traceability, unavailable-metric passthrough, bounded cleaning previews, dashboard widget-count consistency, answer evidence rules, request bounds, and all ten stable agent error codes. Backend Ruff lint/format passes, and root `make test` passes with 264 backend tests (245 existing plus the 19 new) and 102 frontend tests. No LLM call, route, run persistence, or migration was added.

### 7.2 — Tool registry, authorization and deterministic tool execution [x]

**Goal:** Execute only registered tools, under the caller's JWT and project ownership, returning persisted deterministic results that already exist elsewhere in the product.

**Steps:**

- [x] Add a tool registry that maps each `ToolName` to a typed handler and its input/output models; the registry is closed and rejects anything not explicitly registered.
- [x] Add an execution context carrying the authenticated user, project, dataset, dataset version, request ID, and remaining budget; every handler re-checks ownership through the existing repositories.
- [x] Implement `get_schema`, `profile_dataset`, and `validate_dataset` over the stored profile, mapping, and validation artifacts, returning bounded summaries only.
- [x] Implement `preview_cleaning` as a preview-only call over the existing cleaning preview service, with bounded rules and no apply path.
- [x] Implement `calculate_kpi`, `compare_periods`, and `group_metric` by calling the deterministic analytics service and persisting `analysis_results`, returning the persisted `result_id` plus the typed metric blocks.
- [x] Implement `create_dashboard_spec`, `validate_dashboard_spec`, and `generate_report` over the existing dashboard validator, report composer, and persisted results, without persisting a dashboard.
- [x] Map tool failures to stable codes and safe next steps; a failed tool never returns a zero, an estimate, or a partially computed number.
- [x] Add two-user authorization tests for every tool, an unknown/unregistered tool test, a preview-never-applies test, and determinism tests that run the same tool twice and compare outputs.

**Files involved:** `backend/app/services/agent_tools.py`, `backend/app/schemas/agent.py`, `backend/app/db/repositories/analytics.py`, `backend/app/core/errors.py`, `docs/AGENT_TOOLS.md`, `backend/tests/test_agent_tools.py`, and `PROGRESS.md`.

**Acceptance criteria:**

- Only the ten registered tools can execute; `apply_cleaning` and any unknown name are rejected before any work happens.
- Every handler enforces ownership; a foreign project, dataset, version, or result returns the standard 404 envelope.
- Metric tools return values equal to the deterministic service and persisted payload, with `result_id` traceability.
- Cleaning previews create no new version and cannot apply.
- Tool failures are safe, typed, and never fabricate a value.

**Tests/checks:** focused agent tool tests, Ruff lint/format, `python3 scripts/check_migration.py`, and root `make test`.

**Risks:** Tool handlers can accidentally duplicate or bypass analytics logic. They must call the existing services rather than reimplement formulas.

**Needed from the user:** Nothing for this offline backend slice.

**Latest verification:** `uv run --locked --offline pytest tests/test_agent_tools.py -q` passes with 24 tests covering the closed ten-tool registry, unknown and `apply_cleaning` rejection, strict argument/step validation without echoing input values, analysis-dataset scope enforcement, two-user 404 isolation for datasets, versions, results, and dashboards, persisted schema/profile/validation reads, persisted KPI/comparison/group results with `result_id` traceability, preview-never-applies (no new dataset version), draft/validation/report composition without dashboard persistence, repeated-run determinism, budget exhaustion, safe `AGENT_TOOL_FAILED` mapping, and 404 propagation. Backend Ruff lint/format passes, and root `make test` passes with 288 backend tests (264 existing plus 24 new) and 102 frontend tests. No LLM call, route, migration, or dashboard persistence was added.

### 7.3 — Orchestrator loop, LLM adapter, budgets and retries [x]

**Goal:** Run one bounded LLM tool-calling loop that plans, calls registered tools, validates every output, and stops safely on budget, timeout, or invalid output.

**Steps:**

- [x] Confirm the provider profiles and add the server-side adapter behind a narrow interface (`plan`/`next_step` and schema-validated structured output): OpenAI-compatible `groq`, `euri`, and local `ollama` (default `http://localhost:11434/v1`, model from `OLLAMA_MODEL`; local mode needs no key). Keys stay in untracked `.env` only.
- [x] Add the single orchestrator loop: build the bounded context, request a plan, validate it, execute steps in order, feed typed tool results back, and finish with a structured answer or `needs_input`.
- [x] Enforce budgets: 8 tool calls, 60-second wall clock, per-call output-token cap, per-run token cap, and a bounded retry policy for transient idempotent reads only.
- [x] Validate every LLM plan and answer against its schema; reject unknown tools, extra fields, unregistered arguments, and numeric claims that do not reference a `result_id`.
- [x] Return `needs_input` with a specific clarifying question when a required column, metric definition, period, or filter is missing or ambiguous, instead of guessing.
- [x] Add offline tests with mocked/recorded LLM responses for a supported question, a missing-column question, an ambiguous metric, a tool failure, a budget overrun, a timeout, malformed JSON, and an attempt to call `apply_cleaning`.
- [x] Add settings for the provider, base URLs, models, token caps, and retry count to `backend/app/config/settings.py` and `backend/.env.example` with placeholders, including `LLM_PROVIDER`, `GROQ_*`, `EURI_*`, and `OLLAMA_*` (Ollama base URL default `http://localhost:11434/v1`).

**Files involved:** `backend/app/services/agent.py`, `backend/app/services/llm.py`, `backend/app/config/settings.py`, `backend/.env.example`, `backend/pyproject.toml`/lockfile only if an SDK is required, `backend/tests/test_agent_orchestrator.py`, and `PROGRESS.md`.

**Acceptance criteria:**

- A supported question produces a valid plan, registered tool calls, and an answer whose numbers equal the persisted tool results.
- Missing or ambiguous input yields `needs_input` with a specific question and no fabricated answer.
- Budget, timeout, invalid-output, and tool-failure paths stop safely with stable codes and no partial numeric answer.
- No test calls a live LLM; the suite is deterministic and offline.
- The LLM cannot call an unregistered tool, apply cleaning, or emit an unsupported number.

**Tests/checks:** focused orchestrator tests with mocked responses, Ruff lint/format, and root `make test`.

**Risks:** Provider-specific tool-calling formats can leak into core logic. Keep the adapter thin and the loop provider-agnostic. Live-provider behavior must be checked manually once, on demand, with a small prompt.

**Needed from the user:** Confirmed — the default provider profile is `ollama`
(local `http://localhost:11434/v1`, `llama3.1:latest`, no key). Keys already
exist in untracked `backend/.env`; no secret in chat.

**Latest verification:** `uv run --locked --offline pytest
tests/test_agent_orchestrator.py -q` passes with 27 offline tests covering a
supported plan/execute/answer run, missing-column and ambiguous-metric
`needs_input`, `apply_cleaning` and unknown-tool rejection before execution,
schema-invalid plans, read-only retry versus no-retry for persisting calls, tool
`needs_input`, tool-call/token/wall-clock budgets, malformed output, transport
failure redaction, fabricated numbers and result IDs, ungrounded numeric
claims, foreign-dataset rejection before any model call, cross-dataset plan
rejection before any write, the answer-draft contract, the `ollama` default
profile, provider key requirements, and the
OpenAI-compatible request/response/error paths through `httpx.MockTransport`.
No test calls a live provider. `backend/pyproject.toml` and `uv.lock` move
`httpx` to runtime dependencies; no SDK was added. The optional live Ollama
smoke check was not run because nothing was listening on
`http://localhost:11434` in this workspace; transport failure is covered
offline and surfaces as a safe `AGENT_TOOL_FAILED`.

Full verification: `make test` passes with 315 backend tests (the previous 288
plus the 27 new orchestrator/adapter tests) and 102 frontend tests, and Ruff
lint/format is clean across `backend/app` and `backend/tests`.

### 7.4 — Context policy, run/event persistence, analysis API and workspace [x]

**Goal:** Persist every analysis run and step, expose the PRD analysis routes behind JWT and ownership, and give users a workspace with honest progress and a third-party-LLM notice.

**Steps:**

- [x] Add a bounded context builder that sends only schema, aggregates, persisted tool results, and small capped samples; dataset text is delimited as data and never treated as instructions.
- [x] Persist the run in `runs` (`run_type = "analysis"`, status transitions, `request_text`, `plan_json`, `summary_json`, `error_code`, timestamps) and every step/tool call/retry in `agent_events` with the request ID; redact paths, tokens, secrets, and raw rows.
- [x] Add `POST /api/v1/datasets/{dataset_id}/analyses`, `GET /api/v1/analyses/{analysis_id}`, and `POST /api/v1/analyses/{analysis_id}/dashboard`, reusing the run status contract and the existing ownership checks.
- [x] Return the structured answer with cited `result_id`s, missing-data notes, limitations, and warnings; another user's analysis returns 404.
- [x] Build the analysis workspace from the matching `UI/` reference: question input, run progress, tool-step list, answer with evidence links, `needs_input` clarification state, failure state, and the third-party LLM notice.
- [x] Add backend and frontend tests for ownership, status transitions, `needs_input`, failure redaction, workspace states, and the dashboard-save handoff.

**Files involved:** `backend/app/services/agent_context.py`, `backend/app/services/agent.py`, `backend/app/db/repositories/runs.py`, `backend/app/db/repositories/analytics.py`, `backend/app/api/endpoints/analyses.py`, `backend/app/schemas/agent.py`, `backend/app/main.py`, `frontend/src/app/projects/[projectId]/analyses/`, `frontend/src/features/analyses/`, `frontend/src/lib/api/analyses.ts`, `README.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- A user can start an analysis and poll it to a terminal state; every step is recorded with the request ID.
- Responses and events expose no raw rows, storage paths, tokens, secrets, or stack traces.
- `needs_input` asks one specific question and does not produce numbers.
- Another user cannot read or continue an analysis (404).
- The workspace matches the reference at desktop and mobile widths and shows honest loading/empty/error states.

**Tests/checks:** focused analysis API and frontend tests, Ruff/ESLint/TypeScript/Prettier, production build, `python3 scripts/check_migration.py`, and root `make test`.

**Risks:** The workspace may imply the agent "knows" more than the tool results. Every displayed number must link to a persisted result, and unavailable data must stay visibly unavailable.

**Needed from the user:** An authenticated browser/session for the reference comparison; otherwise it is recorded as a gap.

**Latest verification:** `uv run --locked --offline pytest
tests/test_analyses_api.py -q` passes with 9 offline tests covering a grounded
create/poll/answer run with request-correlated events, terminal `needs_input`
without an error code, transport and unexpected failure redaction,
another-user/unknown analysis 404s, unready and foreign-version creation,
dashboard handoff success/rejection, and the event sanitizer. The focused
backend analysis/orchestrator/tool/run set passes with 84 tests.
`frontend` passes 120 tests (18 new for the analyses API client and workspace
states), plus ESLint, TypeScript, Prettier, and the production build; the new
`/projects/[projectId]/analyses` route builds as a dynamic route.
`python3 scripts/check_migration.py` passes and no migration was added.

**Full verification:** `make test` passes with 324 backend tests (the previous
315 plus 9 analysis API tests) and 120 frontend tests (the previous 102 plus 18
analysis client/workspace tests). Ruff lint/format, ESLint, TypeScript,
Prettier, the Next.js production build, and the migration static check are
clean.

### 7.5 — Deterministic evaluation gate and Phase 7 close [x]

**Goal:** Prove the Phase 7 gate offline with fixed questions and mocked LLM responses, then record the phase result honestly.

**Steps:**

- [x] Build a fixed evaluation set: a supported KPI question, a period comparison, a grouping question, a missing-column question, an ambiguous metric definition, a flat/empty dataset, a tool failure, and prompt-injection text inside a cell.
- [x] Run the evaluation with mocked/recorded LLM responses and assert tool-selection accuracy, numeric agreement with persisted results, `needs_input` correctness, zero fabricated values, and zero unsupported causal claims.
- [x] Add a UI-state test for each evaluation outcome (answer, needs input, failure) and confirm the third-party notice and evidence links render.
- [x] Document the evaluation method, results, and any live-provider gap in `README.md`, `docs/DECISIONS.md`, `docs/AGENT_TOOLS.md`, and `PROGRESS.md`.
- [x] Run `make test`, frontend lint/type-check/format/tests/build, migration static checks, and `make docker-build` when the Docker daemon is available; record environment gaps as gaps.
- [x] Report each gate condition with real output, mark Phase 7 complete only if all pass, and ask before pushing.

**Files involved:** `backend/tests/test_agent_evaluation.py`, `backend/tests/fixtures/agent/`, `frontend/src/features/analyses/*.test.ts`, `README.md`, `docs/DECISIONS.md`, `docs/AGENT_TOOLS.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- Supported questions select the expected registered tools and every reported number equals the persisted deterministic result.
- Missing or ambiguous data produces `needs_input`, not a guess or a zero.
- Prompt-injection text in a cell never changes the plan or tool selection.
- No evaluation requires a live LLM or network access.
- Any unverified live-provider or screenshot item is recorded as an environment gap, not a pass.

**Tests/checks:** the fixed evaluation suite, all focused agent suites, root `make test`, frontend build, migration static checks, and optional `make docker-build`.

**Risks:** Mocked responses can drift from real provider behavior. The evaluation must be honest about that limit, and a manual live check is needed before release.

**Needed from the user:** A live provider check with a small prompt if they want live evaluation evidence; otherwise the mocked gate is reported as offline-only.

**Latest verification:** `uv run --locked --offline pytest
tests/test_agent_evaluation.py -q` passes with 10 tests: the eight fixed cases,
a manifest-completeness check, and the malicious-injection rejection. The
focused agent set (`test_agent_evaluation.py`, `test_agent_orchestrator.py`,
`test_agent_tools.py`, `test_agent_schemas.py`, `test_analyses_api.py`) passes
with 89 tests. The frontend `AnalysisWorkspace.test.ts` passes with 15 tests,
including three new outcome tests for answer, `needs_input`, and failure with
the third-party notice. The gate asserts: expected tool selection from the
emitted plan event; numeric agreement with the persisted
`MetricsQueryResponse` for every cited result; `needs_input` with no
observations or numbers for missing/ambiguous input; `AGENT_TOOL_FAILED` with a
safe message for the unprofiled dataset; unchanged `group_metric` selection
with cell text absent from the plan prompt; and rejection of a malicious answer
reporting the unpersisted `999999.00`. Fixed answers contain no unsupported
causal markers.

**Gate conditions:** supported KPI, period comparison, grouping, flat dataset,
and injection cases select the expected tools and match persisted values;
missing-column and ambiguous-metric cases return `needs_input`; the injection
case never changes the plan and the fabricated value is rejected; every case
uses a scripted LLM with no network access. `make test` passes with 334 backend
tests (324 plus 10 evaluation tests) and 123 frontend tests (120 plus 3 outcome
tests); Ruff, ESLint, TypeScript, Prettier, the Next.js production build, and
the migration static check are clean. `make docker-build` was not run because
the Docker daemon is unavailable in this workspace, recorded as an environment
gap. A live-provider check was not run; the mocked gate is reported as
offline-only, not as live-provider evidence. The authenticated screenshot
comparison remains an environment gap.

**Full verification:** `make test` passes with 334 backend tests and 123
frontend tests. `python3 scripts/check_migration.py` passes and no migration was
added. The production build completes with the analyses route as a dynamic
route.


## Phase 8 — Recommendations and evaluation

**Goal:** Produce evidence-linked recommendations and a deterministic evaluation suite with no unsupported causal claims.

**Gate:** Every recommendation traces to results, states limitations, and invents no causes or impacts.

**Product decisions (agreed before implementation):**

- Recommendations are persisted on the analysis run and rendered in the analysis workspace. Dashboard reports also include the latest verified recommendations for that dataset from a succeeded analysis run, replacing the `pending_phase_8` placeholder. This reuses `runs.summary_json` and adds no migration.
- Runtime enforcement is per recommendation. A recommendation that cites an unknown result, carries an ungrounded number, uses causal language, or claims an impact without a model is dropped; valid recommendations are still returned and a safe limitation records that items were withheld. Nothing unsupported is ever displayed.
- Recommendations are advisory only. No recommendation can execute an action or change an external system. Every recommendation carries an explicit approval boundary, and any future execution path must require human approval.
- Impact estimates are not generated in Phase 8 because no explicit impact model exists (FR-064). The schema has no impact field yet; adding one is a later decision.

**Planned sub-phases:** 8.1 recommendation schema; 8.2 evidence/limitation enforcement; 8.3 fixed evaluation datasets; 8.4 mocked-LLM CI evaluations; 8.5 manual review, report integration and refinement.

### 8.1 — Recommendation schema and contracts [x]

**Goal:** Define the strict, versioned recommendation contract that separates measured facts, hypotheses, and suggested actions and is reusable by the analysis agent and reports.

**Steps:**

- [x] Add `backend/app/schemas/recommendations.py` with `extra="forbid"` models: `RecommendationEvidence` (persisted `result_id`, metric, and optional label), `RecommendationFinding` (measured fact text plus at least one evidence reference), `RecommendationInterpretation` (interpretation text explicitly labelled as not a measured fact), and `Recommendation` (title, finding, interpretation, action, confidence, limitations, and the advisory approval boundary).
- [x] Bound every field: titles, finding/interpretation/action text, at most 12 evidence references, at most 5 limitations, a `confidence` literal (`low`, `medium`, `high`), and a `RecommendationSet` with at most 5 items and an explicit `status` (`available`, `unavailable`, or `withheld`).
- [x] Require at least one `result_id` per finding and at least one limitation per recommendation; reject empty or whitespace-only text with a local normalization helper.
- [x] Add the advisory boundary fields explicitly (`execution: "advisory_only"`, `requires_human_approval: true`) so no code path can treat an action as executable.
- [x] Document the contract in `docs/AGENT_TOOLS.md` and `docs/DECISIONS.md`; later slices import the models directly, so no re-export was needed.
- [x] Add schema tests for valid sets, missing evidence, missing limitations, duplicate result IDs, extra fields, unknown confidence, oversized sets, status invariants, and the advisory-only invariant.

**Files involved:** `backend/app/schemas/recommendations.py`, `backend/app/schemas/agent.py` (types only), `backend/tests/test_recommendation_schemas.py`, `docs/AGENT_TOOLS.md`, `docs/DECISIONS.md`, and `PROGRESS.md`.

**Acceptance criteria:**

- The contract cannot represent a finding without persisted evidence or a recommendation without a stated limitation.
- Facts, hypotheses, and actions are separate fields; no free-form blob blurs them.
- The model cannot request or imply execution; every recommendation is advisory and approval-gated.
- No LLM call, route, persistence, or migration is added in this slice.

**Tests/checks:** `uv run --locked --offline pytest tests/test_recommendation_schemas.py`, backend Ruff lint/format, and root `make test`.

**Risks:** A schema that is too permissive would push enforcement into prompt text only. Every gate must be expressible as a Pydantic invariant so the same contract is used at generation, persistence, and report time.

**Needed from the user:** Nothing for this offline schema slice.

**Latest verification:** `uv run --locked --offline pytest tests/test_recommendation_schemas.py -q` passes with 16 tests. Cases cover the valid fact/hypothesis/action split, missing evidence, missing limitations, duplicate evidence IDs, extra fields, unknown confidence, oversized sets, text normalization, the advisory-only invariant, and the `available`/`withheld`/`unavailable` status invariants. Backend Ruff lint/format passes. Root `make test` passes with 350 backend tests (334 existing plus 16 new) and 123 frontend tests; no LLM call, route, persistence, or migration was added.

### 8.2 — Evidence, limitation and causal enforcement in the orchestrator [x]

**Goal:** Generate recommendations from persisted tool results only, validate each item against the executed result IDs, and drop unsupported items without blocking the rest of the analysis.

**Steps:**

- [x] Extend the answer draft/answer contract with an optional `recommendations` block, generated in a separate bounded LLM call that receives only the user objective, the dataset schema context, and the executed tool results.
- [x] Add a recommendation prompt that requires an evidence `result_id` per finding, a limitation per recommendation, separation of fact/hypothesis/action, and neutral association language; state that causes, drivers, and impact estimates are not available.
- [x] Add a deterministic validator that resolves each cited `result_id` against the current run's executed results and the owner-scoped `analysis_results` rows, checks that numbers in the finding appear in the cited payload, and rejects causal markers (`because`, `caused`, `due to`, `drives`, `led to`, `resulted in`, `attributable`, `explains why`, and equivalents).
- [x] Drop each invalid recommendation independently, keep valid ones, and append a safe limitation such as "Some recommendations were withheld because they could not be tied to persisted evidence." Emit a redacted event with counts only; never log the rejected text or raw payload.
- [x] Persist the bounded recommendation set inside the existing `runs.summary_json` envelope, expose it through `AnalysisResponse`, and include it in report composition from the latest succeeded analysis for the dataset.
- [x] Replace the `pending_phase_8` report findings placeholder with the verified recommendation set plus the analysis run reference; keep an explicit `unavailable` state when no analysis exists.
- [x] Add tests for valid recommendations, unknown result IDs, ungrounded numbers, causal phrasing, missing limitations, mixed valid/invalid sets, the withheld limitation, cross-dataset IDs, and another owner's result IDs.

**Files involved:** `backend/app/schemas/recommendations.py`, `backend/app/schemas/agent.py`, `backend/app/schemas/analyses.py`, `backend/app/schemas/reports.py`, `backend/app/services/agent.py`, `backend/app/services/analysis_tasks.py`, `backend/app/services/reports.py`, `backend/app/db/repositories/analyses.py`, `backend/app/services/exports.py`, `backend/tests/test_agent_orchestrator.py`, `backend/tests/test_analyses_api.py`, `backend/tests/test_reports.py`, `backend/tests/test_exports.py`, and `PROGRESS.md`.

**Acceptance criteria:**

- No recommendation is persisted or displayed unless every finding cites a result ID produced in the same run and owned by the same project.
- Numbers in a finding match the cited persisted payload exactly.
- Causal and unsupported-impact claims are never persisted; dropped items produce a visible limitation and a counted event.
- Reports show verified recommendations with their analysis provenance, or an explicit unavailable state.
- No new migration is required; the envelope remains bounded and payload-free beyond typed evidence references.

**Tests/checks:** focused orchestrator, analysis API, and report tests; `uv run --locked --offline pytest`; backend Ruff lint/format; root `make test`.

**Risks:** A strict grounding check can reject legitimate paraphrases of persisted values. The validator should compare normalized decimal values and permit neutral connective language while rejecting only causal/impact claims.

**Needed from the user:** Confirm that dropping individual recommendations with a visible limitation is the desired behaviour (already selected).

**Latest verification:** `make test` passes with 359 backend tests (350 existing plus 9 new recommendation enforcement and report cases) and 123 frontend tests. Focused tests pass for the orchestrator, analyses API, reports, exports, agent evaluation, and recommendation schemas. Backend Ruff lint/format passes. The recommendation step is a third bounded LLM call after a succeeded answer; if it fails, the grounded answer stays `succeeded` and the set is `unavailable`. Each item must cite an executed `result_id` and an owned `AnalysisResult` row for the same dataset; title/finding/interpretation/action are checked for causal, forecast, and impact wording, and finding/interpretation numbers must appear in the cited payload. Invalid items are dropped individually, valid siblings survive with a visible withheld limitation, and an all-invalid set becomes `withheld`. Reports use the latest succeeded analysis for the dataset and return an explicit `unavailable` findings state when none exists. No migration was added.

### 8.3 — Fixed evaluation datasets for recommendations [x]

**Goal:** Extend the fixed evaluation corpus so recommendation behaviour is tested against missing data, contradictory data, flat trends, outliers, tool failures, and prompt-injection text inside cells.

**Steps:**

- [x] Add fixed CSV fixtures for contradictory rows (for example a duplicate order with conflicting revenue) and extreme outliers alongside the existing sales, flat, injection, and unprofiled datasets.
- [x] Extend `backend/tests/fixtures/agent/evaluation_cases.json` with recommendation cases: a supported decline/association, a flat trend, an outlier-driven comparison, a contradictory dataset, a missing-column request, a tool failure, and an injection case. Each case declares expected status, evidence expectations, and forbidden causal text.
- [x] Ensure every case is stable, offline, and independent of wall-clock time; use absolute date ranges.
- [x] Add dataset notes explaining the hand-computed values so expected numbers are independently checkable.
- [x] Add a manifest test that fails when a case lacks an expected outcome, evidence assertion, or forbidden-text assertion.

**Files involved:** `backend/tests/fixtures/agent/*.csv`, `backend/tests/fixtures/agent/evaluation_cases.json`, `backend/tests/test_agent_evaluation.py`, `PROGRESS.md`.

**Acceptance criteria:**

- Each Phase 8 risk category has at least one fixed case with explicit expected values.
- Expected numbers are documented and independently derivable from the fixture rows.
- The corpus is deterministic and contains no live-provider dependency.

**Tests/checks:** `uv run --locked --offline pytest tests/test_agent_evaluation.py -q`, backend Ruff lint/format.

**Latest verification:** `uv run --locked --offline pytest tests/test_agent_evaluation.py -q` passes with 12 tests (the existing 8 analysis cases plus the new manifest and fixture-value checks). The full `make test` gate passes: backend Ruff lint/format, frontend lint/type-check/format, migration static checks, 361 backend tests, and 123 frontend tests. The manifest contains seven recommendation risk categories with explicit statuses, evidence requirements, hand-calculated values, forbidden causal text, and absolute date ranges. The contradictory and outlier CSV totals are recomputed independently from their rows. No live provider, network call, clock, migration, or application route is involved.

**Risks:** Fixtures that accidentally encode a causal story would make the evaluation assert the wrong behaviour. The fixture notes must state only measured values and known limitations.

**Needed from the user:** Nothing unless they want a specific business scenario represented.

### 8.4 — Mocked-LLM CI evaluations and quality metrics [x]

**Goal:** Make recommendation quality measurable in CI with deterministic mocked responses and an explicit metric summary.

**Steps:**

- [x] Extend the scripted-LLM harness so each recommendation case provides a plan, tool result set, generated recommendations, and any deliberately invalid recommendation variants.
- [x] Compute and assert the four Phase 8 metrics per run: numeric agreement with the persisted result, tool-selection accuracy, unsupported-claim rate (target zero), and evidence traceability (target 100%).
- [x] Assert that invalid recommendation variants are dropped, valid siblings survive, and the withheld limitation is surfaced; assert zero causal markers in every displayed recommendation.
- [x] Add a deterministic test that the same mocked run produces the same recommendation set and metric summary on repeat, so the gate is not order- or time-dependent.
- [x] Keep live evaluation on demand only: document an optional manual command and never call a provider from `make test` or CI.
- [x] Record the metric results in `PROGRESS.md` and `docs/AGENT_TOOLS.md`.

**Files involved:** `backend/tests/test_agent_evaluation.py`, `backend/tests/fixtures/agent/evaluation_cases.json`, `backend/tests/test_recommendation_schemas.py`, `docs/AGENT_TOOLS.md`, `README.md`, `PROGRESS.md`.

**Acceptance criteria:**

- CI asserts all four metrics against fixed expected values and fails on any regression.
- Unsupported-claim rate is zero and evidence traceability is 100% for the fixed corpus.
- No test performs network I/O or depends on a live key, model, or clock.

**Tests/checks:** `uv run --locked --offline pytest tests/test_agent_evaluation.py -q`; root `make test`; CI run recorded after push.

**Latest verification:** `uv run --locked --offline pytest tests/test_agent_evaluation.py -q` passes with 26 tests. The seven recommendation cases each report numeric agreement `1.0`, tool-selection accuracy `1.0`, unsupported-claim rate `0.0`, and evidence traceability `1.0`; valid items survive beside withheld invalid variants, and repeat runs have identical canonical outputs and metric summaries. The full `make test` gate passes with 375 backend and 123 frontend tests, backend/frontend lint and format checks, type-check, and migration checks. The live-provider smoke command is documented as manual only; no CI test performs network I/O or requires a provider key.

**Risks:** Mocked LLM responses can drift from real provider behaviour. The gate must be reported as offline-only, and a live check remains an explicit manual gap.

**Needed from the user:** A live provider check later if they want live evidence; otherwise the gate stays offline-only.

### 8.5 — Workspace/report surfaces, manual review and Phase 8 close [x]

**Goal:** Show recommendations with inspectable evidence and limitations in the workspace and report, review the wording by hand, and close the phase only when the gate is demonstrated.

**Steps:**

- [x] Extend the analysis workspace to render recommendation cards with fact, hypothesis, action, confidence, limitations, evidence links, and an "advisory only — requires human approval" badge; never render an execution control.
- [x] Extend the report view to render the verified recommendation set or an explicit unavailable state, with the analysis provenance and evidence references.
- [x] Add frontend model tests and component tests for available, withheld, and unavailable recommendation states, including that no action button exists.
- [x] Perform the manual review pass: read every fixed-case recommendation, refine prompts/schemas, and record what changed and why.
- [x] Update `README.md`, `docs/DECISIONS.md`, `docs/AGENT_TOOLS.md`, and `docs/PRD.md` traceability notes; document the human-approval boundary.
- [x] Run the full gate (`make test`, lint, type-check, format, production build, migration static check), record real output, and report environment gaps honestly.
- [x] Commit each slice separately, ask for push approval, and record the CI result.

**Files involved:** `frontend/src/features/analyses/AnalysisWorkspace.tsx`, `frontend/src/features/analyses/AnalysisWorkspace.test.ts`, `frontend/src/features/reports/ReportView.tsx`, `frontend/src/features/reports/ReportView.test.ts`, `frontend/src/features/reports/report-model.ts`, `frontend/src/features/reports/report-model.test.ts`, `frontend/src/lib/api/analyses.ts`, `frontend/src/lib/api/reports.ts`, `README.md`, `docs/DECISIONS.md`, `docs/AGENT_TOOLS.md`, `docs/PRD.md`, `PROGRESS.md`.

**Acceptance criteria:**

- Every displayed recommendation shows its evidence, limitations, and advisory boundary.
- The report either shows verified recommendations with provenance or states clearly that none are available.
- The manual review is recorded with concrete refinements, not just a pass claim.
- All gate conditions pass with real output; unavailable environment checks are recorded as gaps.

**Tests/checks:** frontend Vitest and production build; backend pytest; root `make test`; migration static check; CI after push.

**Risks:** A recommendation UI can accidentally imply actionability. The advisory-only badge and absence of execution controls must be asserted in tests.

**Needed from the user:** Push approval after the local gate passes, and any wording/style preference for the recommendation cards.

**Latest verification:** Frontend focused tests pass with 34 tests, including
available, withheld, and unavailable recommendation states and absence of
execution/approval controls. The production build passes. The full `make test`
gate passes with 375 backend tests and 129 frontend tests, backend/frontend
lint and format checks, frontend type-check, and migration checks. The existing
Starlette/httpx deprecation warning remains the only test warning. Manual review
refined the placeholder findings copy, surfaced analysis ID/request/completion
provenance, and made fact/hypothesis/action labels and the advisory boundary
explicit. No environment gap blocked local verification; live-provider evidence
remains the documented manual-only gap from Phase 8.4.

## Phase 9 — Security, resilience, deployment and launch

**Goal:** Harden secrets, authorization, storage, limits, retention, observability, deployment, backups, and end-to-end workflow.

**Gate:** A user completes the full workflow in production, unauthorized access is blocked, and failures surface safely.

**Planned sub-phases:** 9.1 secret/route/storage audit; 9.2 limits and resilience; 9.3 retention/delete cascade; 9.4 production deployment/runbook; 9.5 full E2E and launch checklist.

## Log

- 2026-11-03 — Completed Phase 8.5 locally in commit `7fa4209`. The analysis
  workspace and report now render verified recommendation cards with measured
  facts, hypotheses, suggested next steps, confidence, limitations, persisted
  evidence references, provenance, and an advisory-only human-approval badge.
  Withheld and unavailable states are explicit, and tests assert that no execute
  or approve control exists. Manual review replaced the Phase 8 placeholder
  wording and recorded the presentation refinements in `docs/DECISIONS.md`.
  Focused frontend tests: 34 passed; production build passed. Full `make test`:
  375 backend and 129 frontend tests passed, with lint, format, type-check, and
  migration checks green. Push remains pending user approval.

- 2026-11-03 — Completed Phase 8.4 locally. Extended the fixed evaluation
  harness with scripted plan/tool/answer/recommendation responses for all seven
  recommendation risk categories. The gate computes numeric agreement,
  tool-selection accuracy, unsupported-claim rate, and evidence traceability
  from persisted results and displayed recommendations; fixed results are
  `1.0`, `1.0`, `0.0`, and `1.0`. Invalid causal, impact, ungrounded, missing-
  evidence, and injection variants are withheld while valid siblings survive.
  Repeat runs have identical canonical recommendation sets and metric summaries.
  Focused gate: 26 tests passed; Ruff check and format checks passed. The full
  repository gate passes with 375 backend and 123 frontend tests, plus backend
  lint/format, frontend lint/type-check/format, and migration checks. Live-provider
  evaluation remains manual only.

- 2026-11-03 — Completed Phase 8.3 locally. Added fixed contradictory and outlier
  sales CSVs, seven recommendation-risk cases, absolute date ranges, forbidden
  causal/injection text, and hand-calculated dataset notes. The evaluation manifest
  now validates expected status/evidence/value fields, and the new fixture checks
  recompute totals independently from CSV rows. Focused gate: 12 tests passed;
  backend Ruff check and format checks passed. No live provider, network call,
  clock, migration, or application route is involved. The full `make test` gate
  also passes with 361 backend and 123 frontend tests. Next: Phase 8.4 mocked-LLM
  CI evaluations and quality metrics.

- 2026-11-02 — Completed Phase 8.2 locally and pushed it to `origin/feature/dev`
  (`d855b36`) after the user approved the push; GitHub Actions CI run
  `41416587848` completed green on the "Backend and frontend quality" job. Work:
  the third bounded recommendation LLM call after a succeeded answer, per-item
  grounding against executed and owner-scoped persisted results, number checks,
  causal/forecast/impact rejection, per-item withholding with a visible
  limitation, persistence in `runs.summary_json`, dashboard report and HTML
  export integration from the latest succeeded analysis, and an explicit
  unavailable state. Tests: 9 new orchestrator/report cases; `make test` passes
  with 359 backend and 123 frontend tests; Ruff clean; no migration. Awaiting
  Phase 8.3 planning.

- 2026-11-02 — Pushed 8.1 (`2687964`) after user approval; GitHub Actions CI
  run `41412235942` completed green on the "Backend and frontend quality" job.

- 2026-11-02 — Planned Phase 8 as five slices and completed 8.1. Phase 8
  recommendations will be persisted on the analysis run, shown in the workspace,
  and included in dashboard reports from the latest succeeded analysis. The
  contract in `backend/app/schemas/recommendations.py` separates a measured
  finding (with persisted `result_id` evidence), an interpretation that is
  explicitly a hypothesis, and an advisory action that requires human approval.
  Every recommendation requires a limitation, and the set has bounded
  `available`/`withheld`/`unavailable` states. Tests: 16 schema tests; `make test`
  passes with 350 backend and 123 frontend tests. No migration.

- 2026-11-02 — Completed Phase 7.5 and pushed it to `origin/feature/dev`
  (`2440681`) after the user approved the push; GitHub Actions CI run
  `41410017696` completed green on the "Backend and frontend quality" job. Work:
  the fixed evaluation set in `backend/tests/fixtures/agent/evaluation_cases.json`
  and the offline gate in `backend/tests/test_agent_evaluation.py`. The eight
  cases cover a supported KPI, a period comparison, grouping, a missing column,
  an ambiguous metric, a flat dataset, a tool failure, and prompt-injection text
  inside a cell. The gate asserts expected tool selection from the plan event,
  numeric agreement with persisted `MetricsQueryResponse` values,
  `needs_input` with no numbers, a safe `AGENT_TOOL_FAILED`, and rejection of a
  malicious answer reporting the unpersisted `999999.00`. The frontend adds
  answer, `needs_input`, and failure outcome tests that also assert the
  persisted-result evidence links and third-party notice. `README.md`,
  `docs/DECISIONS.md`, and `docs/AGENT_TOOLS.md` document the method, results,
  and the live-provider gap. `make test` passes with 334 backend tests and 123
  frontend tests; the production build, lint, type-check, format, and migration
  static checks are clean. `make docker-build` was not run because Docker is
  unavailable. The gate is offline-only and is not claimed as live-provider
  evidence.

- 2026-11-02 — Completed Phase 7.4 and pushed it to `origin/feature/dev`
  (`61d434e`) after the user approved the push; GitHub Actions CI run
  `41405627725` completed green on the "Backend and frontend quality" job. Work:
  the bounded context builder in `backend/app/services/agent_context.py`, the
  `AgentEvent` model and sanitizing `AgentEventRepository`, the owner-scoped
  `AnalysesRepository`, the analysis request/response schemas, the background
  worker in `backend/app/services/analysis_tasks.py`, and the create/get/dashboard
  routes in `backend/app/api/endpoints/analyses.py`. Analysis runs reuse `runs`
  (`run_type = "analysis"`) and `agent_events`; `needs_input` is a terminal run
  status without an error code. The frontend adds the typed analyses API client,
  the `/projects/[projectId]/analyses` route, and the workspace with the
  composer, polled progress, step list, grounded answer and evidence, the
  `needs_input` clarification state, the safe failure state, and the
  third-party-LLM notice. Tests: 9 backend analysis API tests and 18 frontend
  client/workspace tests. `make test` passes with 324 backend and 120 frontend
  tests; Ruff, ESLint, TypeScript, Prettier, the production build, and the
  migration static check are clean. No migration was added. README and
  `docs/DECISIONS.md` document the routes, context policy, event persistence, and
  dashboard handoff.

- 2026-11-01 — Completed Phase 7.3 and pushed it to `origin/feature/dev`
  (`c0076a5`) after the user approved the push; GitHub Actions CI run
  `41333617021` completed green on every step of the "Backend and frontend
  quality" job. Work: the provider adapter in `backend/app/services/llm.py`
  and the bounded orchestrator in `backend/app/services/agent.py`, plus 27
  offline tests in `backend/tests/test_agent_orchestrator.py`. The adapter targets
  OpenAI-compatible chat completions in JSON mode for `groq`, `euri`, and
  `ollama`; the confirmed default is local `ollama`
  (`http://localhost:11434/v1`, `llama3.1:latest`, no key). The orchestrator
  reads a bounded schema snapshot through the existing owner-scoped tool code,
  requests and validates an `AnalysisPlan`, rejects forbidden/unknown tools
  before execution, runs steps through `execute_tool_call`, retries idempotent
  reads only, attaches the executed tool results to the answer, and rejects
  ungrounded numbers or result IDs. Budgets cover 8 tool calls, a 60-second
  wall clock, per-call output tokens, per-run tokens, and transport retries.
  Settings gained the `LLM_*`/`GROQ_*`/`EURI_*`/`OLLAMA_*`/`AGENT_*` values;
  `httpx` moved to runtime dependencies and `uv.lock` was updated. No route,
  migration, run persistence, or frontend change was added.

- 2026-11-01 — Completed Phase 7.2 and pushed it to `origin/feature/dev`
  (`0c5c81a`) after the user approved the push; GitHub Actions CI run
  `41301727466` completed green on every step of the "Backend and frontend
  quality" job. The slice added
  the closed ten-tool registry and owner-scoped execution in
  `backend/app/services/agent_tools.py`, plus 24 tests in
  `backend/tests/test_agent_tools.py`. Handlers delegate to the existing
  analytics, cleaning-preview, validation, dashboard, report, and repository
  code; they never reimplement formulas. `execute_tool_call` rejects
  non-callable/unknown tools, enforces the analysis dataset scope, checks the
  remaining budget, propagates 404 ownership errors, converts other expected
  failures to `AGENT_TOOL_FAILED`, and converts unexpected exceptions to a safe
  message. `preview_cleaning` persists a cleaning run and preview artifact but
  creates no dataset version; dashboard-spec tools draft/validate without
  persisting; `generate_report` requires an owned dashboard for the context
  dataset. `docs/AGENT_TOOLS.md` records the execution-scope rule. `make test`
  passes with 288 backend tests (264 existing plus 24 new) and 102 frontend
  tests. Next: 7.3, after the default provider profile is confirmed.

- 2026-11-01 — Started Phase 7.3 with the default provider profile set to
  `ollama` (local `http://localhost:11434/v1`, `llama3.1:latest`, no key).
  Tests stay offline against mocked OpenAI-compatible responses.

- 2026-11-01 — Pushed Phase 7.1 and the CI concurrency fix to
  `origin/feature/dev` (`fe98cdc`) after the user approved the push. Also
  replaced the stale Phase 0 LLM placeholders in `backend/.env.example` with the
  Phase 7 provider profiles: `LLM_PROVIDER`, `GROQ_*`, `EURI_*`, `OLLAMA_*`
  (local default `http://localhost:11434/v1`, `llama3.1:latest`, no key), and
  the `AGENT_*` budget values. Real keys remain only in untracked
  `backend/.env`.

- 2026-11-01 — Investigated the GitHub CI result the user reported. The newest
  commit `b0a6a55` passed both its push run and its pull-request run: 245
  backend tests, 102 frontend tests, lint/format and migration checks all green.
  The single cancelled check belongs to `00eefb8` and was cancelled by the
  `b0a6a55` push because the workflow used `cancel-in-progress: true`; it was
  superseded, not failed. No code defect was found. To keep quick consecutive
  pushes from leaving an older commit with a cancelled check, CI now cancels
  in-progress runs only for `pull_request` events and lets branch pushes finish.
  Local `make test` for 7.1 passes with 264 backend tests (245 existing plus 19
  new) and 102 frontend tests.

- 2026-11-01 — Planned Phase 7 (agent orchestration) into five slices: 7.1
  analysis-plan and tool schemas, 7.2 registry/authorization/deterministic tool
  execution, 7.3 orchestrator/LLM adapter/budgets/retries, 7.4 context
  policy/run events/analysis API and workspace, 7.5 deterministic evaluation gate
  and phase close. Decisions: the LLM only plans and explains; `apply_cleaning`
  is not a tool; analysis runs reuse `runs` (`run_type = "analysis"`) and
  `agent_events` with `analysis_id = run_id` and no migration; dashboard-spec
  tools return drafts without persisting; the three PRD analysis routes are used
  as written. The LLM provider/model must be confirmed before 7.3. Next: 7.1.

- 2026-11-01 — Pushed Phase 6.7 to `origin/feature/dev` (`00eefb8`) after the user approved the push. Phase 6 is complete and pushed.

- 2026-11-01 — Completed Phase 6.7 locally (push pending user approval): closed
  the Phase 6 gate. Added
  `test_phase6_gate_two_reloads_match_persisted_payload_exactly`, which persists
  a metrics result containing an available metric, an unavailable metric with a
  stored reason, filters, a date range, warnings, and assumptions; saves KPI,
  line, bar, and table widgets; reloads twice; and asserts the full response is
  identical while every widget field equals the stored
  `analysis_results.payload_json`. Added
  `test_phase6_gate_csv_formula_escaping_and_signed_url_expiry` (apostrophe
  escaping for `=`, `+`, `-`, `@` and `403 EXPORT_LINK_INVALID` after expiry) and
  missing-token tests for dashboard CRUD, report read, and export create/read.
  Accessibility pass: export dialog focus trap/restore plus
  `aria-describedby`/`role="status"`/`aria-busy`; labelled builder fields with
  hint linkage; `aria-live` widget count; verified `aria-pressed` chart toggles;
  heading-level, warning-list and unavailable-note semantics; wrapping long
  titles; and `.animate-pulse` suppression under reduced motion. Evidence:
  focused dashboard/report/export suites pass (29); `make test` passes 245
  backend + 102 frontend including Ruff, ESLint, TypeScript, Prettier, and
  migration static checks; `python3 scripts/check_migration.py` passes with only
  `0001` and `0002` present; `npm run build --prefix frontend` passes. `make
  docker-build` was not run because the Docker daemon is unavailable.
  Authenticated-browser screenshot comparison and live Supabase signed-URL
  verification remain environment gaps, not claimed passes. No migration or
  remote database operation was performed.

- 2026-11-01 — Pushed Phase 6.6 to `origin/feature/dev` (`868d7dd`) after the user approved the push.

- 2026-11-01 — Completed Phase 6.6 locally: added export settings and env
  placeholders, the `Export` mapping for the existing table, owner-scoped export
  persistence, deterministic formula-safe CSV serialization, a standalone
  escaped HTML report export, and create/read/local-download routes. Local
  downloads use an HMAC capability URL with constant-time verification; Supabase
  mode uses Storage `createSignedUrl`. Exports are written to the private
  `exports` bucket, default to a 300-second TTL, and are capped at 200,000 rows
  and 25 MB. Failed writes or metadata persistence leave no row or object, and
  responses/logs expose no storage path or secret. The reports page now opens an
  export dialog with HTML/CSV selection, immutable version selection,
  loading/error/session states, filename/expiry, download, and fresh-link
  refresh. Focused export tests pass (12); backend suite passes 240; frontend
  tests pass 102. No migration or remote database operation was performed. Live
  Supabase signed-URL verification remains a separately authorized integration
  check.

- 2026-11-01 — Completed Phase 6.5 locally: added the owner-scoped
  `GET /api/v1/dashboards/{dashboard_id}/report` endpoint, a strict report
  schema, and a deterministic report service that composes persisted KPI
  widgets, stored profile quality notes, merged metric warnings, stored
  assumptions, versions, and limitations. Findings are an explicit
  `pending_phase_8` placeholder with an empty list; no KPI is recomputed and no
  causal or recommendation text is generated. Missing profiles and unreadable
  profile payloads render as unavailable quality notes; missing or foreign
  dashboards return `DASHBOARD_NOT_FOUND`, and invalid stored specs return
  `DASHBOARD_SPEC_INVALID`. Added the protected
  `/projects/{project_id}/reports` route with a saved-dashboard selector, latest
  dashboard default, loading/empty/error/session states, the calm document
  layout, KPI cards, quality sections, methodology/limitations, and the
  `No findings yet` placeholder. The export action is disabled until 6.6.
  Focused report tests pass (6); frontend lint, type-check, `format:check`,
  Vitest (91 tests), production build, and root `make test` (228 backend, 91
  frontend) all pass. No migration or remote database operation was performed.

- 2026-10-31 — Completed Phase 6.4 locally: added the protected
  `/dashboards/{dashboard_id}` read route, the persisted-data detail view with
  serif title, dataset/version, date range, anchor date, returns policy, row
  count, last-updated time, filters, metric version, warnings, and assumptions;
  KPI cards from stored metric results; Recharts line/bar charts over stored
  series/group buckets with a `Chart view` / `View as table` toggle for each
  chart; and real data tables with sticky headers, horizontal scroll, and no
  raw-row leakage. Frontend lint, type-check, `format:check`, Vitest (84 tests),
  production build, and root `make test` (222 backend, 84 frontend) all pass. No
  migration or remote database operation was performed.

- 2026-10-31 — Pushed Phase 6.2 to `origin/feature/dev` (`bc3a464`) after the user approved the push.

- 2026-10-31 — Pushed Phase 6.3 to `origin/feature/dev` (`f215957`) after the user approved the push.

- 2026-10-31 — Completed Phase 6.3 locally: added the owner-scoped project
  dataset list, typed dashboard and metrics clients, the protected
  `/projects/{project_id}/dashboards` route, saved-dashboard cards, and a builder
  that runs one explicit stored metrics query per widget, previews only returned
  values/warnings/unavailable reasons, reorders with keyboard-accessible controls,
  and creates or updates the validated spec. Frontend tests are 70; backend tests
  are 222; lint, type-check, formatting, production build, migration checks, and
  root `make test` pass. Authenticated screenshot comparison remains an environment
  gap. No migration or remote database operation was performed.

- 2026-10-31 — Completed Phase 6.2 locally: added the `Dashboard` mapping for
  the existing table, owner-scoped create/list/load/update/delete routes, bounded
  newest-first listing, normalized title/spec persistence, read-time resolution
  of stored metrics payloads, and explicit unavailable widgets when a saved
  result row is gone. Two-user isolation covers every route and input. Focused
  dashboard suites pass with 26 tests; `make test` passes with 220 backend and 41
  frontend tests; Ruff, format, and migration static checks pass. No migration or
  remote database operation was performed.

- 2026-10-31 — Completed Phase 6.1 locally: added `docs/DASHBOARD_SPEC.md` v1,
  strict KPI/line/bar/table widget contracts, an owner-scoped result lookup, a
  deterministic validator with stable semantic errors, and per-widget resolution
  summaries that never copy metric values. Focused suite passes with 20 tests;
  `make test` passes with 214 backend and 41 frontend tests; Ruff, format, and
  migration static checks pass. No endpoint, migration, or remote operation was
  added. The two additive dashboard routes were confirmed before 6.2.

- 2026-10-31 — Planned Phase 6 in full before implementation. Split dashboards,
  reports and exports into 6.1 spec/validator, 6.2 owner-scoped CRUD API, 6.3
  reference-first workspace/builder, 6.4 saved view with Recharts and accessible
  table alternatives, 6.5 report endpoint/page, 6.6 formula-safe CSV/HTML exports
  with short-lived signed URLs, and 6.7 accessibility/security/gate. Scope
  decisions: specs reference persisted `metrics_query` results only; no value
  recomputation; findings remain an explicit Phase 8 placeholder; no migration;
  two additive dashboard routes plus a report read route need user confirmation;
  local signed downloads use an HMAC capability URL while Supabase uses real
  signed URLs. No code, dependency, remote system, or database change was made.

- 2026-10-30 — Completed Phase 5.5 and the Phase 5 gate locally. Added edge-case
  tests for empty periods, all-unparseable revenue, empty order IDs, leap day,
  exactly-500 buckets, undated datasets, unparseable dates and a 10,000-row
  performance sanity check, plus API tests for empty periods and undated datasets.
  `make test` passes with 194 backend tests and 41 frontend tests (16 files);
  backend Ruff lint/format and the migration static check pass. Documented undated
  full-range behavior and date warnings in `docs/KPI_DEFINITIONS.md` and
  `docs/DECISIONS.md`. Gate: all four v1 KPIs have documented formulas in
  `docs/KPI_DEFINITIONS.md` and passing hand-calculated tests; no runtime or
  migration change was needed for the edge cases.

- 2026-10-30 — Completed Phase 5.4 locally: added the owner-scoped
  `POST /api/v1/datasets/{dataset_id}/metrics/query` endpoint, bounded request and
  response schemas, latest-or-explicit version selection, and persistence of one
  succeeded `analysis` run plus one `analysis_results` row per query. Unowned
  datasets and versions return 404, unready artifacts return 409, unreadable
  artifacts return 503, and invalid periods or oversized series return stable 422
  errors. Endpoint tests cover hand-calculated KPIs, persistence readback, version
  selection, two-user isolation, mixed currency, grouped comparison, repeated-query
  determinism, and request bounds (9 tests). Focused suites pass with 29 tests;
  Ruff lint/format pass. README route documentation is updated. No migration was
  added.

- 2026-10-30 — Completed Phase 5.3 locally: added absolute/relative/full range
  resolution anchored to the dataset maximum date with offset support, ordered
  non-overlapping comparison validation, exact dimension filters, bounded grouping
  (top 20 plus `__other__`), day/week/month series with empty periods and a
  500-bucket guard, percent change with zero-baseline reporting, and contribution
  with near-zero total-delta suppression plus new/vanished group status. Focused
  tests pass (20 analytics tests); the full backend suite passes with 175 tests,
  and Ruff lint/format checks pass. No endpoint or migration was added.

- 2026-10-30 — Completed Phase 5.2 locally: added the deterministic analytics
  service and typed metric schemas. It normalizes text and native Excel values,
  parses dates/numbers/currency tokens with the documented fixed rules, computes
  revenue (column or quantity x price), units sold, distinct order count and AOV
  with `Decimal` arithmetic, applies net/exclude returns policies, reports missing
  fields and mixed currency without inventing values, and emits bounded warnings
  and assumptions. Focused analytics tests pass (13 including fixtures); Ruff lint
  and format checks pass. No endpoint, grouping, comparison or migration was added
  in this slice.

- 2026-10-30 — Completed Phase 5.1 locally: added `docs/KPI_DEFINITIONS.md` v1
  (four KPI formulas, returns and mixed-currency policies, anchored periods,
  percent change, contribution, bounds, rounding and limitations), recorded the
  Phase 5 decisions, and added hand-calculated sales, group-shift, mixed-currency,
  single-currency, missing-field, leap-day and all-negative fixtures. An independent
  `Decimal` recomputation test verifies the expected totals. Focused checks pass
  (5 tests); backend Ruff lint and format checks pass. No runtime analytics code or
  migration was added in this slice.

- 2026-10-30 — Planned Phase 5 in full before implementation: documented the four
  v1 KPIs and policy rules, then split the work into 5.1 KPI spec/fixtures, 5.2
  deterministic KPI service, 5.3 comparison/group/time-series/contribution, 5.4
  persisted typed metrics API, and 5.5 edge-case gate verification. User-confirmed
  scope: backend and docs only; net-include returns by default with flags; mixed
  currency blocks revenue and AOV only; metrics read the latest version unless a
  `version_id` is supplied. No migration, remote operation, or code change is
  claimed by this planning step.

- 2026-10-30 — Completed Phase 4.5 locally, with authenticated screenshot
  comparison still pending: added the mapping, cleaning review, validation, and
  version-history screens from the supplied `UI/` references; bounded preview
  before/after samples; a read-only deterministic validation endpoint; typed API
  clients; and component/API tests. `make test` passes with 150 backend tests and
  41 frontend tests; frontend lint, type-check, Prettier, production build,
  backend Ruff, format, and migration checks pass. No migration or remote
  database operation was performed. Phase 5 must not start until the Phase 4 gate
  and the screenshot evidence are closed out.

- 2026-10-30 — Completed Phase 4.4 locally: added owner-scoped version-history
  and per-version cleaning-audit readback, exact preview-to-audit equality,
  deterministic audit ordering, explicit historical `source_version_id`
  preview targeting, and raw/version immutability coverage with no migration.
  Documented immutable restore-as-new-version in `docs/DECISIONS.md` and updated
  the README API list. `make test` passes with 141 backend tests and 24 frontend
  tests; Ruff, format, and migration static checks pass. No remote database
  operation was performed. Phase 4.5 is next.

- 2026-10-26 — Completed Phase 4.3 locally: added owner-scoped cleaning preview
  creation/readback, deterministic no-mutation previews, approval-gated apply,
  tracked cleaning runs, cleaned Parquet version creation, operation audit rows,
  cross-user isolation, and failed-apply cleanup. Focused API tests pass (4 tests)
  and backend Ruff passes. Phase 4.4 remains for version-history readback and
  rollback-safe behavior.

- 2026-10-25 — Implemented the authenticated `/projects/[projectId]` project
  overview from `UI/insightflow_ai_project_overview`: reference-first workspace
  shell, breadcrumb/header, real project metadata, upload CTA, truthful empty
  dataset/dashboard metrics, next-step guidance, persisted project-created
  activity, action menu, typed-name delete dialog, loading/error/retry states,
  and session-expiry handling. Added the owner-scoped project read client and
  route/component coverage. Frontend lint, type-check, formatting, 22 frontend
  tests, production build, and root `make test` pass. Authenticated desktop/mobile
  screenshot comparison remains unavailable in this workspace.

- 2026-10-25 — Implemented the Phase 4.2 deterministic cleaning boundary locally:
  typed operation schemas, ordered pure Parquet-table transformations, stable
  affected row/cell percentages, JSON-safe summaries, parse-failure quarantine,
  explicit missing-value policies, key-column fill safeguards, duplicate and
  outlier flagging without deletion, and six hand-calculated tests. `make lint`
  passes and `make test` passes with 131 backend tests and 20 frontend tests.
  The implementation is committed on `feature/dev`; Phase 4.3 preview/apply APIs
  have not started.

- 2026-10-24 — Repaired the CSV/XLSX upload persistence failure reported by the
  user. The configured database had only migration `0001`, so the upload's
  `ingestion` run insert violated the old `runs_run_type_check` constraint and
  `dataset_versions.parquet_storage_path` was absent. Applied and verified
  `0002_phase_2_3_ingestion_runs.sql` remotely, added an upload-schema readiness
  guard with a stable `DATABASE_MIGRATION_REQUIRED` error, and added stale-schema
  regression coverage. `make test` passes with 123 backend tests and 20 frontend
  tests; the existing Starlette/httpx deprecation warning remains.

- 2026-10-24 — Fixed Excel ingestion failures caused by mixed worksheet cell
  types being passed directly to PyArrow. Homogeneous Excel columns retain their
  native numeric, boolean, date, or string types; mixed columns use deterministic
  text values so ingestion succeeds and profiling can report anomalies. Preserved
  safe validation error codes in failed runs, exposed the error code and ingestion
  run ID in the upload failure state, and added mixed-type Excel materialization
  plus worker regression coverage.

- 2026-10-22 — Expanded offline Phase 3 verification: added a hand-calculated
  sales-quality Parquet fixture, worker-to-persistence-to-API profile/preview
  coverage, invalid pagination and empty-preview checks, profile failure cleanup
  with retry success, stale profiling-run recovery, and ReactDOMServer checks for
  populated/loading/empty/error/preview frontend states. `make test` passes with
  115 backend tests and 20 frontend tests; the frontend production build passes.
  Authenticated desktop/mobile screenshot comparison remains unavailable because
  no configured browser session/runtime is present.

- 2026-10-21 — Implemented Phase 3.3 locally: added typed profile/preview API
  clients, protected project-scoped profile and preview routes, backend-derived
  loading/not-ready/empty/error states, profile summary and anomaly panels, safe
  paginated preview tables, and upload-success links into the dataset profile.
  Frontend lint, type-check, formatting, production build, route smoke checks,
  and `make test` pass. Authenticated desktop/mobile screenshot comparison is
  still blocked by the unavailable browser/session environment. Complete the
  remaining 3.3 verification before starting Phase 3.4 fixture and integration
  gate coverage.

- 2026-10-21 — Completed Phase 3.2 locally: persisted profile results through
  `analysis_results`, added owner-scoped profiling runs after Parquet
  materialization, added profile retry and paginated preview endpoints, and
  covered profile readback, paging, not-ready artifacts, and two-user isolation.
  `make lint` passes; `make test` passes with 108 backend tests and 11 frontend
  tests. No migration was needed because the existing `analysis_results` and
  `runs` schema supports the new result relationship. The next sub-phase is the
  UI implementation from the supplied profile/preview references.

- 2026-10-21 — Completed Phase 3.1 locally: added typed profile contracts and a
  deterministic Parquet profiler for dimensions, missingness, duplicates,
  numeric/categorical summaries, conversion anomalies, negative values, and
  IQR outlier observations. Focused profile tests pass (5 tests); `make lint`
  passes; `make test` passes with 104 backend tests and 11 frontend tests. The
  existing Starlette/httpx deprecation warning remains. The profile/preview API
  and UI are not started until the required push decision is received.

- 2026-10-21 — Planned Phase 3 in full before implementation: deterministic
  profile service, persisted profile and paginated preview APIs, reference-first
  profile/preview UI, and fixture/integration gate verification. The first build
  slice is 3.1; no Phase 3 implementation is claimed yet.

- 2026-10-20 — Completed Phase 2.5 locally and passed the Phase 2 gate: expanded
  the invalid CSV/XLSX matrix, added multipart error-envelope and no-side-effect
  coverage, added selected-worksheet XLSX endpoint coverage, and mapped corrupted
  XLSX decompression failures to `UNPARSEABLE_XLSX`. `make lint` and `make test`
  pass with 99 backend tests and 11 frontend tests. The existing
  Starlette/httpx deprecation warning remains; live Supabase/browser verification
  is still unclaimed.

- 2026-10-20 — Completed Phase 2.4 locally: added the calm-editorial upload
  route at `/projects/{project_id}/datasets/upload`, authenticated multipart
  upload and run polling clients, drag/drop and keyboard file selection, client
  guards, real multi-sheet worksheet choices through safe backend error details,
  lifecycle/error/success states, dataset metadata details, workspace shell, and
  a Projects entry link. `make lint`, `make test`, frontend format checks, and
  production build pass. Live Supabase/browser verification remains unclaimed.

- 2026-10-20 — Planned Phase 2.4 after analyzing `UI/UI.md`,
  `UI/calm_editorial_intelligence/DESIGN.md`, and the upload/datasets/project
  overview references. The implementation will use real upload and run APIs,
  typed React state, and visible lifecycle/error states; prototype lifecycle
  switchers, fake progress, and placeholder API controls will not be copied.

- 2026-10-19 — Planned Phase 2.3: track ingestion runs, convert validated raw
  uploads to private Parquet in FastAPI background tasks, preserve raw bytes,
  expose owner-scoped polling, recover interrupted runs, and test failure
  cleanup. Implementation and remote migration are not started; the proposed
  schema extensions need confirmation before coding.
- 2026-10-19 — Completed Phase 2.2 locally: added owner-scoped multipart dataset
  upload and metadata readback, immutable raw version-1 records, safe local and
  optional Supabase private-storage adapters, storage/database cleanup behavior,
  4 dataset endpoint tests, `python-multipart`, `.data` isolation, and Tailwind-
  first guidance for future frontend work. `make test` passes with 40 backend
  tests and 8 frontend tests. Also fixed local frontend operation issues by
  making the browser Supabase client a singleton, allowing the development
  frontend on ports 3000/3001 through exact local CORS origins, and adding the
  Next scroll-behavior attribute. Phase 2.3 is next; no remote storage or
  migration operation was performed.
- 2026-10-19 — Implemented user-requested Phase 2.6 auth entry routes using
  Supabase Auth as the canonical identity/session system: `/login`, `/signup`,
  `/auth/callback`, `/forgot-password`, protected `/projects`, persistent
  session/token refresh handling, safe return
  paths, email confirmation/resend, password visibility, validation/error states,
  and UI aligned to the supplied sign-in/sign-up references. Added auth utility
  tests and updated README/environment setup. Frontend build and tests pass;
  live email delivery and browser confirmation require the user's Supabase
  provider/redirect configuration and test accounts.
- 2026-10-19 — Completed user-requested Phase 0.6: implemented the `/` home
  landing page from `UI/insightflow_ai_home`, added the mandatory `UI/` analysis
  workflow to `docs/AGENT.md`, matched the reference fonts/colors/components,
  added the chart/table interaction, and set desktop side margins to `10rem`
  with mobile gutters at `20px`. Frontend checks, production build, and root
  `make test` pass. Pushed as `88c25e4` on `feature/dev`.
- 2026-10-18 — Completed Phase 2.1: added typed CSV/XLSX validation,
  sanitized filenames, MIME/signature/encoding/delimiter/row checks, XLSX
  worksheet, dimension, macro/ZIP, malformed-XML, and values-only hardening,
  stable upload errors, locked `openpyxl`, and 22 focused regression tests.
  `make test` passes (35 backend, 3 frontend); the locked Docker image builds
  and its health smoke test passes. Phase 2.2 has not started.
- 2026-10-18 — Planned Phase 2.1: define the offline upload-validation contract,
  CSV/XLSX hardening checks, stable errors, limits, and regression matrix. Raw
  storage and dataset persistence remain for Phase 2.2.
- 2026-10-18 — Added user-requested Phase 2.6 plan for explicit `/signup` and `/login` frontend routes, including Supabase email-confirmation and auth error states. This is planning only; no auth-entry implementation was made in this step.
- 2026-10-18 — Added `docs/UI_GENERATION_PROMPTS.md` plus the consolidated `docs/UI_GENERATION_MASTER_PROMPT.md`, covering the complete PRD workflow, every UI phase/page, route map, states, security rules, accessibility, evidence display, and generator checklist.
- 2026-10-18 — User reported that the live two-user Supabase authorization matrix passed for Phase 1. Marked Phase 1 complete and moved the active focus to Phase 2.1 upload contracts/file hardening. Storage-object deletion remains explicitly deferred to Phase 2 storage tests.
- 2026-10-18 — Advanced Phase 1.5 locally: documented retention/deletion policy, updated migration static cascade checks, and verified the cloud schema without exposing credentials (`app_tables=9`, `rls_tables=9`, `private_buckets=3`, `cascade_foreign_keys=12`). `make test` passes with 13 backend tests and 3 frontend tests. Live two-user browser/API verification remains pending.
- 2026-10-18 — Fixed the reported frontend-to-API CORS failure: added exact-origin FastAPI CORS middleware for `http://localhost:3000`, allowed authenticated project methods/headers, and added preflight regression tests. A live `OPTIONS /api/v1/projects` smoke request now returns `200` with `Access-Control-Allow-Origin`.
- 2026-10-18 — Completed the Phase 1.4 frontend implementation locally: added browser-safe Supabase auth, sign-in/loading/error/session-expired states, project list/create/delete UI, authenticated API client, and frontend tests. Fixed production `next start` failure caused by the old standalone output setting by removing it. `npm run build --prefix frontend`, `npm run start --prefix frontend -- -p 3101` smoke test, and `make test` pass. Live Supabase UI verification remains pending until the public anon/publishable key is present in `frontend/.env.local`.
- 2026-10-18 — Completed Phase 1.3 locally on `feature/dev`: added SQLAlchemy/psycopg database configuration, project repository/model/schema layers, authenticated project CRUD endpoints, and isolated two-user ownership tests. `make test` passes with 11 backend tests and 1 frontend test; the existing Starlette deprecation warning remains.
- 2026-10-18 — Started planning Phase 1.3: the next implementation slice will add database/session configuration, repository boundaries, validated project schemas, authenticated project CRUD routes, and two-user ownership tests. No implementation changes made in this planning step.
- 2026-10-18 — Completed Phase 1.2 locally on `feature/dev`: reorganized backend modules into `app/config`, `app/middlewares`, and `app/api/endpoints` (conventional `middlewares` spelling), added settings/JWT dependencies, and preserved request-ID/error/auth behavior. `make test` passes with 8 backend tests and 1 frontend test; the existing Starlette deprecation warning remains.
- 2026-10-18 — Applied `0001_initial_schema.sql` to the user's Supabase project through the session-pooler database URL and verified 9 application tables, 9 RLS-enabled tables, and 3 private storage buckets remotely. The database URL remains untracked in `backend/.env`.
- 2026-10-18 — Completed Phase 0.4 locally on `feature/dev`: added `.github/workflows/ci.yml` with pinned Python/Node/uv runtimes, lockfile-backed dependency setup, frontend/backend quality gates, no credentials, and concurrency cancellation. Reproduced `make setup` and `make test`; YAML parsed successfully and Prettier accepted the workflow. `actionlint` is not installed locally, so hosted GitHub execution remains unverified. Deployment sub-phase 0.5 is deferred at the user's request.
- 2026-10-18 — Completed Phase 0.3 locally on `feature/dev`: added safe environment templates, reproducible Make targets, a backend Docker image, README setup/run/test/deploy-preparation instructions, Docker context exclusions, and Phase 0 decisions. Verified `make setup`, `make test`, `npm run build --prefix frontend`, `make docker-build`, a container health smoke test, and a local `curl` health smoke test. `make test` passes with one existing Starlette deprecation warning.
- 2026-10-17 — Renamed the development branch from `dev` to `feature/dev`, pushed `origin/feature/dev`, and set the local `origin/HEAD` pointer to `origin/main`. The GitHub remote still reports `dev` as its default; changing that requires authenticated GitHub CLI access, after which the legacy remote `dev` can be deleted.
- 2026-10-17 — Phase 0.2 frontend verified locally without backend or Supabase credentials: `npm ci --no-audit --no-fund`, `npm run lint`, `npm run type-check`, `npm run format:check`, `npm test`, `npm run build`, and root `make test` all pass. The implementation and progress record are committed on `feature/dev` and pushed to `origin/feature/dev`.
- 2026-10-17 — Phase 0.1 was committed on `dev` as `5350b55` (`feat(0.1): add backend health baseline`). Checks passed: `make test` reports 1 passed; Ruff lint and format checks pass; `git check-ignore -v .env` confirms the existing root environment file is ignored. The backend test uses CPython 3.12.14 from `uv`'s managed environment.
- 2026-10-17 — Phase 0.1 implementation started: initialized `dev`, added reproducibility files, created the FastAPI health endpoint and test, generated the backend lockfile, and verified the existing root `.env` is ignored. The first `uv` lock/check provisioned managed CPython 3.12.14 because `python3.12` was not on `PATH`.
- 2026-10-17 — Planned Phase 0 in full. No user decision is needed for local sub-phases 0.1–0.4; deployment sub-phase 0.5 needs provider and credential decisions.
- 2026-10-17 — Read `docs/AGENT.md`, `docs/PRD.md`, `docs/PHASES.md`, and `docs/SETUP_ENV_AND_DATABASE.md`; found no application scaffold, root `PROGRESS.md`, or Git repository. Used `docs/PHASES.md` as the lifecycle source because the other phase filenames are absent. An empty `docs/PROGRESS.md` exists, but the root `PROGRESS.md` remains the canonical record required by `AGENT.md`.
