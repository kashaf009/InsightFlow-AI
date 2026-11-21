# Progress — InsightFlow AI (aligned to `docs/new_plan.md`)

> Single progress record for the **AI Agent Platform refactoring: persistence, memory & unified chat** plan (`docs/new_plan.md`).  
> Updated: 2026-11-14 (branch `feature/workspace-polish`).
> Companion details: `new_workflow.md`. Baseline gates: backend **468 passed**, frontend **68 passed**.

## Status key
- `[x]` Completed (implemented and verified by tests/gates or explicit evidence noted)
- `[~]` In progress / partially complete / needs live verification
- `[ ]` Pending

---

## Current focus
- **Active:** Phase 8 (Testing & Optimization) — targeted scenario verification/fixes in small phases.
- **Last completed in this session:** **Dashboard & report optimization — report deliverable shipped** (backend `11b1907`, frontend this session, 2026-11-14). The report module now consumes the same deterministic `AnalyticsSnapshot`/`DashboardPresentation` as the dashboard, so the two can never disagree. Backend adds a v2 `ReportDocument` (cover, executive summary, dataset, KPI performance, analysis sections, insights, risks/opportunities, recommendations, conclusion, appendix, provenance), an in-house vector PDF layout with page numbering and graphics-state isolation, and a styled formula-free Excel workbook; legacy linear PDF/Excel writers remain as fallbacks. The web reader branches on `content.document` and reuses the dashboard KPI/insight/chart components, with PDF **and** Excel download actions; reports saved before the document existed keep the legacy renderer. Backend full suite 468 passed; frontend 68 passed, prettier/tsc/eslint/build green. **Previously:** dashboard deliverable (`4cbd292`, `d09331a`, `4e65d3b`), long-conversation performance pass (bounded thought replay + indexes `0006`), Scenario 5/6 acceptance coverage, instant chat switching cache (`f514810`).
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
| Phase 7 | Dashboards and reports | [x] Completed | Persisted dashboards/reports, list/detail routes, regenerate report, PDF export, `both` action; dashboard values from persisted analysis. **2026-11-13:** dashboard presentation deliverable shipped (deterministic snapshot, KPI deltas, evidence-gated insights, per-chart accents, chart specs, 3D depth, PNG/table alternatives). **2026-11-14:** v2 report document + vector PDF layout + Excel workbook shipped; the web reader renders the document and keeps the legacy renderer for older reports. Legacy fallbacks retained throughout. |
| Phase 8 | Testing and optimization | [~] In progress | **Full backend suite green:** 468 passed (2026-11-14). **Frontend gates green (2026-11-14):** prettier/tsc/eslint clean, vitest 68 passed (14 files), production build green. Scenario/acceptance tests added (1/2/3 replay/4/5/6), orchestrator logging+durations, targeted perf pass (bounded thought replay + indexes `0006`), live verification checklist (`docs/LIVE_VERIFICATION_CHECKLIST.md`). Remaining: live authenticated browser UX (Scenarios 1/3/4/5/regenerate/delete), multi-worker SSE/reconnect, live Postgres+pgvector, deduplicated operational metrics export. |

---

## Blog Generation Agent track (`blog_plan.md`)

Separate `/blog` workspace built on LangGraph + LangChain + FastAPI, with its
own persistence, streaming trace, citations, memory, cache, preview, and PDF.

