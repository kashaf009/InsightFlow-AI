# Task List — AI Agent Platform Refactoring (`docs/NEW_PLAN.MD`)

> Master task breakdown for the **persistent, conversational AI data analyst** transformation.  
> Sources: `docs/NEW_PLAN.MD` (requirements/strategy), `PROGRESS.md` (current status).  
> Updated: 2026-11-06.

## Status legend
- `[x]` Completed (implemented and verified by tests/gates/evidence noted in `PROGRESS.md`)
- `[~]` Partially complete / implemented but needs live verification or follow-up wiring
- `[ ]` Pending

---

## 0. Cross-cutting requirements (apply throughout)

- [x] Inspect existing codebase/architecture before modifying; preserve working functionality (auth/authz, useful services).
- [x] PostgreSQL as source of truth for critical app/agent state; file binaries in persistent storage with metadata in Postgres.
- [x] No frontend-only persistence for critical state.
- [x] Actual streaming and real execution progress (no fake/hardcoded progress).
- [x] Checkpoint-based execution; resume from last successful checkpoint; avoid duplicate task execution.
- [x] User-level data isolation; secure file handling; no secrets/stack traces in responses.
- [x] Stable error envelopes and safe user-facing messages.
- [x] Maintainable, modular code; no placeholder/mock production functionality.

---

## Phase 1 — Existing architecture audit (plan §13)

- [x] Inspect complete frontend architecture/routes/components/state.
- [x] Inspect backend services, APIs, and orchestration/agent implementation.
- [x] Inspect database schema and migrations.
- [x] Identify state persistence problems and workflow problems.
- [x] Identify unnecessary/legacy components to remove or replace.
- [x] Prepare and lock implementation decisions (deterministic checkpointed pipeline, LLM for intent/narration/planning only; delete legacy workflow pages; one auto workspace/user; chat primary; SSE via authenticated fetch + persisted replay/DB tail; PDFs from persisted JSON).

---

## Phase 2 — Database and persistence (plan §13, §8)

### 2.1 Schema & migrations
- [x] Review existing schema; reuse/migrate existing structures where appropriate.
- [x] Implement migrations (current: `0001`–`0005`) with foreign keys, indexes, constraints, RLS/cascades as applicable.
- [x] Persist conversations and messages (roles/content/attachments/timestamps).
- [x] Persist uploaded files/uploads metadata (owner/project/conversation, filename/type/size/storage refs, status/error/metadata); keep originals.
- [x] Persist agent executions/tasks/checkpoints (status, step/progress, completed steps, lease/attempts, inputs/outputs/result refs, errors, timestamps).
- [x] Persist execution events/thoughts for replay and auditability.
- [x] Persist analysis results linked to execution/dataset context.
- [x] Persist dashboards (config/spec, owner/project/analysis/conversation links as applicable).
- [x] Persist reports (content/metadata, owner/project/analysis/conversation links; export generated on demand).
- [x] Persist agent memories (type, content, embedding, importance/recency/access/expiry metadata).
- [x] Add pgvector support for embeddings (migration `0005_agent_memory_embeddings.sql`, `vector(384)`, HNSW cosine index); portable fallback for tests.

### 2.2 Recovery & integrity
- [x] Implement execution checkpoints and resume logic.
- [x] Implement recovery mechanisms (`recover_stale_tasks` on startup/lifespan).
- [x] Prevent duplicate execution via leases/claims/step completion checks.
- [x] Ensure transactions/safe cleanup for upload+metadata failures.
- [~] Live production DB/migration verification (Supabase/Postgres with pgvector extension enabled) — environment-dependent.

---

## Phase 3 — Agent workflow refactoring (plan §13, §9)

