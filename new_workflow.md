# New Workflow — Unified Conversational AI Data Analyst (`new_workflow.md`)

> Living status + full-context document for the current product transformation.
> Created/updated during the `feature/dev` branch work on the unified chat + orchestrator + reports plan.

This file is the consolidated record of the **new workflow** for InsightFlow AI:

1. Complete state persistence (frontend + agent) in PostgreSQL.
2. Completely redesigned user workflow (one unified chat instead of Datasets / Cleaning / Validation / Analysis).
3. Real-time agent activity and chat streaming via SSE + persisted events + replay.
4. Human-in-the-loop (HITL) after analysis before any dashboard/report generation.
5. Short-term conversation memory + long-term PostgreSQL memory (create/store/retrieve/update/summarize/score/expire; **pgvector embedding storage implemented** — live run pending).
6. Dashboards and reports persisted in PostgreSQL, listed on dedicated pages, reopenable, regenerable, report PDF export on demand.

---

## 1. Objective (current target state)

Transform InsightFlow AI into a **persistent, conversational AI data analyst**:

- One chat interface is the main working directory.
- The agent autonomously ingests → cleans (only when needed) → validates → analyzes uploads.
- Real streaming of *actual persisted* execution events; replay on reconnect; no fake progress.
- Waits for human-in-the-loop after analysis.
- Dashboards and reports persisted in Postgres, listed on dedicated pages, linked to conversation/analysis, regenerable, PDF export.

---

## 2. Workflow phase map (new workflow vs. old `docs/PHASES.md`)

| Phase | Scope | Status |
|---|---|---|
| Phase 0 | Foundation/tooling | Done (pre-existing) |
| Phase 1 | DB, auth, project CRUD | Done (pre-existing) |
| Phase 2 | Upload/validation/storage | Done (pre-existing) |
| Phase 3 | Profiling/quality report | Done (pre-existing) |
| Phase 4 | Mapping/cleaning/validation | Done (pre-existing) |
| Phase 5 | Deterministic analytics/KPI | Done (pre-existing) |
| Phase 6 | Agent (LLM tool-calling) | Done (pre-existing; now wrapped by orchestrator) |
| Phase 7 | **NEW WORKFLOW** — unified agent orchestration/chat | **In progress / implemented** |
| Phase 8 | Hardening/launch | Left (rate limiter re-enable pending) |

Within Phase 7 the implementation is broken into sub-phases, all currently **completed**:

1. **Phase 7.1 Database** — migrations `0003_chat_memory_agent_state.sql`, `0004_agent_orchestrator_uploads_reports.sql`.
2. **Phase 7.2 Backend services** — orchestrator, events, memory, report content, PDF, auto-analysis, document ingest.
3. **Phase 7.3 Backend API** — chat endpoints (upload/state/actions/SSE), reports endpoints, workspace auto-create.
4. **Phase 7.4 Backend wiring** — `main.py` lifespan, `recover_stale_tasks`, routers.
5. **Phase 7.5 Frontend chat** — `ChatWorkspace`, `/chat` route, workspace shell nav, API clients.
6. **Phase 7.6 Frontend dashboards/reports/home/auth** — new list/detail routes, new links/copy, home auth-aware.

---

## 3. Full end-to-end process (as implemented on `feature/dev`)

1. **Auth**: Supabase JWT verified by FastAPI on every protected route; ownership via `owner_id_for(user)`; error envelope `{error: {code, message, next_step, request_id}}`.
2. **Workspace bootstrap**: `GET/POST /api/v1/workspace` auto-creates one workspace project per user; frontend uses it for all lists.
3. **Chat session**: `POST /api/v1/projects/{project_id}/chat/sessions` (create/list), conversation persisted in `conversations`/`messages`.
4. **Send message + files**: `POST .../messages` with multipart `content` + `files` → persists user message, creates `Upload` rows + `AgentTask`, deterministic pipeline kickoff.
5. **SSE stream**: `GET .../stream` — replays persisted `agent_thoughts` then tails `event_bus` + DB-backed event tail for cross-worker/reconnect resilience.
6. **Agent task state**: `GET .../state`; `POST .../actions` (HITL) persists decision (`dashboard` / `report` / `both` / `follow_up`).
7. **Orchestrator**: deterministic checkpointed pipeline (user-selected); LLM only for intent/narration/planning, never computes numbers. Checkpoints via `AgentTask` (`step_index`, `completed_steps`, `attempts`, `lease_expires_at`, `dataset_id`, `analysis_run_id`, `dashboard_id`, `report_id`).
8. **Recovery**: `recover_stale_tasks` on app lifespan; resumes from last checkpoint, no duplicate work.
9. **Analysis → HITL**: after analysis, agent emits structured summary; waits for user decision.
10. **Decision**: create dashboard / generate report / both / follow-up → task runs → result persisted.
11. **Reports**: list/detail/regenerate/PDF endpoints; report content built from persisted data only; PDF rendered deterministically from persisted report JSON on demand (not stored).
12. **Dashboards**: stored specs + widget views resolved from persisted analysis results; values never recomputed in browser.
13. **Frontend**: `/chat` (main), `/dashboards`, `/reports`, `/reports/[reportId]`, `/dashboards/[dashboardId]`; nav = Chat / Dashboards / Reports.

