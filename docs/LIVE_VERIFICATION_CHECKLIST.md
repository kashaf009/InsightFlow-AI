# Live Verification Checklist (env-dependent)

This checklist covers `docs/NEW_PLAN.MD` / `PROGRESS.md` items that require a running backend, database, auth/CORS configuration, and (for some cases) a browser session. Automated tests cover many mechanics; use this for end-to-end evidence.

## Prerequisites
- [ ] Backend reachable at `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000/api/v1`).
- [ ] Frontend origin allowed by backend CORS (dev: `localhost`/`127.0.0.1` ports as configured).
- [ ] Supabase JWT/auth configured; authenticated user can open `/api/v1/workspace`.
- [ ] PostgreSQL migrations applied (`0001`–`0005` as applicable); `pgvector` enabled if verifying vector memory paths.
- [ ] Storage (raw/cleaned) configured for uploads; file types: CSV, Excel, JSON/NDJSON/JSONL, PDF, TXT/MD.

## Scenario 1 — File persistence / restore
- [ ] In chat, attach a file + message (e.g., “analyse this”) and Send.
- [ ] Confirm upload appears in messages/panel and task starts/streams (no silent no-op).
- [ ] Refresh the page: conversation, messages, and upload are restored.
- [ ] Open the same conversation from history (desktop sidebar / mobile History drawer): state restored.

## Scenario 2 — Agent recovery
- [ ] Start a long-running analysis; simulate interruption (restart worker/process) after checkpoints exist.
- [ ] Confirm task recovers/resumes without duplicating completed stages (check logs/task state). *Automated resume/lease tests exist; this is live confirmation.*

## Scenario 3 — Real-time updates (SSE)
- [ ] During analysis, observe real thought/task/progress updates (no fake progress).
- [ ] Refresh/reconnect: stream replays persisted events and continues/tails safely.
- [ ] Multi-worker (if deployed): verify SSE/reconnect behavior across workers/processes.

## Scenario 4 — Human-in-the-loop
- [ ] Reach analysis summary with HITL prompt (dashboard/report/both/follow-up).
- [ ] Refresh while waiting: prompt/actions/active task restore.
- [ ] Choose an action; same task resumes and completes/persists outputs.

## Scenario 5 — Dashboard persistence
- [ ] Generate dashboard via HITL; confirm saved in DB and listable under Dashboards.
- [ ] Open/reload dashboard detail; values come from persisted analysis.
- [ ] Use **Regenerate** on dashboard detail; verify owner-scoped regeneration and persisted spec/results behavior.

## Scenario 6 — Report persistence
- [ ] Generate report via HITL; confirm saved, listable, reopenable.
- [ ] Export/download PDF; verify content reflects persisted report JSON/results.
- [ ] Regenerate report where supported; verify persistence.

## Scenario 7 — Long-term memory (cross-conversation)
- [ ] With the same owner/project, create facts in one conversation; ask a follow-up in another.
- [ ] Verify deterministic retrieval wiring surfaces relevant memory (API/state/message/task state as implemented). *Natural LLM use of retrieved memory is limited unless an approved LLM response path is added.*

## Chat UX (recent fixes)
- [ ] New chat feels responsive; selecting conversations shows loading state and never displays the wrong chat under rapid switching.
- [ ] Delete chat: confirmation dialog appears (not browser alert); Cancel/Escape/overlay closes; Delete removes chat, and if active selects next or creates a fresh conversation safely.
- [ ] Mobile: History drawer lists/switches/restores/deletes conversations.

## Security / isolation
- [ ] Unauthenticated requests to protected routes are rejected.
- [ ] Another owner cannot read/delete another owner’s conversations, uploads, tasks, dashboards, or reports (404/non-leaky as applicable).

## Evidence to capture
- Backend/frontend logs (sanitized), request IDs where available.
- Screenshots or short recording for HITL restore, SSE reconnect, delete confirmation, dashboard/report reopen.
- Test/gate summary: backend `pytest` count, frontend `vitest`/`tsc`/`eslint`/`prettier`.