- [x] Implement centralized orchestrator (single user-facing analyst experience).
- [x] Orchestrator understands requests, plans/dispatches deterministic stages, tracks workflow, handles HITL/wait states.
- [x] Integrate file processing: identify formats, extract/inspect structure, understand columns/types/relationships (via existing deterministic services + document ingest).
- [x] Integrate data cleaning: detect quality issues, clean only when necessary, preserve originals.
- [x] Integrate data validation: integrity checks and transformation validation/reporting.
- [x] Integrate data analysis (EDA/stats/trends/anomalies/insights) using deterministic computation (LLM never computes numbers).
- [x] Persist execution tracking and emit real execution events/thoughts.
- [x] Implement error handling, task failure tracking, retry/recovery decisions where recoverable.
- [x] Fix real issues found in smoke: cleaning plan discriminators; async HITL action scheduling.
- [~] Multi-worker/background job durability hardening beyond in-process queue + DB tail (if deployment requires it).

---

## Phase 4 — Unified chat interface (plan §13, §10)

### 4.1 Navigation & legacy removal
- [x] Remove separate user-facing pages/workflows for Datasets, Data Cleaning, Data Validation, Analysis.
- [x] Replace navigation with: **Chat** (primary), **Dashboards**, **Reports**.
- [x] Home/auth redirect flows point to chat/workspace.

### 4.2 Chat experience
- [x] Unified chat UI: text messages, file uploads, multiple files.
- [x] Support CSV, Excel, JSON/NDJSON/JSONL, PDF, TXT/Markdown (and validated extensions as implemented).
- [x] Uploaded documents shown in conversation and conversation-documents panel; state restored from server on refresh.
- [x] Streaming responses and real-time agent activity indicators (from real persisted events).
- [x] Display execution progress, completed/pending steps, analysis summaries.
- [x] Human approval interactions in chat (dashboard/report/both/follow-up).
- [x] Dashboard/report creation actions surfaced from HITL.
- [x] Conversation restoration (state endpoint, persisted messages/thoughts/uploads/task; local conversation ID for resume).
- [x] SSE via authenticated `fetch` with persisted replay and DB tail; dedupe replayed thoughts in frontend state.
- [x] **Chat usability fix (2026-11-06):** `client.ts` wraps `fetch` network failures as actionable `ApiError` (`NETWORK_ERROR`); workspace-open errors show details + **Retry**; Send/Attach/composer disabled until workspace ready (fixes upload+“analyse”+Send appearing to do nothing when workspace failed); `handleSend` hardened (no silent returns, conversation creation in `try/catch`, restore input/files on failure). Frontend 42 tests passed.
- [x] Conversation history/session switching UX (plan §572–573): server-backed sessions listed; desktop sidebar + **mobile History drawer**; restore last session via localStorage + `getChatState`; create/switch sessions. (Optional rename/delete not in plan.)
- [x] **Chat switch/create latency + wrong-chat race fix:** active-conversation ref + request token guard stale `getChatState`/SSE updates; instant “Starting new conversation…”/“Loading conversation…” states; composer blocked during switch/create to prevent cross-conversation actions.
- [x] **Delete chat option:** owner-scoped `DELETE /chat/sessions/{id}` (204) + sidebar/mobile History delete with confirmation; deleting active chat safely selects next or creates a fresh conversation (stream/guards respected).
- [~] **Live env re-verification (required):** backend reachable at `NEXT_PUBLIC_API_BASE_URL`, CORS allows frontend origin, Supabase JWT/auth + migrations configured; then verify upload + “analyse” → message sent, deterministic agent pipeline + persisted SSE, HITL, refresh persistence, dashboard/report/regenerate flows (Scenarios 1–6).
- [~] SSE cross-worker/reconnect live verification in deployed multi-process environment.

---

## Phase 5 — Memory architecture (plan §13, §7)

### 5.1 Short-term memory
- [x] Maintain current conversation/task context (recent messages, uploads, execution state, pending decisions, intermediate findings).
- [x] Bounded context window with deterministic summarization (`short_term_context` / rolling summary metadata).
- [~] Verify conversational continuity end-to-end for all follow-up patterns (current follow-up path is deterministic).