---

## 4. Changes — completed in this session/branch

### 4.1 Backend
- `backend/app/services/orchestrator.py` (new): checkpointed pipeline, stage logic, HITL actions, recovery.
- `backend/app/services/{events,memory,report_content,pdf,auto_analysis,document_ingest}.py` (new).
- `backend/app/api/endpoints/{chat,reports,workspace}.py` (new/rewritten).
- `backend/app/main.py`: lifespan binds `event_bus` loop, calls `recover_stale_tasks`, includes `workspace_router`.
- `backend/app/db/models.py`, repositories (`agent_tasks`, `agent_thoughts`, `agent_memories`, `conversations`, `messages`, `dashboards`, `reports`, `uploads`, `analytics`).
- `backend/app/schemas/{chat,reports,workspace,report_content}.py`.
- `backend/app/core/errors.py`: added `ReportNotFoundError`, `ReportContentInvalidError`, `DashboardSpecInvalidError`.
- Deleted: `backend/app/services/chat_agent.py` (no stale imports remain; only stale `__pycache__` binary matched earlier, cleared by subsequent runs).
- `backend/app/main.py` ruff fixes applied (import sorting, `asyncio.TimeoutError` → `TimeoutError`).

### 4.2 Database / migrations / scripts
- `supabase/migrations/0004_agent_orchestrator_uploads_reports.sql` (new): `uploads`, `reports` tables + indexes + RLS + cascades.
- `scripts/check_migration.py`: updated for migrations `0001..0004` (chat tables, orchestrator tables/columns).

### 4.3 Frontend
- Deleted legacy: `features/{datasets,analyses,projects}`, all `app/projects/**` routes, `DashboardBuilder*`, `DashboardWorkspace`, `DashboardRoute`, reports `ExportDialog`/models/`ReportsWorkspace`/`ReportView`/`ReportsRoute`.
- Moved `DatasetStates.tsx` → `features/workspace/States.tsx`; updated all imports.
- Rewrote `WorkspaceShell` with Chat / Dashboards / Reports nav + optional sign-out.
- New `ChatWorkspace.tsx`, `/chat` page, `/dashboards`, `/reports`, `/reports/[reportId]` pages.
- New/rewritten API clients: `lib/api/chat.ts`, `lib/api/reports.ts`, `lib/api/workspace.ts`, `lib/api/dashboards.ts`.
- Removed unreferenced legacy API clients and their tests: `cleaning`, `datasets`, `exports`, `mapping`, `projects`, `validation`, `versions`. Kept `metrics.ts`/`dashboards.ts`, which the saved-dashboard views still use.
- `HomeLandingPage.tsx`, `lib/auth/redirect.ts` (`DEFAULT_AUTH_REDIRECT = "/chat"`), `lib/api/client.ts` (exported `apiBaseUrl`).

### 4.4 Docs
- `docs/AGENT_CHAT_REDESIGN_PLAN.md`, `docs/NEW_PLAN.MD` updated.

---

## 5. Completed checklist (as of latest checkpoint)