| Feature | Scope | Status |
|---|---|---|
| B0 | Design docs: architecture source, `blog.md`, `blog_plan.md` | [x] Committed |
| B1 | Phase 0 — dependencies, settings, `.env.example` | [x] Committed |
| B2 | Phase 1 — migration `0007`, models, repositories, contracts | [x] Committed |
| B3 | Phase 2 — LLM, Tavily, image, cache, memory, media, PDF adapters | [x] Completed — adapters 2.1–2.7 committed |
| B4 | Phase 3 — LangGraph graph, workers, merge subgraph, fake tests | [x] Completed — 3.1–3.8 committed (graph assembly + full fake runs) |
| B5 | Phase 4 — orchestration, API, SSE, PDF endpoints, revisions | [x] Completed — 5.1–5.5 committed (errors + orchestration + API + SSE/document/PDF/media + revise/regenerate/rate limits/recovery) |
| B6 | Phase 5 — `/blog` workspace, API client, store, navigation | [~] In progress — 6.1–6.5 committed (API client + SSE parser, store + state model, route + nav shell, chat-first workspace core, activity/preview/actions). `/blog` is now a dedicated article studio with its own shell; the B6.3 Blog nav item was removed from the analysis nav rail. B7 preview polish next |
| B7 | Phase 6 — preview, PDF actions, revisions, states | [ ] Pending |
| B8 | Phase 7 — hardening, docs, full verification | [ ] Pending |

---

## Acceptance criteria (plan §14)

