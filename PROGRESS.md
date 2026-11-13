# Progress — InsightFlow AI (aligned to `docs/new_plan.md`)

> Single progress record for the **AI Agent Platform refactoring: persistence, memory & unified chat** plan (`docs/new_plan.md`).  
> Updated: 2026-11-07 (branch `feature/dev`).  
> Companion details: `new_workflow.md`. Baseline gates: backend **433 passed** (pre-P2.1 baseline), frontend **40 passed**.

## Status key
- `[x]` Completed (implemented and verified by tests/gates or explicit evidence noted)
- `[~]` In progress / partially complete / needs live verification
- `[ ]` Pending

---

## Current focus
- **Active:** Phase 8 (Testing & Optimization) — targeted scenario verification/fixes in small phases.
- **Last completed in this session:** **Dashboard & report optimization — dashboard deliverable shipped** (`4cbd292`, `d09331a`, `4e65d3b`, 2026-11-13). Added a deterministic `AnalyticsSnapshot` + presentation layer (KPIs with persisted deltas, up to 8 evidence-gated insights, intelligent chart specs with a distinct Deep Current accent per chart, quality/method/provenance), then rendered it on the dashboard detail page with an executive band, CSS-3D depth cards, one bounded WebGL depth field, insight cards, ordered chart sections, local PNG export and table alternatives. Legacy widget rendering remains the fallback; theme tokens unchanged. Backend 454 passed, frontend 59 passed, lint/type-check/build green. Live filtering remains deferred. **Previously:** long-conversation performance pass (bounded thought replay + indexes `0006`), Scenario 5/6 acceptance coverage, instant chat switching cache (`f514810`), full suite recorded (442 backend / 44 frontend).
- **Blockers / env gaps:** **Environment-dependent:** backend must be reachable at `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000/api/v1`), CORS must allow the frontend origin, and Supabase JWT/auth config must be valid for `/api/v1/workspace`. Live Postgres + pgvector verification; SSE cross-worker/reconnect live verification; authenticated browser/manual Scenario 1/3/4 re-verification after this fix still needed.

---

## Implementation phases (plan §13)

| Plan phase | Scope (summary) | Status | Notes |
|---|---|---|---|
| Phase 1 | Existing architecture audit | [x] Completed | Audit performed; decisions locked (deterministic checkpointed pipeline, delete legacy pages, auto workspace, chat primary, SSE via fetch + replay). |
| Phase 2 | Database and persistence | [x] Completed | Migrations `0001–0006`; conversations/messages/uploads/executions/tasks/events/analysis/dashboards/reports/memories persisted; checkpoints + recovery; list-path indexes. |
| Phase 3 | Agent workflow refactoring | [x] Completed | Centralized orchestrator, ingest/assess/clean/validate/analyze, HITL actions, persisted tracking, stale-task recovery, live smoke fixed real bugs. |
| Phase 4 | Unified chat interface | [~] Mostly complete | `/chat` primary; legacy UI removed; multi-file upload; SSE streaming + replay; conversation restoration/state endpoints; upload visibility + refresh restore. **This session:** fixed workspace-open/network error surfacing and silent send-no-op when workspace not ready (Retry, disabled composer until ready). **Remaining:** live authenticated/browser re-verification in a running env (backend/CORS/auth), full session-history UX polish, cross-worker SSE live check. |
| Phase 5 | Memory architecture | [~] Mostly complete | Short-term context/summary; long-term Postgres memory CRUD/score/expire; pgvector embeddings + retrieval implemented and tested; **live pgvector/real-LLM-context wiring beyond deterministic follow-up still limited**. |
| Phase 6 | Human-in-the-loop | [x] Completed | Analysis summary → dashboard/report/both/follow-up; pending decision persisted; actions resume checkpointed task; smoke verified. |
| Phase 7 | Dashboards and reports | [x] Completed | Persisted dashboards/reports, list/detail routes, regenerate report, PDF export, `both` action; dashboard values from persisted analysis. **2026-11-13:** dashboard presentation deliverable shipped (deterministic snapshot, KPI deltas, evidence-gated insights, per-chart accents, chart specs, 3D depth, PNG/table alternatives); legacy fallback retained. Report document/Excel work still pending. |
| Phase 8 | Testing and optimization | [~] In progress | **Full backend suite green:** 454 passed (2026-11-13). **Frontend gates green (2026-11-13):** prettier/tsc/eslint clean, vitest 59 passed (13 files), production build green. Scenario/acceptance tests added (1/2/3 replay/4/5/6), orchestrator logging+durations, targeted perf pass (bounded thought replay + indexes `0006`), live verification checklist (`docs/LIVE_VERIFICATION_CHECKLIST.md`). Remaining: live authenticated browser UX (Scenarios 1/3/4/5/regenerate/delete), multi-worker SSE/reconnect, live Postgres+pgvector, deduplicated operational metrics export. |