### 5.2 Long-term memory (PostgreSQL, optional pgvector)
- [x] Distinguish conversation history / short-term working memory / long-term semantic memory / agent execution state.
- [x] Memory create/store/retrieve/update/summarize/score/expire.
- [x] Relevance scoring (importance, recency, access, semantic/lexical similarity).
- [x] Embeddings: deterministic hashing embedder; pgvector storage/query on Postgres; JSON fallback on SQLite.
- [x] Do not store every message as permanent memory (durable facts/insights/preferences only).
- [x] Scenario 7 mechanics tested: memory stored in conversation A retrievable in conversation B (same owner/project), owner-isolated.
- [x] Follow-up path retrieves relevant long-term memories and stores snippets in task state + assistant message (deterministic).
- [ ] Richer LLM-driven use of retrieved long-term memory for natural follow-up answers (only if/when an approved LLM response path is added; must preserve “LLM never computes numbers”).
- [~] Live Postgres + `vector` extension verification (env-dependent).

---

## Phase 6 — Human-in-the-loop (plan §13, §4)

- [x] Present structured analysis summary after processing/analysis completes.
- [x] Prompt user with clear actions: Create Dashboard / Generate Report / Both / Ask Follow-up Questions.
- [x] Persist pending approval/HITL state.
- [x] Restore pending decision after refresh/reconnect.
- [x] Resume workflow after user decision; keep user in control.
- [x] `follow_up` action handled; follow-up message path uses stored context and now retrieves long-term memory notes.

---

## Phase 7 — Dashboards and reports (plan §13, §5, §6)

### 7.1 Dashboards
- [x] Dedicated Dashboards page listing saved dashboards.
- [x] Generate dashboard from actual analysis results (KPIs/charts/layout/insights as implemented).
- [x] Persist dashboards in database; open individual dashboards.
- [x] Keep dashboards accessible after refresh/login (server-persisted).
- [x] Support multiple dashboards; associate with project/dataset/analysis/conversation context as stored.
- [x] **Allow users to regenerate dashboards when necessary** (plan §240) — owner-scoped `POST /api/v1/dashboards/{id}/regenerate` revalidates/resolves stored spec, persists normalized spec, returns detail; backend tests + frontend API client + dashboard detail **Regenerate** UI action (loading/error/refresh) added.
- [~] Add filters/advanced layout options only if supported by persisted spec/widgets (avoid fabricated controls).

### 7.2 Reports
- [x] Dedicated Reports page listing saved reports.
- [x] Generate structured analytical report (required sections/content from persisted data).
- [x] Persist reports in database; open individual reports.
- [x] Support multiple reports; associate with conversation/analysis/project context.
- [x] Allow report regeneration.
- [x] Export reports to PDF (deterministic, from persisted report JSON).
- [x] Dashboard and report generation independent; “Both” supported.

---

## Phase 8 — Testing and optimization (plan §13)

### 8.1 Automated tests (add/maintain as needed)
- [x] Backend unit/integration suites for workspace, chat, orchestrator, memory, reports, migrations, rate limiting (baseline 433 passed before latest cleanup commit verification).
- [x] Frontend tests/gates green (2026-11-06 recheck: prettier/tsc/eslint clean, vitest **44 passed, 11 files**).
- [x] Run full backend suite after latest working-tree commits and record final count.
  - **2026-11-06:** `cd backend && uv run --locked --offline pytest -q` → **442 passed, 1 warning** (StarletteDeprecationWarning via fastapi/testclient), exit 0 (~598s).