### Backend — ✅ complete
- Backend ruff check/format: **pass** (after auto-fixes).
- `scripts/check_migration.py`: **pass**.
- Full backend pytest: **420 passed** in the full run, plus **2 rate-limit guard tests** (422 total). The 420 include 45 new tests for workspace, report persistence/PDF, orchestrator checkpointing/HITL, memory, and chat endpoints.
- App factory import smoke check: pass.
- Fixed a real lease bug in `AgentTaskRepository.claim`: a SQL expression was evaluated as a Python bool (`started_at=AgentTask.started_at if ... else now`), which raised `TypeError` on every claim. Now uses `func.coalesce(...)` with `synchronize_session=False`.
- Re-enabled rate limiting: `RATE_LIMIT_ENABLED` (default `true`) and `RATE_LIMIT_DEFAULT` (default `100/hour`) in settings, wired into `core/limiter.py`; `tests/conftest.py` disables it before app imports.
- Live uvicorn smoke test passed end to end against a temporary SQLite DB: workspace → session → CSV upload → ingest/assess/clean/validate/analyze → HITL → SSE replay → `both` action → dashboard + report → 12-section report detail → PDF (5315 bytes) → regenerate.
- Fixed a real cleaning bug found by the smoke run: the autonomous plan built `NormalizeColumnNamesOperation`, `MissingValuesOperation`, and `FlagDuplicatesOperation` without their required `operation` discriminator, so any dataset needing cleaning failed. Extracted `_default_cleaning_plan` and added a regression test.
- Fixed a real HITL bug found by the smoke run: `chat_action` was synchronous, so `start_task` raised `RuntimeError: no running event loop`. The endpoint is now `async def`, with a regression test that asserts scheduling happens on the event loop.

### Frontend — ✅ complete
- `tsc --noEmit`: **pass**.
- ESLint (`--max-warnings=0`): **pass**.
- Prettier `--check`: **pass**.
- Vitest: **40 passed / 10 files** — the 3 copy/link assertions were updated to the chat-first workflow (`Create with chat`, `/chat`, `Continue in chat`). The count dropped after unreferenced legacy API tests were deleted.
- Stream replay safety: `agentSlice.addThought` now ignores duplicate thought IDs, so reconnecting/replaying persisted events no longer duplicates the activity list.

---

## 6. Left / remaining work (ordered)

1. **Smoke test** new endpoints against SQLite: workspace, chat upload/state/actions/stream, reports list/detail/regenerate/pdf. *(Endpoint tests now exist; a live server smoke run is still useful.)*
2. **Full gate**: ✅ verified — backend ruff + format + migration check + pytest (420 passed + 2 guard tests; latest full run incl. all new suites: **424 passed**); frontend eslint + tsc + prettier + vitest (40 passed).
3. **Legacy cleanup audit**: ✅ unreferenced API clients/tests removed; remaining `metrics`/`dashboards` are actively used.
4. **Commit & push**: ✅ pushed to `origin/feature/dev` (`c659392`); PRs #50/#51 merged, #52 open (fixes + pgvector).
5. **Production hardening**: rate limiting re-enabled; pgvector embedding storage implemented (migration `0005`, vector type, embedder, retrieval, tests); live pgvector run pending.

---

## 7. Open items / current known issues

- Live-server smoke run ✅ passed against uvicorn + temporary SQLite (upload, pipeline, HITL, SSE replay, dashboard, report, PDF, regenerate). It found and we fixed two real bugs: invalid cleaning operations and a sync HITL action endpoint with no event loop.
- Rate limiting is enabled by default (`RATE_LIMIT_ENABLED=true`, `RATE_LIMIT_DEFAULT=100/hour`) and automatically disabled under pytest via `backend/tests/conftest.py`, so route limits never accumulate across tests.
- pgvector embedding storage implemented in code (`VectorType` → pgvector `vector(384)` on Postgres / JSON on SQLite, deterministic hashing embedder, semantic scoring + pgvector-ordered retrieval); `0005_agent_memory_embeddings.sql` added; tests added in `tests/test_memory_embeddings.py`; **433 backend tests passed**. **Scenario 7 (cross-conversation retrieval) verified by tests** (`test_memory_service.py`); `memory.retrieve()` not yet wired into chat follow-up responses (canned message path) — tracked in `progree.md` P2 candidate.
- SSE live queue is in-process only; persisted-event DB tail handles cross-worker/reconnect (designed, needs live verification).
- `short_term_context` orders messages by `created_at` only; SQLite second-precision timestamps can tie in tests. Production Postgres uses microsecond timestamps.

---

## 8. Key decisions (locked)