---

## Acceptance criteria (plan §14)

| Scenario | Status | Evidence / gaps |
|---|---|---|
| 1. File persistence | [~] Needs live re-verification | Upload persisted; chat state/restoration; live smoke passed previously. UI chat send/workspace readiness fixed this session — **re-verify upload + “analyse” + Send + refresh in a running env** (backend/CORS/auth). |
| 2. Agent recovery | [x] Completed | Checkpoints, lease/claim, `recover_stale_tasks`, orchestrator tests; live smoke continuity. |
| 3. Real-time updates | [~] Needs live re-verification | Persisted thoughts + SSE replay/tail; frontend streaming; no fake progress. UI send fixed — **re-verify end-to-end streaming**. Cross-worker live verification pending. |
| 4. Human-in-the-loop | [x] Completed | Pending decision persisted/restored; actions resume; smoke passed. |
| 5. Dashboard persistence | [~] Needs live re-verification | Dashboard saved in Postgres; list/detail routes; smoke passed. **Regenerate dashboard** (plan 5.240) complete (API + UI + tests); verify in running env. |
| 6. Report persistence | [x] Completed | Saved, listed, reopened, PDF export, regenerate; smoke passed. |
| 7. Long-term memory across conversations | [~] Partially complete | **Retrieval/storage mechanics verified by tests** (same owner/project, cross-conversation, owner-isolated). **Follow-up path now retrieves relevant long-term memories** and stores snippets in task state + assistant message (deterministic). Full conversational use of retrieved memory by an LLM/orchestrator response generation remains limited by the deterministic architecture. |

---

## Detailed checklist (by plan area)

### 1. State persistence
- [x] Frontend-critical state backed by API/DB (conversations, messages, uploads, task state, dashboards, reports).
- [x] Agent execution state persisted (task status, step/progress, checkpoints, errors, outputs/results references).
- [x] Checkpoint-based recovery; stale tasks recovered on startup.
- [x] Duplicate task execution prevented via leases/claim logic.

### 2. Unified workflow
- [x] Legacy Datasets/Cleaning/Validation/Analysis user-facing pages removed.
- [x] Single chat interface for text + multi-file uploads.
- [x] Autonomous ingest/clean (when needed)/validate/analyze pipeline.
- [x] Originals preserved; processed versions handled separately.

### 3. Real-time activity & streaming
- [x] SSE streaming of actual persisted execution events.
- [x] Event history persisted; replay on connect; reconnect tail.
- [x] Frontend shows activity/progress from real task/thought state.
- [~] Cross-worker in-process queue vs DB tail needs live multi-worker verification.

### 4. HITL
- [x] Analysis summary before dashboard/report generation.
- [x] Actions: Create Dashboard, Generate Report, Both, Ask Follow-up.
- [x] Pending approval state persisted and restorable.

### 5. Dashboards
- [x] Dedicated dashboards page; open saved dashboards.
- [x] Persisted specs/configuration; linked to analysis/project context.
- [x] Regenerate dashboard (plan 5.240): owner-scoped API + frontend client + UI action on dashboard detail + tests.

### 6. Reports
- [x] Dedicated reports page; open saved reports.
- [x] Structured content, persisted, regenerable.
- [x] PDF export.

### 7. Memory
- [x] Short-term memory: recent messages/uploads/current execution/pending decisions/context window via bounded summary.
- [x] Long-term memory in Postgres: create/store/retrieve/update/summarize/score/expire.
- [x] pgvector embeddings implemented (portable type; migration 0005); retrieval/scoring tested.
- [x] Scenario 7 cross-conversation retrieval tests added (`test_memory_service.py`).
- [x] Follow-up endpoint retrieves relevant long-term memories into task state and assistant message (`chat.py`, tested in `test_chat_api.py`).
- [~] Live Postgres+pgvector verification pending (env).