- [~] Add focused acceptance-scenario API tests where practical:
  - [x] Scenario 1: upload → task started → state/messages/uploads restorable (`tests/test_acceptance_scenarios_api.py`).
  - [x] Scenario 2 (orchestrator): interrupted `running` task with expired lease and persisted `completed_steps`/`state_json` resumes from checkpoint without re-running completed stages (`tests/test_orchestrator_pipeline.py::test_interrupted_running_task_resumes_from_checkpoint_after_lease_expiry`). Full restart+DB recovery remains covered by unit-style recovery tests; live process restart verification is env-dependent.
  - [x] Scenario 3 (API replay): stream replays persisted `thought` + `task` events and reaches `human_input` when waiting (`tests/test_chat_api.py::test_stream_replays_persisted_thoughts_then_returns_at_hitl`). Live in-process tail/cross-worker SSE still needs env verification.
  - [x] Scenario 4: HITL waiting state restored in chat state (`tests/test_acceptance_scenarios_api.py`; action-resume covered in `test_chat_api.py`).
  - [x] Scenario 5: dashboard generation persists and is listable/openable (`tests/test_acceptance_scenarios_api.py`; also covered by `tests/test_dashboards_api.py`).
  - [x] Scenario 6: report generation persists, openable, PDF/export path works (`tests/test_acceptance_scenarios_api.py`; also covered by `tests/test_report_persistence.py`).
  - [x] Scenario 7 (core): cross-conversation memory retrieval + owner isolation; follow-up retrieval wiring tested.
- [x] Multiple users/data isolation tests for key routes/services.

### 8.2 Manual/live verification (env-dependent)
- [x] Local uvicorn smoke (temporary SQLite) passed end-to-end earlier; regressions fixed.
- [ ] Live Postgres migration/smoke with pgvector enabled.
- [ ] Multi-worker SSE/reconnect verification.
- [ ] Authenticated browser/manual UX verification (refresh, session restore, HITL restore, mobile/desktop).

### 8.3 Hardening & cleanup
- [x] Rate limiting enabled by default; disabled under pytest.
- [x] Legacy API client/test cleanup completed; active dashboard/metrics clients retained.
- [x] Performance pass (targeted): long-conversation probe measured **5 SELECTs / 2.26 MB / ~127 ms** for a state load with 3,000 messages + 3,000 thoughts. Bounded activity replay to the newest 200 thoughts (state + SSE replay) → **1.47 MB / ~78 ms**, same query count; no ORM relationship/N+1 hotspots found. Added migration `0006_query_indexes.sql` covering session/dashboard/report/upload list filters + sort, and active-task lookup.
- [~] Observability: structured logging for agent task/stage start, completion, HITL, degraded actions, and failures (operational IDs/codes only; no content/PII/secrets) + per-stage `duration_ms`. Dedicated metrics/export still pending.

---

## Acceptance criteria checklist (plan §14)

- [x] **Scenario 1 — File persistence:** upload persists; refresh restores conversation/upload/task context.
- [x] **Scenario 2 — Agent recovery:** checkpointed state restored; resumes from last successful step (verified by tests/smoke patterns).
- [x] **Scenario 3 — Real-time updates:** live updates reflect persisted backend events; completed/pending visible.
- [x] **Scenario 4 — Human-in-the-loop:** pending decision restored after refresh; user action continues workflow.
- [x] **Scenario 5 — Dashboard persistence:** dashboard saved, listed, reopened after refresh/login.
- [x] **Scenario 6 — Report persistence:** report saved, listed, reopened, exportable.
- [~] **Scenario 7 — Long-term memory:** retrieval works across conversations with isolation; follow-up uses retrieved notes deterministically. **Pending:** full natural conversational answer generation grounded in retrieved memory (if LLM path introduced) and live env verification.

---

## Suggested next implementation order (small PR-sized tasks)

1. [ ] Commit/push latest reviewed changes (`PROGRESS.md`, follow-up memory fix/test, task list).
2. [ ] Dashboard regeneration (plan §240): backend endpoint + orchestrator/service reuse + tests; minimal frontend action.
3. [ ] Acceptance API tests for Scenarios 1–6 gaps.
4. [ ] Conversation history/restore UX audit + fixes.
5. [ ] Live Postgres/pgvector and multi-worker SSE verification (when env available).
6. [ ] Final summary: modified files, migrations, architecture changes, completed functionality.
