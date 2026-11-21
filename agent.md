# Agent working protocol

This file is the contract for autonomous work on the InsightFlow AI blog agent.
Read it at the start of every session and follow the loop exactly.

## The loop

1. **Pick one sub-phase feature.**
   Take the smallest shippable slice from `blog_plan.md` (for example, "Phase 2
   §4.1 LLM adapter"). One slice per commit. Never bundle adapters, graph, API,
   and UI work into one commit.
2. **Analyse it completely before writing code.**
   Read the relevant plan section, `blog.md`, the existing modules it touches,
   the settings it depends on, and the tests that already cover the area. List
   the files to add or change, the public contracts, the failure modes, and the
   test cases. If a decision is ambiguous, ask instead of guessing.
3. **Implement only that slice.**
   Match surrounding structure, naming, typing, logging, and error handling.
   Do not touch future-phase files, unrelated refactors, or pre-existing
   working-tree changes.
4. **Test the slice, not the world.**
   Add focused tests with fakes and no live network. Then run:
   - `uv run ruff check app tests` (or `.venv/bin/ruff`)
   - `uv run ruff format --check app tests` (or `.venv/bin/ruff`)
   - the focused pytest files for the slice
   Fix every failure before committing. Run the wider suite only when the slice
   changes shared behaviour.
5. **Update progress.**
   Keep `PROGRESS.md` honest: mark the sub-feature done, record the exact tests
   and result, and note what is still pending in the parent phase.
6. **Commit one feature.**
   Use a conventional commit scoped to the slice, for example
   `feat(blog): add text and image LLM adapters`. Stage only the files for this
   slice. Never stage credentials (`backend/.env`) or unrelated deletions.
7. **Ask for push approval.**
   Stop and ask the user before every push. Do not push on your own. Include the
   commit hash, files changed, and test results in the question.
8. **After approval, push and pick the next slice.**
   Push the branch, then start the loop again with the next sub-feature unless
   the user says otherwise.

## Guardrails

- Work on `feature/blog-agent` unless told otherwise. `main` stays clean.
- Credentials live only in `backend/.env`; never commit, print, or log secrets.
- `docs/DESIGN.md` and `docs/PHASES.md` are pre-existing working-tree deletions.
  Leave them alone unless the user explicitly asks.
- Files for later phases stay untracked until their slice is ready; for example,
  `state.py` stays untracked until the Phase 3 graph slice commits it.
- No live Tavily/Euri/network calls in tests. Use fakes and temporary dirs.
- `pypdf` is a dev-only dependency used to inspect rendered PDFs in tests; the
  renderer itself only depends on `fpdf2` and `Pillow`.
- Prefer bounded retries, safe error messages, and deterministic output.

## Blog track status

| Phase | Scope | State |
| --- | --- | --- |
| B0 | Design docs | Committed `17e37d1` |
| B1 | Dependencies, settings, `.env.example` | Committed `2df4d0d` |
| B2 | Migration, models, repositories, contracts | Committed `834235f` |
| B3 | Phase 2 adapters | Committed: 2.1–2.7 |
| B4 | LangGraph graph | Completed: 3.1–3.8 committed (graph assembly + full fake runs) |
| B5 | Orchestration, API, SSE, PDF endpoints, revisions | Completed: 5.1–5.5 committed |
| B6 | `/blog` workspace UI | Completed: 6.1–6.5 committed (API client + SSE parser; store + state model; route + nav shell; chat-first workspace core; activity/checklist/sources/preview/actions). B6.4 made `/blog` a dedicated article studio with its own shell and removed the B6.3 Blog item from the analysis nav; B6.5 added live activity, section checklist, source cards, sanitized Markdown preview with TOC/images, and copy/PDF/revise/regenerate actions. Blog auth recovery stays non-destructive; the /blog 401 root cause was a swapped `getBlogState(accessToken, projectId, sessionId)` call, now fixed and guarded by branded argument types |
| B7 | Preview, PDF actions, revisions | Completed: B7.1 output polish (dismissible generation warnings, polite copy status, retryable action errors); B7.2 version-history picker over the `supersedes_id` lineage; B7.3 landing-page Blog card linked to `/blog`. Article studio restyled with Tailwind utilities, centered button icons, a dedicated Three.js atmosphere, and lazy GSAP choreography with reduced-motion/WebGL fallbacks. Live `/blog` browser QA still needs a backend run without `--reload` |
| B8 | Hardening and full verification | Completed: session delete cleans up stored images and cached PDFs; startup prunes stale cache files; README/architecture/setup docs cover migration `0007`, the `blog-media` bucket, env vars, and the graph. `make test` green (backend 767, frontend 189), production build green. Live acceptance script still needs a running env |

## Phase 2 slices

| Slice | Module | State |
| --- | --- | --- |
| 2.1 | `app/blog/llm.py` text + image clients | [x] Committed |
| 2.2 | `app/blog/cache.py` | [x] Committed |
| 2.3 | `app/blog/tools/tavily.py` | [x] Committed |
| 2.4 | `app/blog/tools/images.py` | [x] Committed |
| 2.5 | `app/blog/memory.py` | [x] Committed |
| 2.6 | `app/blog/media.py` | [x] Committed |
| 2.7 | `app/blog/pdf.py` + bundled fonts | [x] Committed |

`BlogCache` stores JSON payloads only. Adapters must cache plain dicts and
rebuild their typed records on hits (Tavily now does this).

## Phase 3 slices

| Slice | Module | State |
| --- | --- | --- |
| 3.1 | `state.py` + `nodes/` runtime and trace contract | [x] Committed |
| 3.2 | `nodes/router.py` | [x] Committed |
| 3.3 | `nodes/research.py` research subgraph | [x] Committed |
| 3.4 | `nodes/orchestrator.py`, `dispatch.py`, `workers.py`, `reduce.py` | [x] Committed |
| 3.5 | `nodes/merge.py`, `quality.py`, `seo.py` merge subgraph | [x] Committed |
| 3.6 | `nodes/images.py` decide → prompt → generate → place | [x] Committed |
| 3.7 | `nodes/finalize.py` | [x] Committed |
| 3.8 | `graph.py` assembly, `blog_fixtures.py`, full fake-run tests | [x] Committed |

Nodes never read global settings or clients directly. They receive a
`BlogRuntime` (settings, model, Tavily, image provider, cache, storage, trace)
built once per run, and emit `Thought` records through its thread-safe sink.
