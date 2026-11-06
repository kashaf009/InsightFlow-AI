# Progress — InsightFlow AI (new_plan.md execution)

> Living progress record. Created: 2026-11-06.  
> Source plan: `docs/new_plan.md`. Companion status: `new_workflow.md`.

## How to use
- Work in **small phases**. Each phase: implement → test → commit → ask for approval → (compact context, start next phase).
- Update this file **and** `new_workflow.md` as progress happens.

---

## 1. Plan audit vs current state (as of 2026-11-06)

### Mostly implemented (evidence in repo/tests)
| Plan area | Status | Evidence |
|---|---|---|
| State persistence (frontend + agent, checkpoints) | ✅ Implemented | Migrations 0001–0005; `AgentTask` checkpoints/leases; `recover_stale_tasks`; `new_workflow.md` |
| Unified chat workflow (replaces Datasets/Cleaning/Validation/Analysis pages) | ✅ Implemented | `/chat`, `/dashboards`, `/reports`; legacy pages removed; `WorkspaceShell` nav |
| Multi-file uploads + supported formats | ✅ Implemented | `chat.py` accepts `list[UploadFile]`; `document_ingest`/pipeline; smoke passed |
| Autonomous ingest→clean→validate→analyze | ✅ Implemented | `orchestrator.py` deterministic pipeline; smoke passed |
| Real-time streaming (SSE, persisted events, replay) | ✅ Implemented | `/stream` endpoint; persisted `agent_thoughts` replay + event tail; frontend streaming; dedupe in slice |
| HITL after analysis (dashboard/report/both/follow-up), persisted | ✅ Implemented | `chat.py` actions; orchestrator HITL; frontend actions; smoke passed |
| Dashboard generation & persistence | ✅ Implemented | Persisted specs/widgets; list/detail routes; smoke passed |
| Report generation, persistence, PDF export | ✅ Implemented | Reports endpoints, `report_content`, deterministic PDF; smoke passed |
| Short-term + long-term PostgreSQL memory, pgvector embeddings | ✅ Implemented (live pgvector pending) | `memory.py`, `VectorType`, migration `0005`, 433 backend tests incl. 9 embedding tests |
| Auth/rate limiting/ownership | ✅ Implemented | Supabase JWT, owner scoping, rate limit re-enabled (off in tests) |
| Test gates | ✅ Green | Backend 433 passed, ruff/migrations ok; Frontend 40 passed, tsc/eslint/prettier ok |

### Gaps / items needing focused work (Phase 8 / acceptance criteria)
| Gap | Priority | Notes |
|---|---|---|
| **Scenario 7: cross-conversation long-term memory retrieval** | High (next) | pgvector/embeddings exist; need explicit test proving memory from conversation A is retrievable in conversation B (same owner/project) and not leaked across owners. |
| **Dashboard regeneration** (plan 5.240) | Medium | Reports have regenerate; dashboards lack API/UI regenerate. |
| SSE cross-worker/reconnect live verification | Medium | Design uses DB tail; needs real multi-worker/live check (env-dependent). |
| Live Postgres + pgvector extension verification | Medium | Env-dependent; migration/tests written. |
| Conversation history / restore sessions UI completeness | Medium | Backend + frontend have list/switch pieces; verify full UX matches plan 572-573. |
| Dashboard/report association to conversation in all views | Low/verify | Check schema links and UI surfacing. |
| Full acceptance-scenario automated coverage (1–7) | Medium | Smoke covered 1–6 flows; codify as tests where practical. |
| `short_term_context` timestamp tie on SQLite | Low | Prod Postgres fine; test-only nuance noted. |

---

## 2. Phase plan (small, sequential)

| Phase | Scope | Status | Commit |
|---|---|---|---|
| **P1** | Cross-conversation long-term memory retrieval (Scenario 7): tests + fix if needed | ✅ Complete (tests) | `pending` |
| P2 | Dashboard regeneration (API + test; UI if small) | Planned | — |
| P3 | Strengthen acceptance/scenario tests (persistence/recovery/HITL isolation) as feasible | Planned | — |
| P4 | Conversation history/restore UX audit + fixes (if gaps found) | Planned | — |
| P5 | Final hardening/verification notes | Planned | — |

---

## 3. Phase log

### P1 — Cross-conversation long-term memory retrieval (Scenario 7)
- **Goal:** Prove durable memory stored during conversation A is retrievable in conversation B for same owner/project; owner isolation holds; wire/check usage where relevant.
- **Changes:** Added `progree.md` (plan audit + phase tracking). Added 2 Scenario-7 tests in `backend/tests/test_memory_service.py`: cross-conversation retrieval (same owner/project) and cross-conversation owner isolation. No production code changes needed — `memory.retrieve()` already scopes by owner/project and excludes only `short_term`, so durable memories are cross-conversation by design.
- **Tests:** `pytest tests/test_memory_service.py tests/test_memory_embeddings.py -q` → **22 passed**. Ruff format/check clean on touched files.
- **Result:** ✅ Retrieval mechanics verified. **Follow-up gap (P2+ candidate):** `backend/app/api/endpoints/chat.py` follow-up path appends a canned "stored analysis context" message but does not call `memory.retrieve()` to inject long-term memory into responses; wiring that safely (respecting deterministic/LLM boundaries) is a separate phase.

---

## 5. Approval gate
- **P1 committed and ready for your approval.** After approval, compact context and start P2 (suggested: dashboard regeneration, or wire long-term memory into follow-up responses with tests).

---

## 4. Current baseline
- Branch: `feature/dev` @ `238fcbd` (at P1 start)
- Backend: 433 passed, ruff/migration green
- Frontend: 40 passed, gates green
- PRs: #50/#51 merged, #52 open