| Scenario | Status | Evidence / gaps |
|---|---|---|
| 1. File persistence | [~] Needs live re-verification | Upload persisted; chat state/restoration; live smoke passed previously. UI chat send/workspace readiness fixed this session — **re-verify upload + “analyse” + Send + refresh in a running env** (backend/CORS/auth). |
| 2. Agent recovery | [x] Completed | Checkpoints, lease/claim, `recover_stale_tasks`, orchestrator tests; live smoke continuity. |
| 3. Real-time updates | [~] Needs live re-verification | Persisted thoughts + SSE replay/tail; frontend streaming; no fake progress. UI send fixed — **re-verify end-to-end streaming**. Cross-worker live verification pending. |
| 4. Human-in-the-loop | [x] Completed | Pending decision persisted/restored; actions resume; smoke passed. |
| 5. Dashboard persistence | [~] Needs live re-verification | Dashboard saved in Postgres; list/detail routes; smoke passed. **Regenerate dashboard** (plan 5.240) complete (API + UI + tests); verify in running env. |
| 6. Report persistence | [x] Completed | Saved, listed, reopened, regenerate; v2 document, vector PDF (page numbers, provenance, `INR` value read-back) and styled Excel workbook ship with legacy fallbacks; web reader renders the document. Smoke passed. |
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
| B0 | Blog agent architecture source + `blog.md` design + `blog_plan.md` phased plan. | docs only | [x] Committed (`17e37d1`) |
| B1 | Phase 0: LangGraph/LangChain/Euri/Tavily/fpdf2/Pillow dependencies, blog settings and resolved properties, documented `.env.example` block. | settings smoke + `uv lock --offline` | [x] Committed |
| B2 | Phase 1: `0007_blog_agent.sql` (`surface`, blog task types, `blog_documents`/`blog_sources`/`blog_images`, `blog-media` bucket, RLS), SQLAlchemy models, owner-scoped repositories, graph/API contracts, readiness check, migration assertions, persistence and schema tests. | `test_blog_persistence.py`, `test_blog_schemas.py`, `test_schema_readiness.py` → 17 passed; chat suite 16 passed; static migration check | [x] Committed |
| B3.1 | Phase 2 §4.1: text (`ChatOpenAI` → Euri) and image (`OpenAI` → Euri) clients, structured-output fallback (`json_schema` → `json_mode` → one repair round-trip), safe `BlogLLMError`, prompt fencing, token/latency metadata; configuration fails closed before transport. | `test_blog_llm.py` → 20 passed; ruff check/format clean | [x] Committed |
| B3.2 | Phase 2 §4.4: canonical JSON SHA-256 keys, atomic JSON files with per-entry size cap and max-entry pruning, TTL-aware in-process LRU, `get_or_set` with per-key single-flight and `force_refresh`, namespaced invalidation/clear, settings-driven default TTL; corrupted, expired, oversized, and unserializable entries are dropped. | `test_blog_cache.py` → 14 passed; `test_blog_llm.py` + cache → 34 passed; ruff check/format clean | [x] Committed |
| B3.3 | Phase 2 §4.2: `TavilySearchClient` with normalized `TavilyResult` records, validation/dedup/clamping, one retry on transient errors, fail-fast safe errors for permanent/configuration failures, bounded `search_many` concurrency, per-query 24 h cache storing JSON-safe dicts and rebuilding results on hits, settings-driven builder. | `test_blog_tavily.py` → 12 passed; LLM + cache + Tavily → 46 passed; ruff check/format clean | [x] Committed |
| B3.4 | Phase 2 §4.3: `ImageProvider` protocol, settings-selected `OpenAICompatibleImageProvider`/`NullImageProvider`, deterministic editorial prompt prefix, b64 and URL responses with one `response_format` fallback, bounded retries limited to transient/5xx failures, Pillow format/dimension/byte validation, safe failure codes without provider detail. | `test_blog_images.py` → 20 passed; LLM + cache + Tavily + images → 66 passed; ruff check/format clean | [x] Committed |
| B3.5 | Phase 2 §4.5: blog-scoped short-term context (summary, recent messages, uploads, blog metadata), surface-isolated long-term retrieval with owner/project scope and access tracking, deduplicated preference/pattern writes over a 7-day window, and `refresh_blog_summary` that preserves non-blog metadata; fixed package-relative imports so the adapter is importable. | `test_blog_memory.py` → 13 passed; blog adapters + memory service/embeddings → 79 passed; ruff check/format clean | [x] Committed |
| B3.6 | Phase 2 §4.6: deterministic private media keys, storage put/read/best-effort delete helpers, logical `blog-media://` URIs, owner/image-scoped HMAC capability tokens with expiry, constant-time verification, and signed media URLs using the public API base with secret fallback. | `test_blog_media.py` → 17 passed; all blog adapters → 96 passed; ruff check/format clean | [x] Committed |
| B3.7 | Phase 2 §4.7: deterministic Markdown-to-PDF renderer on fpdf2 with bundled DejaVu Sans/Bold/Oblique/BoldOblique/Mono fonts, explicit block parser (headings, paragraphs, emphasis, lists, quotes, code, tables, rules, images), cover page, two-pass contents with accurate page numbers, running header/footer, image scaling/captions with page-break avoidance, clickable references, and graceful degradation for missing/invalid images or unbalanced markup. | `test_blog_pdf.py` → 21 passed (3 consecutive runs); full blog suite → 130 passed; ruff check/format clean (179 files) | [x] Committed |
| B4.1 | Phase 3 §5.1: JSON-safe `BlogGraphState` with plain dict/list payloads, additive reducers for worker outputs, worker errors, images, and warnings, plus a per-Send worker `task` channel and repair fields; `BlogRuntime` dependency bundle (settings, model, Tavily, image provider, cache, storage) and thread-safe `TraceSink`/`Thought` contract with a null sink default. Validated reducer accumulation and Send fan-out with LangGraph in tests. | `test_blog_state.py` → 8 passed; blog adapters + state → 136 passed; ruff check/format clean (181 files) | [x] Committed |
| B4.2 | Phase 3 §5.2: `router` node with `research_mode` precedence (`never`/`always` win over the model), automatic direct fallback when Tavily is absent, structured `RouterDecision` classification for `auto`, safe direct fallback when the router model fails, fenced brief/message/summary/preference prompts, warning trace lines, and running/completed metadata (mode, confidence, tokens, recency). | `test_blog_router.py` → 9 passed; blog adapters + state + router → 145 passed; ruff check/format clean (183 files) | [x] Committed |
| B4.3 | Phase 3 §5.2: `research` node with a bounded `QueryPlan` (deterministic fallback queries), parallel cached Tavily search, deterministic dedupe/ranking (tracking-parameter stripping, private-host rejection, relevance/recency/domain/completeness scoring, credibility, stable `s1..sN` ids), cache read/write of the whole `ResearchBundle` with force-refresh support, optional fenced extraction pass for summary/key facts/gaps, invalid-citation filtering, and direct-mode degradation with `research_unavailable` on missing Tavily, empty results, or total search failure. | `test_blog_research.py` → 15 passed; blog adapters + state + router + research → 160 passed; ruff check/format clean (185 files) | [x] Committed |
| B4.4 | Phase 3 §5.2: `orchestrator` planner with plan validation, target-word rebalancing/image-policy resolution, and deterministic fallback outline; `dispatch` `Send` fan-out of pre-built `SectionTask`s; `write_section` workers with fenced prompts, bounded semaphore, citation and word-count validation, one retry then placeholder `SectionDraft`/warning; `reduce` with deterministic plan-order merge, missing/duplicate section detection, and `MergedDraft` assembly. | `test_blog_map_reduce.py` → 11 passed; focused ruff check/format clean; combined blog suite (`test_blog_state/router/research/map_reduce/schemas/persistence/llm/cache/tavily/images/memory/media/pdf.py`) → 173 passed | [x] Committed |
| B4.5 | Phase 3 §5.2: merge subgraph nodes — `merge` (LLM-assisted transitions/heading normalization/duplicate removal with deterministic join fallback), `quality` (deterministic section/citation/URL/word-count/claim checks, structured review, bounded repair routing, warning-on-exhaustion), and `seo` (slug/meta/keywords/headings/outbound links with strict source validation and plan-level fallback). | `test_blog_merge_quality_seo.py` → 11 passed; focused ruff check/format clean; combined blog suite (`test_blog_state/router/research/map_reduce/merge_quality_seo/schemas/persistence/llm/cache/tavily/images/memory/media/pdf.py`) → 184 passed | [x] Committed |
| B4.6 | Phase 3 §5.2: image pipeline — `image_decider` (LLM `ImagePlan` constrained by policy, hard cap, one inline per section, textual-section exclusion, deterministic fallback), `image_prompts` (structured refinement with safety negative-prompt injection and fallback), `image_generate` (bounded-concurrency provider calls, private `blog-media` storage with UUID ids, warning-on-failure for provider/storage errors), and `image_place` (idempotent `blog-media://ID` Markdown blocks at heading anchors, cover fallback note). | `test_blog_images_nodes.py` → 14 passed; combined blog suite (incl. new file) → 198 passed; full `ruff check app tests` + `ruff format --check app tests` clean (196 files) | [x] Committed |
| B4.7 | Phase 3 §5.2: `finalize` — single-writer TOC (unique anchors, inserted before first H2) and References (only when sources exist), derived `FinalBlog` (word count, reading time, ready images, SEO/warnings), owner-scoped persistence of document/sources/images/cover via `BlogRuntime.session`, short-term summary + blog preference memory refresh, `done` trace event, and `finalize_not_persisted` degradation without hiding the article. | `test_blog_finalize.py` → 12 passed; combined blog suite (incl. new file) → 210 passed; full `ruff check app tests` + `ruff format --check app tests` clean (198 files) | [x] Committed |
| B4.8 | Phase 3 §5.1/§5.4: `graph.py` compiles the full 15-node LangGraph — conditional router (research/direct), `Send` fan-out, bounded quality-repair loop using `Overwrite` to replace stale drafts so `reduce` sees regenerated sections; `blog_fixtures.py` fakes plus full fake-run acceptance tests for direct/research routes, 3-source persistence, deterministic ordering, worker retry/placeholder, single repair cycle, image-failure degradation, Tavily cache hits, one document with sources + cover, and a thought from every node. | `test_blog_graph.py` → 9 passed; combined blog suite → 219 passed (210 baseline + 9); full backend `pytest -q` → 717 passed; full `ruff check app tests` + `ruff format --check app tests` clean (201 files) | [x] Committed |
| B5.1 | Phase 4 §6.2: blog API error classes (`BlogDisabled`, `BlogNotFound`, `BlogDocumentNotReady`, `BlogResearch`, `BlogImage`, `BlogPDF`, `BlogMediaLinkInvalid`) mapped onto the shared `AppError` envelope. | `test_blog_errors.py` → 8 passed (stable codes/status + standard JSON envelope); ruff clean | [x] Committed (`654f8f8`) |
| B5.2 | Phase 4 §6.1: `blog/orchestration.py` — lease claim/release, real-adapter runtime wiring, `stream_mode="updates"` node progress (router 5 → workers 30–65 → finalize 100), per-node `AgentTask` checkpoints + task SSE snapshots, persisted `blog.*` thoughts, `client_request_id` dedupe helper, stable-code failure envelopes with safe details, and stale-task recovery. | `test_blog_orchestration.py` → 11 passed (incl. real graph driven end-to-end with fake adapters); combined blog suite → 238 passed (219 + 8 + 11); focused ruff clean | [x] Committed (`9c9a0cd`) |
| B5.3 | Phase 4 §6.2: `api/endpoints/blog.py` part 1 — `blog_enabled` guard, migration check, `surface="blog"` session create/list/delete, brief-validated message send (`blog_generate` task + generating document + memory context + `client_request_id` dedupe), and reload state (messages, active task, 200-thought replay, document summaries, `is_generating`); router registered in `main.py`. | `test_blog_api.py` → 8 passed; combined blog suite → 246 passed; chat API 13/14 passed (1 pre-existing 300s SSE idle test deselected); focused ruff clean | [x] Committed (`565be4f`) |
| B5.4 | Phase 4 §6.2: `api/endpoints/blog.py` part 2 — SSE replay/tail/keep-alive (latest-task snapshot so a finished run emits `done`; no `human_input`), full document response (plan/research/SEO/quality/sources/images), preview with content-derived `ETag` header + signed image URLs, on-demand PDF with private-cache persistence and `Content-Disposition`, and HMAC capability-based media delivery. | `test_blog_api.py` → 19 passed (11 new: SSE replay/scoping, document payload/not-ready/ownership, ETag change after regeneration, PDF `%PDF-` headers + cache reuse + render failure, media valid/expired/foreign/unknown/missing token); combined blog suite → 257 passed; blog+chat focused → 51 passed, 1 slow chat test deselected; `ruff check app tests` + format clean | [x] Committed (`657d786`) |
| B5.5 | Phase 4 §6.2: `api/endpoints/blog.py` part 3 — `/revise` + `/regenerate` create superseding document versions (`blog_revise`/`blog_generate` tasks) carrying prior markdown/conversation context into task state and optional brief overrides; SlowAPI `blog_rate_limit`/`blog_pdf_rate_limit` on send/PDF/revise/regenerate mapped onto the standard envelope; `recover_stale_blog_tasks` wired into lifespan. | `test_blog_revision.py` → 9 passed (revision + brief merge, force-refresh flag, blank instruction, ownership/readiness, rate-limit envelopes, lifespan recovery); combined blog suite → 266 passed; blog+chat focused → 60 passed, 1 slow chat test deselected; `ruff check app tests` + format clean (207 files) | [x] Committed (`b4f03fe`) |
| B6.1 | Phase 5 §7.1: `lib/api/blog.ts` — typed wrappers for all 12 blog endpoints (sessions, messages, state, document, preview, revise, regenerate) using `apiRequest` + encoded ids; blob-based PDF download; exported pure SSE frame parser; `streamBlogEvents` with `ReadableStream` reader, stop-on-`done`/`error`, backoff reconnect on transport drop, and an aborting cleanup function. | `blog.test.ts` → 13 passed (endpoint paths/bodies/headers, standard error envelope, PDF blob URL create+revoke, parser keep-alive/malformed/multi-line frames, terminal classification, stream stop/reconnect/abort/connection-error); full frontend suite → 86 passed; `tsc --noEmit`, `eslint . --max-warnings=0`, prettier clean | [x] Committed (`89f4953`) |
| B6.2 | Phase 5 §7.2: `store/slices/blogSlice.ts` — all 12 reducers (sessions/messages/thoughts/task/documents/preview/streaming/error) with id-deduped thoughts/messages and snapshot merge guarded against mixing runs; registered `blog` in `store/index.ts`; pure `features/blog/blog-model.ts` for node labels, thought grouping + durations, section-checklist derivation from worker metadata, task status mapping, state→store normalization, stream-event conversion, and active-document selection. | `blogSlice.test.ts` + `blog-model.test.ts` → 16 passed; full frontend suite → 102 passed (17 files); `tsc --noEmit`, `eslint . --max-warnings=0`, `prettier --check .` clean | [x] Committed (`c3c2154`) |
| B6.3 | Phase 5 §7.3: `app/blog/page.tsx` — `/blog` auth guard mirroring `/chat` (signed-out/session-expired/sign-out redirects, status views) rendering the shell with a temporary article-studio placeholder; `features/workspace/workspace-nav.ts` — pure nav data + active-class helpers with a `Blog` item (`article`, `/blog`), consumed by `WorkspaceShell`; `WorkspaceEmblem3D` gains a bounded `blog` variant (article page, text lines, orbiting idea spark). The shared-nav Blog item was superseded and removed in B6.4. Landing card untouched (B7 owns the link change). | `workspace-nav.test.ts` + `WorkspaceEmblem3D.test.ts` → 7 passed; full frontend suite → 109 passed (19 files); `tsc --noEmit`, `eslint . --max-warnings=0`, `prettier --check .` clean; `npm run build` succeeds with `/blog` registered as a static route | [x] Committed |
| B6.4 | Phase 5 §7.4: chat-first blog workspace core as a **separate workspace**. `features/blog/blog-workspace-model.ts` — pure helpers for session restore, brief validation, command/control shortcuts, word-count and keyword controls, brief input assembly, 401 detection, view-state derivation, and TTL localStorage session/state cache. `BlogWorkspace.tsx` — bootstrap sessions, restore last session, load state with cache, new/delete draft, send brief + SSE stream lifecycle (reconnect, terminal task handling, thoughts/task/document updates) with local error state. Presentational `BlogHeader`, `BlogSidebar`, `BlogThread`, `BlogComposer`, `BlogEmptyState`. `BlogShell.tsx` — dedicated article-studio header/shell with **no Chat/Dashboards/Reports nav**; the B6.3 Blog nav item was removed from `workspace-nav.ts` and its tests guard the separation. `/blog` page mounts the workspace; `blog-*`/`blog-shell-*` styles added. | `BlogShell.test.ts` + `blog-components.test.ts` + `blog-workspace-model.test.ts` + `workspace-nav.test.ts` + `WorkspaceEmblem3D.test.ts` → 39 focused passed; full frontend suite → 132 passed (22 files); `tsc --noEmit`, `eslint . --max-warnings=0`, `prettier --check .` clean; `npm run build` succeeds with `/blog` registered as a static route | [x] Committed |
| B6.5 | Phase 5 §7.3/§7.5: activity, preview, and actions. `BlogActivity` groups thoughts by node with status icons, a live spinner, durations, expandable details, and `aria-live`; `BlogSectionChecklist` shows queued/writing/done/failed with word counts (plan from `getBlogDocument`, falling back to live `write_section` thoughts whose headings are recovered from worker messages); `SourceStrip` renders safe outbound source cards; `BlogPreview` adds Preview/Sources tabs, a TOC, sanitized `react-markdown` + `remark-gfm` + `rehype-sanitize` with deterministic heading ids, and signed `blog-media://` image resolution; `BlogActions` adds Copy Markdown, Download PDF, Revise, and Regenerate with busy/error states. `BlogWorkspace` loads preview + plan per active document, caches a sanitized copy, and wires the action handlers; `downloadBlogPdf` now throws `ApiError` so 401 recovery also covers PDFs. | `blog-cache.test.ts` → 7, `blog-preview-model.test.ts` → 10, `blog-preview-components.test.ts` → 14, `blog-model.test.ts` → 10 (section-heading recovery); full frontend suite → 170 passed (26 files); `tsc --noEmit`, `eslint . --max-warnings=0`, `prettier --check .` clean; `npm run build` succeeds with `/blog` static | [x] Committed |
| Blog auth fix | `/blog` no longer force-signs-out on a blog API 401. Recovery now relies on `supabase.auth.getSession()` (Supabase's own single-flight refresh) instead of forcing a second `refreshSession()` that could race the auto-refresh and invalidate the rotating refresh token. It classifies each 401 as **recovered** (adopt the fresh token and retry), **rejected** (the server refused a live session — show a retryable error, never sign out), or **failed** (Supabase holds no session — only then return to login). The page keeps the freshest token in local state and passes it directly to the workspace (no stale remount), refreshes proactively on tab focus/visibility, and the Supabase client is pinned to `globalThis` so Fast Refresh cannot spawn a second auto-refresh timer. | `blog-auth-recovery.test.ts` → 6 passed (serialized checks, recovered/rejected/failed, no destructive sign-out, storage-error safety); full frontend suite → 139 passed (23 files); tsc/eslint/prettier clean; build green with `/blog` static | [x] Committed |
| P1 (Scenario 7) | Cross-conversation long-term memory retrieval verified; added tests. | `test_memory_service.py` + `test_memory_embeddings.py` → 22 passed | [x] Committed (`30637b2`) |
| P2 (follow-up memory) | Follow-up path retrieves relevant long-term memory into task state/message (deterministic). | `test_chat_api.py`/memory suites green (per session) | [x] Committed (`cfc1a77`) |
| P3 (chat UX/state) | Uploads shown in chat; refresh restore via localStorage + server state. | Frontend gates green (40 passed at time) | [x] Committed (`dd05bb5`) |
| P4 (dashboard regenerate) | Dashboard regenerate API + tests + frontend client (UI pending). | `test_dashboards_api.py` → 10 passed | [x] Committed (`a446d3c`) |
| P5 (chat fix, this session) | Fixed “workspace could not be opened” / silent send no-op: network `ApiError` wrapping, actionable errors + Retry, composer disabled until ready, hardened `handleSend`. **Re-verify in running env** (backend/CORS/auth). | Frontend: vitest 42 passed (11 files), tsc/eslint/prettier clean | [x] Committed/pushed (`121ef13`, `d1449be`) |
| P6 (dashboard regenerate UI) | Plan 5.240 complete at UI level: `Regenerate` on dashboard detail, loading/error/detail refresh. | Frontend: vitest 44 passed (11 files), tsc/eslint/prettier clean | [x] Committed/pushed (`1ab8bef`) |
| P7 (conversation history UX) | Plan §572–573 audit/polish: mobile History drawer + session switching/restore UX; history/restore requirements satisfied. | Frontend: vitest 44 passed (11 files), tsc/eslint/prettier clean | [x] Committed/pushed (`ae725c3`) |
| P8 (chat race/latency fix) | Fixed wrong chat on rapid switch (stale state/SSE overwrite) and new-chat/switch perceived latency via active-conversation guards + instant UI states. | Frontend: vitest 44 passed (11 files), tsc/eslint/prettier clean | [x] Committed/pushed (`c086a1c`) |
| P9 (delete chat) | Owner-scoped delete conversation endpoint + frontend delete UI (sidebar + mobile History) with confirmation; safe active-chat handoff. | Backend: pytest chat_api 13 passed; Frontend: vitest 44 passed, tsc/eslint/prettier clean | [x] Committed/pushed (`2f8671d`) |
| P2.1 (Scenario 7 wiring) | Chat follow-up retrieves `memory.retrieve()` results, stores `relevant_memories` in task state, and includes deterministic note in assistant message. Fixed helper to accept dict memory snippets. | `test_chat_api.py` + memory suites → 34 passed | [~] Implemented/tested in working tree; needs commit with PR #79OGRESS.md cleanup |
| P10 (dashboard deliverable) | Deterministic `AnalyticsSnapshot` → presentation: KPI cards with persisted deltas/explanations, up to 8 evidence-gated insights, intelligent chart specs with per-chart spectrum accents, provenance, CSS-3D depth, one bounded WebGL field, PNG/table alternatives; legacy fallback retained. | Backend 454 passed; frontend 59 passed; prettier/tsc/eslint/build green | [x] Committed/pushed (`4cbd292`, `d09331a`, `4e65d3b`) |
| P11 (report deliverable) | Same snapshot now feeds a v2 `ReportDocument` (cover → appendix → provenance), in-house vector PDF layout with page numbering and isolated graphics state, styled formula-free Excel workbook, report-content v2 KPI enrichment, owner-scoped PDF/XLSX endpoints; web reader branches on `content.document`, reuses dashboard KPI/insight/chart components, adds Excel download, and keeps legacy fallbacks. | Backend full suite 468 passed (report-focused 44); frontend 68 passed; prettier/tsc/eslint/build green | [x] Backend committed/pushed (`11b1907`); frontend reader committed/pushed (`eff289d`) |
| P12 (dashboard reliability + insight coverage) | Ten-group dashboards no longer fail the axis gate; presentation QA failures return a typed error with CORS headers; dev CORS accepts loopback/LAN origins; browser reads retry transient failures and follow the page host. Insights now cover an even group spread, a folded product long tail, zero-baseline/single-bucket coverage gaps and profile anomalies; the data-quality rule fires only for missing or duplicate values, and group shares divide by the full total including `__other__`. | Backend 486 passed; frontend 73 passed; ruff/eslint/tsc/prettier clean | [x] Committed/pushed (`1db1e88`, `6b8d397`, `8ea4afa`) |
| P13 (report layout QA) | Measured Helvetica width tables now drive wrapping, table/KPI truncation and chart labels; unbreakable tokens hard-break; every string is clamped at draw time. Fixed mixed-sign bar scaling, donut/legend overlap, footer/header alignment, chart bottom reserve, and horizontal charts up to 12 categories. PDF fonts declare `/WinAnsiEncoding` with a cp1252 stream so bullets, ellipses, `×` and `÷` extract correctly; `−` and curly quotes map to ASCII. Added a hostile-text page-bounds suite and a pdf-layout regression file. | Backend 494 passed (8 new); frontend 73 passed; 13-page live PDF bbox audit clean (0 margin/overlap findings) | [x] Committed/pushed (PR #79) |

---

## Next pending actions (priority order)
1. **Phase 5 (B6)**: continue the `/blog` workspace UI — B6.5 activity/preview/actions (the B6.4 chat-first core is complete).
2. **Live verification**: authenticated browser pass for dashboard/report generation, PDF/Excel download, regenerate, and Scenario 1/3/4/5 flows in a running backend/CORS/auth environment.
3. **Acceptance automation**: add focused API tests for file persistence restore, HITL restore, dashboard/report persistence/reopen where not already explicit.
4. **Env-dependent verification**: live Postgres+pgvector; multi-worker SSE; authenticated browser checks.

## Risks / notes
- Deterministic pipeline is intentional; LLM narration/planning boundaries must be preserved when wiring memory into responses.
- SQLite timestamp precision can affect ordering tests; production uses Postgres.
- Do not mark live-provider/live-deployment checks complete without real evidence.