### 8. Architecture / data / security
- [x] Postgres as source of truth for critical state; binaries in private storage with metadata refs.
- [x] Auth/authz preserved; owner-scoped access patterns and tests.
- [x] Rate limiting re-enabled (disabled under pytest).
- [x] Stable error envelopes; no secrets/stack traces exposed by design.

---

## Recent phase log (small increments)

| ID | Change | Tests | Status |
|---|---|---|---|
| P1 (Scenario 7) | Cross-conversation long-term memory retrieval verified; added tests. | `test_memory_service.py` + `test_memory_embeddings.py` → 22 passed | [x] Committed (`30637b2`) |
| P2 (follow-up memory) | Follow-up path retrieves relevant long-term memory into task state/message (deterministic). | `test_chat_api.py`/memory suites green (per session) | [x] Committed (`cfc1a77`) |
| P3 (chat UX/state) | Uploads shown in chat; refresh restore via localStorage + server state. | Frontend gates green (40 passed at time) | [x] Committed (`dd05bb5`) |
| P4 (dashboard regenerate) | Dashboard regenerate API + tests + frontend client (UI pending). | `test_dashboards_api.py` → 10 passed | [x] Committed (`a446d3c`) |
| P5 (chat fix, this session) | Fixed “workspace could not be opened” / silent send no-op: network `ApiError` wrapping, actionable errors + Retry, composer disabled until ready, hardened `handleSend`. **Re-verify in running env** (backend/CORS/auth). | Frontend: vitest 42 passed (11 files), tsc/eslint/prettier clean | [x] Committed/pushed (`121ef13`, `d1449be`) |
| P6 (dashboard regenerate UI) | Plan 5.240 complete at UI level: `Regenerate` on dashboard detail, loading/error/detail refresh. | Frontend: vitest 44 passed (11 files), tsc/eslint/prettier clean | [x] Committed/pushed (`1ab8bef`) |
| P7 (conversation history UX) | Plan §572–573 audit/polish: mobile History drawer + session switching/restore UX; history/restore requirements satisfied. | Frontend: vitest 44 passed (11 files), tsc/eslint/prettier clean | [x] Committed/pushed (`ae725c3`) |
| P8 (chat race/latency fix) | Fixed wrong chat on rapid switch (stale state/SSE overwrite) and new-chat/switch perceived latency via active-conversation guards + instant UI states. | Frontend: vitest 44 passed (11 files), tsc/eslint/prettier clean | [x] Committed/pushed (`c086a1c`) |
| P9 (delete chat) | Owner-scoped delete conversation endpoint + frontend delete UI (sidebar + mobile History) with confirmation; safe active-chat handoff. | Backend: pytest chat_api 13 passed; Frontend: vitest 44 passed, tsc/eslint/prettier clean | [x] Committed/pushed (`2f8671d`) |
| P2.1 (Scenario 7 wiring) | Chat follow-up retrieves `memory.retrieve()` results, stores `relevant_memories` in task state, and includes deterministic note in assistant message. Fixed helper to accept dict memory snippets. | `test_chat_api.py` + memory suites → 34 passed | [~] Implemented/tested in working tree; needs commit with this PROGRESS.md cleanup |

---

## Next pending actions (priority order)
1. **Commit/push** P2.1 + PROGRESS.md cleanup (after review).
2. **Dashboard regeneration** (plan 5.240): add owner-scoped regenerate endpoint/service path + tests; small UI action if straightforward.
3. **Acceptance automation**: add focused API tests for file persistence restore, HITL restore, dashboard/report persistence/reopen where not already explicit.
4. **UX audit**: conversation history/restore sessions flow vs plan 572–573.
5. **Env-dependent verification**: live Postgres+pgvector; multi-worker SSE; authenticated browser checks.

## Risks / notes
- Deterministic pipeline is intentional; LLM narration/planning boundaries must be preserved when wiring memory into responses.
- SQLite timestamp precision can affect ordering tests; production uses Postgres.
- Do not mark live-provider/live-deployment checks complete without real evidence.