- Orchestrator: deterministic checkpointed pipeline; LLM only for intent/narration/planning, never computes numbers.
- Legacy pages/components: deleted, not redirected.
- One auto-created workspace per user; no manual project creation.
- Chat is primary workspace view; nav becomes Chat / Dashboards / Reports.
- Deterministic services (`cleaning.py`, `validation.py`, `analytics.py`, `dashboards.py`, `reports.py`) kept as computation layer.
- SSE via authenticated `fetch` streaming (Authorization header); persisted-event replay; EventSource/token-query not required.
- Dashboard/report pages use auto workspace project (`POST /api/v1/workspace`), not route project IDs.
- PDF generated deterministically from persisted report JSON on demand; not stored as duplicate state.

---

## 9. Constraints honored

- PostgreSQL is source of truth; file binaries in persistent storage with metadata in Postgres; no frontend-only persistence for critical state.
- No placeholders/mocks; preserve auth/authz and working features.

---

## 10. Full context snapshot (latest session work)

- Backend integration completed: reports endpoints rewritten (`/api/v1/projects/{project_id}/reports`, `/api/v1/reports/{report_id}`, `/regenerate`, `/pdf`, `/dashboards/{dashboard_id}/report`), report schemas extended (`Report`, `ReportSummary`, `ReportListResponse`, `ReportDetail`, `ReportContentInvalidError`, `ReportNotFoundError`), `main.py` lifespan + workspace router wired, ruff autofixes applied, migration static check passed, backend full pytest **375 passed**.
- Backend test coverage added in this session:
  - `backend/tests/test_workspace_api.py` — auto-create, idempotency, owner isolation, auth.
  - `backend/tests/test_report_persistence.py` — list/detail/regenerate/PDF, invalid content, owner scoping, deterministic PDF.
  - `backend/tests/test_orchestrator_pipeline.py` — stage order, checkpoint resume, duplicate prevention, lease blocking, HITL actions, failure persistence, stale-task recovery.
  - `backend/tests/test_memory_service.py` — summarization, short-term context, remember/dedupe/retrieve/score/update/expire, owner scoping.
  - `backend/tests/test_chat_api.py` — session CRUD, upload persistence, unsupported types, state, HITL actions, SSE replay.
- Fixed lease claim bug in `backend/app/db/repositories/agent_tasks.py` (`func.coalesce` + `synchronize_session=False`).
- Frontend files created during this session: `src/app/chat/page.tsx`, `src/app/dashboards/page.tsx`, `src/app/reports/page.tsx`, `src/app/reports/[reportId]/page.tsx`, `src/features/dashboards/DashboardListRoute.tsx`, `src/features/reports/ReportsRoute.tsx`, `src/features/reports/ReportDetailRoute.tsx`, `src/features/reports/ReportView.tsx`, `src/lib/api/workspace.ts`, rewritten `src/lib/api/chat.ts`, `src/lib/api/reports.ts`, `src/features/workspace/ChatWorkspace.tsx`, rewritten `src/features/workspace/WorkspaceShell.tsx`.
- Frontend quality gates: `tsc --noEmit` pass, ESLint pass, Prettier pass, Vitest **40 passed**.
- Added stream-replay dedupe in `frontend/src/store/slices/agentSlice.ts`.

---

## 11. Quick status table

| Area | Status |
|---|---|
| Backend tests (pytest) | ✅ 420 full run + 2 rate-limit guards; 424 passed with all suites run this session |
| Backend ruff | ✅ pass |
| Migration check | ✅ pass (incl. `0005_agent_memory_embeddings.sql`) |
| Backend app import | ✅ pass |
| Frontend tsc | ✅ pass |
| Frontend ESLint | ✅ pass |
| Frontend Prettier | ✅ pass |
| Frontend Vitest | ✅ 40 passed |
| Backend new tests (orchestrator/reports/workspace/chat/memory) | ✅ written |
| Endpoint smoke tests (SQLite) | ✅ live uvicorn smoke passed end to end |
| Full `make test` | ✅ backend 433 passed; frontend 40 passed; lint/format/migrations pass |
| Rate limiting | ✅ re-enabled by default; disabled under pytest |
| Live uvicorn smoke | ✅ passed (upload → HITL → SSE → action → dashboard → report → PDF → regenerate) |
| Commit/push/PR | ✅ pushed `c659392` to `origin/feature/dev`; PRs #50/#51 merged, #52 open (now includes cleaning/HITL fixes + pgvector) |
| pgvector embeddings | ✅ implemented; Scenario 7 cross-conversation retrieval tests added; backend 433 passed (baseline) |
