# InsightFlow AI — Blog Generation Agent

## Implementation Plan

Companion to `docs/blog.md`. This file is the build order, file map, contracts, and
acceptance criteria. It assumes Plan mode is over and an implementation agent
is working in the main repository.

Status legend: `[ ]` not started · `[~]` in progress · `[x]` done

---

## 0. Guardrails

Before writing code:

- Read `docs/AGENT.md` and `docs/PROGRESS.md`.
- Follow the existing loop: **plan → code → test → commit → ask before push →
  update docs/PROGRESS.md**.
- Do not break the analysis agent. The blog is additive; shared code changes
  must keep all existing tests green.
- Keep secrets server-side. Never commit `.env`.
- Use the existing error envelope, owner scoping, rate limiting, and SSE
  patterns.
- Use `uv` for backend dependencies and commit `backend/uv.lock`.
- Use the existing navy/cyan workspace design language.

Environment the user has supplied (in `backend/.env`):

```env
EURI_API_KEY=…
EURI_BASE_URL=https://api.euron.one/api/v1/euri
TAVILY_API_KEY=…
TEXT_MODEL=euri-auto        # add to .env if missing
IMAGE_MODEL=euri-image-fast # add to .env if missing
```

The agent uses the **OpenAI Python SDK** (text and images) against Euri, and
**LangChain `ChatOpenAI`** (also OpenAI SDK based) for structured graph nodes.

---

## 1. Phase overview

| Phase | Outcome | Primary files |
| --- | --- | --- |
| 0 | Dependencies, settings, env example, migration skeleton | `pyproject.toml`, `config/settings.py`, `.env.example` |
| 1 | DB tables/models/repositories + Pydantic contracts | `db/models.py`, `db/repositories/blog.py`, `blog/schemas.py` |
| 2 | LLM, Tavily, image, cache, memory, media, PDF adapters | `blog/llm.py`, `blog/tools/*`, `blog/cache.py`, `blog/memory.py`, `blog/media.py`, `blog/pdf.py` |
| 3 | LangGraph graph, subgraphs, workers, map-reduce | `blog/graph.py`, `blog/state.py`, `blog/nodes/*` |
| 4 | Orchestration + FastAPI endpoints + SSE | `blog/orchestration.py`, `api/endpoints/blog.py`, `schemas/blog.py` |
| 5 | `/blog` workspace, API client, store, nav | `frontend/src/features/blog/*`, `lib/api/blog.ts`, `store/slices/blogSlice.ts` |
| 6 | Preview, PDF UX, empty/loading/error polish | `BlogPreview.tsx`, `BlogActions.tsx`, `globals.css` |
| 7 | Tests, docs, migration check, rollout | `backend/tests/*`, `frontend/src/**/*.test.*`, `docs/PROGRESS.md` |

Ship in this order. Phases 0–4 can be verified with backend tests before the UI
exists. Phase 5 can use fake state until Phase 4 is live.

---

## 2. Phase 0 — Preflight and configuration

Goal: the backend can import settings and dependencies without breaking the
existing app.

### Tasks

- [ ] Add backend dependencies with `uv add`:
  - `langgraph`
  - `langchain`
  - `langchain-core`
  - `langchain-openai`
  - `openai`
  - `tavily-python`
  - `fpdf2`
  - `pillow`
- [ ] Commit `backend/uv.lock`.
- [ ] Add settings to `backend/app/config/settings.py`:

```python
# Blog generation
blog_enabled: bool = True
text_model: str = "euri-auto"
image_model: str = "euri-image-fast"
tavily_api_key: str | None = None
tavily_search_depth: str = "advanced"
tavily_max_results: int = Field(default=8, ge=1, le=20)
tavily_max_queries: int = Field(default=5, ge=1, le=10)
tavily_timeout_seconds: int = Field(default=30, ge=5, le=120)

blog_max_workers: int = Field(default=4, ge=1, le=8)
blog_max_sections: int = Field(default=12, ge=3, le=20)
blog_default_word_count: int = Field(default=1200, ge=300, le=5000)
blog_max_word_count: int = Field(default=5000, ge=500, le=10000)
blog_max_repair_cycles: int = Field(default=1, ge=0, le=2)
blog_llm_timeout_seconds: int = Field(default=90, ge=10, le=300)
blog_task_timeout_seconds: int = Field(default=600, ge=60, le=1800)
blog_max_retries: int = Field(default=2, ge=0, le=3)
blog_temperature: float = Field(default=0.4, ge=0.0, le=1.0)

blog_image_max_per_blog: int = Field(default=3, ge=0, le=6)
blog_image_timeout_seconds: int = Field(default=120, ge=10, le=300)
blog_image_concurrency: int = Field(default=2, ge=1, le=4)

blog_max_sources: int = Field(default=8, ge=1, le=15)
blog_cache_dir: str = ".data/cache/blog"
blog_cache_ttl_hours: int = Field(default=168, ge=1, le=720)
blog_media_bucket: str = "blog-media"
blog_media_signing_secret: str | None = None

blog_rate_limit: str = "10/hour"
blog_pdf_rate_limit: str = "60/hour"
```

- [ ] Add properties/helpers:
  - `blog_image_base_url` (defaults to `euri_base_url`)
  - `blog_image_api_key` (defaults to `euri_api_key`)
  - `blog_media_secret` (defaults to `export_signing_secret`)
  - `blog_configured` (key + model presence)
- [ ] Update `backend/.env.example` with the full blog block from `docs/blog.md` §6.
- [ ] Add `TEXT_MODEL`, `IMAGE_MODEL` to local `.env` (not committed).
- [ ] Confirm the existing test suite runs:

```bash
cd backend && uv run --locked --offline pytest
```

### Done when

- `python -c "from app.config.settings import get_settings; print(get_settings().text_model)"`
  works with and without `.env`.
- Existing backend tests pass.
- No secrets in `git diff`.

### Risks

- `uv add` may resolve LangGraph/LangChain versions that require a newer
  `pydantic` or `sqlalchemy`. Resolve now, not during graph work.
- Euri may not support every structured-output mode; the adapter must degrade,
  not crash (Phase 2).

---

## 3. Phase 1 — Persistence and schemas

Goal: durable blog state, owner-scoped repositories, and every node boundary
typed with Pydantic.

### 3.1 Migration `supabase/migrations/0007_blog_agent.sql`

- [ ] Add `conversations.surface` with default `'chat'` and a check
  (`chat`, `blog`); index `(surface, updated_at desc)`.
- [ ] Extend `agent_tasks.task_type` check with `blog_generate` and
  `blog_revise`.
- [ ] Create `blog_documents` (columns in `docs/blog.md` §4.11) with:
  - FKs to projects/conversations/tasks with `on delete cascade` or
    `set null` as specified;
  - unique `(conversation_id, version)`;
  - slug uniqueness per project for ready documents;
  - indexes for owner/project/conversation.
- [ ] Create `blog_sources` with unique `(blog_id, source_key)`.
- [ ] Create `blog_images` with indexes on `blog_id`, `owner_id`.
- [ ] Enable RLS on all three tables (deny-by-default, matching existing
  migrations).
- [ ] Add the `blog-media` private bucket in the existing bucket insert pattern.
- [ ] Add `blog_documents.pdf_version` and `pdf_storage_path`.
- [ ] Update `scripts/check_migration.py`:
  - include `0007`;
  - assert tables, RLS, bucket, `surface`, task-type values;
  - assert the cascade relationships.
- [ ] Update `backend/app/db/models.py` with `BlogDocument`, `BlogSource`,
  `BlogImage`, and `Conversation.surface`.
- [ ] Update `backend/tests/test_schema_readiness.py` for the new tables and
  columns.

### 3.2 Repositories

New `backend/app/db/repositories/blog.py`:

```python
class BlogDocumentRepository:
    create(...)
    get_for_owner(session, blog_id, owner_id)
    get_latest_for_conversation(session, conversation_id, owner_id)
    list_for_conversation(session, conversation_id, owner_id)
    update_content(...)
    update_status(...)
    update_pdf(...)
    delete_for_conversation(...)


class BlogSourceRepository:
    replace_for_blog(...)
    list_for_blog(...)


class BlogImageRepository:
    create(...)
    list_for_blog(...)
    get_for_owner(...)
    mark_failed(...)
```

Rules:

- Every read is owner-scoped.
- Content updates bump `updated_at` and invalidate `pdf_version`.
- Deleting a conversation cascades to documents, sources, and images.

Update `ConversationRepository`:

- `create(..., surface="chat")`;
- `list_for_owner(..., surface="chat")`;
- `get_for_owner(..., surface=None)` so blog routes can assert the surface.

Existing callers keep the `"chat"` default, so the analysis workspace is
unchanged.

### 3.3 Pydantic schemas

`backend/app/blog/schemas.py` — graph contracts:

- `BlogBrief`
- `RouterDecision`
- `QueryPlan`
- `KeyFact`
- `SourceRecord`
- `ResearchBundle`
- `SectionPlan`
- `BlogPlan`
- `SectionTask`
- `CitationUse`
- `SectionDraft`
- `MergedDraft`
- `QualityIssue`
- `QualityReport`
- `SeoMetadata`
- `ImageSpec`
- `ImagePlan`
- `GeneratedImage`
- `TocEntry`
- `FinalBlog`
- `FinalizeResult`

`backend/app/schemas/blog.py` — API contracts:

- `BlogSessionCreate`
- `BlogSessionResponse`
- `BlogMessageCreate` (message + optional `BlogBrief` + `client_request_id`)
- `BlogMessageResponse`
- `BlogThoughtResponse`
- `BlogTaskResponse`
- `BlogDocumentSummary`
- `BlogDocumentResponse`
- `BlogStateResponse`
- `BlogPreviewResponse`
- `BlogReviseRequest`
- `BlogRegenerateRequest`

Validation rules:

- `message` 1–8,000 chars.
- `target_word_count` clamped to settings.
- `research_mode` / `image_mode` enums.
- `keywords` max 12, each max 60 chars.
- `language` 2–10 chars.
- URLs validated as `http`/`https`.
- Slugs normalized to `[a-z0-9-]`, max 80 chars.

### Done when

- Migration static check passes.
- Models import and `Base.metadata.create_all` works on SQLite.
- Schema unit tests cover invalid and boundary values.
- Existing chat/workspace tests still pass (surface default).

### Risks

- SQLite tests do not enforce PostgreSQL check constraints. Keep validation in
  Pydantic and repository code, not only in SQL.
- The `surface` filter must be applied everywhere conversations are listed, or
  blog drafts appear in the chat sidebar.

---

## 4. Phase 2 — Service adapters

Goal: every external capability is isolated, mockable, and testable without
network access.

### 4.1 LLM adapter — `backend/app/blog/llm.py`

- [ ] `build_chat_model(settings) -> ChatOpenAI`
  - model `settings.text_model`
  - api key `settings.euri_api_key`
  - base URL `settings.euri_base_url`
  - temperature, timeout, max retries from settings.
- [ ] `invoke_structured(model, schema, system, user)`:
  1. `model.with_structured_output(schema, method="json_schema")`
  2. fallback `method="json_mode"` with an explicit JSON-only instruction
  3. `schema.model_validate` and one repair round-trip on validation error
  4. raise `BlogLLMError` with a safe message after retries.
- [ ] `invoke_text(model, system, user)` for prose merge/SEO calls.
- [ ] `build_image_client(settings) -> openai.OpenAI` pointing at Euri.
- [ ] Prompt fencing helper: delimit user content with explicit markers and
  instruct the model to treat it as data.
- [ ] Token/latency metadata returned to the caller for thought rows.

Tests:

- fake chat model returning valid/invalid JSON;
- structured fallback path;
- repair round-trip;
- missing key raises a configuration error, not a transport error.

### 4.2 Tavily — `backend/app/blog/tools/tavily.py`

- [ ] `TavilySearchClient` wrapper with sync `search(query)`.
- [ ] Normalize to `TavilyResult` (`title`, `url`, `content`, `score`,
  `published_date`).
- [ ] Timeout + one retry on transient failures.
- [ ] `available` property based on `settings.tavily_api_key`.
- [ ] `search_many(queries)` with bounded concurrency and per-query cache.
- [ ] Never fetch arbitrary URLs outside Tavily.

Tests:

- normalized results;
- duplicate URL handling;
- timeout/retry path with a fake HTTP client;
- missing key returns `available=False` instead of raising.

### 4.3 Image provider — `backend/app/blog/tools/images.py`

- [ ] `ImageProvider` protocol.
- [ ] `OpenAICompatibleImageProvider`:
  - `client.images.generate(model=image_model, prompt=..., size=..., n=1,
    response_format="b64_json")`;
  - fallback without `response_format` and download the URL;
  - Pillow validation (format, dimensions, max bytes);
  - one retry on transient errors.
- [ ] `NullImageProvider` when `blog_image_max_per_blog == 0` or the model is
  unset.
- [ ] Provider selection from settings; clear logs with no secrets.
- [ ] Deterministic prompt prefix (editorial illustration, no real people/logos)
  shared by the decider and provider.

Tests:

- b64 response;
- URL response;
- provider error → `GeneratedImage(status="failed")`;
- oversized/invalid bytes rejected.

### 4.4 Cache — `backend/app/blog/cache.py`

- [ ] Canonical JSON key function.
- [ ] File-backed cache with atomic write, TTL, and a size cap.
- [ ] In-process LRU for hot entries.
- [ ] `get_or_set(kind, key_payload, producer)` helper.
- [ ] Namespaced invalidation by conversation/blog.
- [ ] `force_refresh` bypass.

Tests:

- key stability across dict ordering;
- TTL expiry;
- corrupted cache file is ignored;
- concurrent writes do not produce partial JSON.

### 4.5 Memory adapter — `backend/app/blog/memory.py`

- [ ] `blog_short_term(session, conversation)` → summary + recent messages +
  last blog metadata.
- [ ] `blog_long_term(session, owner, project, query)` → memories filtered by
  `metadata_json["surface"] == "blog"`.
- [ ] `remember_blog_preference(...)`, `remember_blog_pattern(...)`.
- [ ] `refresh_blog_summary(...)` updates `conversation.metadata_json["blog"]`.
- [ ] Deduplicate before writing (same normalized content within 7 days is not
  stored twice).

Tests:

- surface isolation from analysis memories;
- dedupe;
- retrieval ordering;
- summary refresh does not overwrite non-blog metadata.

### 4.6 Media and signed URLs — `backend/app/blog/media.py`

- [ ] Save image bytes to `blog-media` via the storage adapter.
- [ ] HMAC token creation/validation:
  `"{owner_id}.{exp}.{signature}"`.
- [ ] `signed_media_url(image_id, owner_id)` uses
  `public_api_base_url` when set.
- [ ] Resolve `blog-media://IMAGE_ID` to bytes for the PDF renderer.
- [ ] Delete media when a conversation is deleted (best effort).

Tests:

- valid token;
- expired token;
- token for another owner fails;
- missing object returns a safe 404.

### 4.7 PDF renderer — `backend/app/blog/pdf.py`

- [ ] Bundle `DejaVuSans.ttf` and `DejaVuSans-Bold.ttf` under
  `backend/app/assets/fonts/`.
- [ ] Markdown parser for headings, paragraphs, bold/italic, lists, quotes,
  code fences, pipe tables, links, and images.
- [ ] Cover page, TOC, running header/footer, page numbers.
- [ ] Image scaling, captions, page-break avoidance.
- [ ] References section with clickable URLs.
- [ ] Deterministic output.
- [ ] `build_blog_pdf(document, sources, images, image_bytes_resolver)`.

Tests:

- `%PDF-` header and non-trivial size;
- title on page 1;
- each section heading present;
- image embedded (page object count increases);
- Unicode text (em dash, curly quotes, non-Latin sample);
- missing image is skipped with a warning.

### Done when

- All adapters have unit tests with no live network.
- A fake end-to-end run can produce Markdown and PDF bytes.
- `ruff check` and `ruff format --check` pass.

---

## 5. Phase 3 — LangGraph graph

Goal: the full architecture from `docs/blog_agent_architucture.md` executes with
validated state, real-time progress, and graceful degradation.

### 5.1 State and graph

- [ ] `blog/state.py` with `BlogGraphState` and reducers (`operator.add`).
- [ ] `blog/graph.py`:

```python
builder = StateGraph(BlogGraphState)

builder.add_node("router", router_node)
builder.add_node("research", research_subgraph)
builder.add_node("orchestrator", orchestrator_node)
builder.add_node("dispatch", dispatch_node)
builder.add_node("write_section", write_section_node)
builder.add_node("reduce", reduce_node)
builder.add_node("merge", merge_subgraph)
builder.add_node("image_decider", image_decider_node)
builder.add_node("image_prompts", image_prompt_node)
builder.add_node("image_generate", image_generate_node)
builder.add_node("image_place", image_place_node)
builder.add_node("finalize", finalize_node)

builder.add_edge(START, "router")
builder.add_conditional_edges("router", route_after_router, {
    "research": "research",
    "direct": "orchestrator",
})
builder.add_edge("research", "orchestrator")
builder.add_edge("orchestrator", "dispatch")
builder.add_conditional_edges("dispatch", dispatch_sections, ["write_section"])
builder.add_edge("write_section", "reduce")
builder.add_edge("reduce", "merge")
builder.add_edge("merge", "image_decider")
builder.add_edge("image_decider", "image_prompts")
builder.add_edge("image_prompts", "image_generate")
builder.add_edge("image_generate", "image_place")
builder.add_edge("image_place", "finalize")
builder.add_edge("finalize", END)
```

Notes:

- `dispatch` returns `Send` objects; it does not write worker outputs itself.
- `write_section` must be safe to call N times.
- The merge subgraph includes the bounded quality repair loop.
- If `image_plan.required` is false, `image_generate` and `image_place` pass
  through quickly and still emit a trace line.

### 5.2 Nodes

- [ ] `router.py`
  - parse the brief;
  - force research/direct from `research_mode`;
  - if Tavily is unavailable, force direct with a reason;
  - emit `RouterDecision`.
- [ ] `research.py`
  - query builder;
  - parallel Tavily calls;
  - dedupe/rank/extract;
  - cache read/write;
  - fallback to direct mode on total failure.
- [ ] `orchestrator.py`
  - plan validation and word budget;
  - image policy resolution;
  - deterministic fallback outline.
- [ ] `workers.py`
  - section prompt with shared context;
  - citation instructions;
  - word-count and citation validation;
  - one retry;
  - emits `section` events.
- [ ] `reduce.py`
  - order by plan;
  - detect missing/duplicate sections;
  - assemble `MergedDraft`.
- [ ] `merge.py`, `quality.py`, `seo.py`
  - merge subgraph;
  - quality checks and one repair cycle;
  - SEO metadata with no new claims.
- [ ] `images.py`
  - decider, prompt builder, generator (bounded concurrency), placer;
  - failure warnings.
- [ ] `finalize.py`
  - assemble TOC, references, metadata;
  - persist `blog_documents`, `blog_sources`, `blog_images`;
  - refresh memory;
  - emit `blog` and `done` events.

### 5.3 Prompt rules (non-negotiable)

- Research mode: every external fact/number gets `[sN]`.
- Direct mode: no invented statistics, studies, dates, quotes, or URLs.
- Workers never write a references section.
- The finalizer writes exactly one references section.
- The SEO node never adds claims.
- Image prompts never depict real people, logos, or trademarks.

### 5.4 Graph tests with fakes

Create `backend/tests/blog_fixtures.py` with:

- `FakeChatModel` (structured + text);
- `FakeTavily` returning 3 sources;
- `FakeImageProvider` returning a tiny PNG;
- an in-memory SQLite session factory.

Tests:

- [ ] direct route completes without Tavily;
- [ ] research route carries 3 sources into the document;
- [ ] worker output order is deterministic regardless of completion order;
- [ ] a failing worker is retried and then replaced with a warning;
- [ ] quality repair runs once and not twice;
- [ ] image failure still finalizes;
- [ ] cache hit skips Tavily;
- [ ] `finalize` persists one document with sources and images.

### Done when

- A fake full run produces a Markdown article with a title, all planned
  sections, a references section, and a quality score.
- Every node emits at least one thought.
- No live network calls in tests.

---

## 6. Phase 4 — Orchestration and API

Goal: the graph runs in the background, streams to the browser, and persists
everything needed to reload.

### 6.1 Orchestration — `backend/app/blog/orchestration.py`

- [ ] `start_blog_task(task_id, settings)` → `asyncio.create_task(asyncio.to_thread(...))`.
- [ ] `run_blog_task(task_id, settings, *, engine=None)`:
  - claim the task lease;
  - load conversation, brief, memories;
  - build/compile the graph;
  - stream node updates;
  - checkpoint after each node;
  - persist the final document;
  - release the lease;
  - emit `done` or `error`.
- [ ] `recover_stale_blog_tasks(settings)` wired into the app lifespan next to
  the existing recovery.
- [ ] Stage map and progress percentages:

| Stage | Progress |
| --- | --- |
| router | 5 |
| research | 15 |
| orchestrator | 25 |
| workers | 30–65 (per section) |
| reduce | 72 |
| merge | 78 |
| quality | 82 |
| seo | 86 |
| images | 90–96 |
| finalize | 100 |

- [ ] Thought helpers: `_emit`, `_publish_task`, `_checkpoint` (copy the
  analysis orchestrator pattern; do not import its internals).
- [ ] Idempotency: `client_request_id` dedupe within a conversation.
- [ ] Failure handling: mark task failed, append a safe assistant message,
  publish `error`.

### 6.2 Endpoints — `backend/app/api/endpoints/blog.py`

- [ ] Register the router in `backend/app/main.py`.
- [ ] Session create/list/delete (surface `blog`).
- [ ] Send message:
  - validate brief;
  - create user message;
  - create `blog_documents` row in `generating` state (or reuse the latest for
    revisions);
  - create `agent_tasks` row (`blog_generate` / `blog_revise`);
  - store `state_json` with brief, short-term context, memories;
  - start the task;
  - return `{message_id, task_id, document_id, status}`.
- [ ] State endpoint: conversation, messages, active task, thoughts, document
  summaries, active document id.
- [ ] SSE endpoint: replay + tail + keep-alive, exactly like `chat.py`.
- [ ] Document endpoint: full Markdown, plan, research, sources, images, SEO,
  warnings.
- [ ] Preview endpoint: Markdown + resolved signed image URLs + `ETag`.
- [ ] PDF endpoint: render if stale, return bytes with `Content-Disposition`.
- [ ] Media endpoint: HMAC token validation + streamed bytes.
- [ ] Revise endpoint: new version with `supersedes_id`, carries prior content
  and the instruction.
- [ ] Regenerate endpoint: same brief, `force_refresh=true`, new version.
- [ ] Rate limits and `blog_enabled` guard.
- [ ] New errors in `core/errors.py`:
  - `BlogDisabledError`
  - `BlogNotFoundError`
  - `BlogDocumentNotReadyError`
  - `BlogResearchError`
  - `BlogImageError`
  - `BlogPDFError`

### 6.3 API tests

Mirror `test_chat_api.py`:

- [ ] auth required;
- [ ] owner scoping (other user gets 404);
- [ ] project boundary (wrong project gets 404);
- [ ] blog sessions do not appear in `/workspace` chat conversations;
- [ ] send creates a task with `task_type="blog_generate"`;
- [ ] state shape;
- [ ] SSE replay returns thoughts and `done`;
- [ ] preview `ETag` changes after regeneration;
- [ ] PDF headers and `%PDF-`;
- [ ] media token expiry;
- [ ] disabled flag returns the standard error;
- [ ] rate limit error envelope.

### Done when

- `curl` can create a session, send a brief, watch SSE, fetch state, preview, and
  PDF.
- Restarting the process resumes an interrupted task.
- Existing chat tests remain green.

---

## 7. Phase 5 — Frontend workspace

Goal: a clean, chat-first `/blog` workspace that matches the current UI and
shows the agent working in real time.

### 7.1 API client — `frontend/src/lib/api/blog.ts`

Types and functions:

```ts
export type BlogBrief = { … };
export type BlogDocumentSummary = { … };
export type BlogState = { … };
export type BlogStreamEvent = { … };

createBlogSession(token, projectId, title?)
listBlogSessions(token, projectId)
deleteBlogSession(token, projectId, sessionId)
sendBlogBrief(token, projectId, sessionId, message, brief, clientRequestId)
getBlogState(token, projectId, sessionId)
streamBlogEvents(token, projectId, sessionId, handlers): () => void
getBlogDocument(token, projectId, documentId)
getBlogPreview(token, projectId, documentId)
downloadBlogPdf(token, projectId, documentId, title)
reviseBlog(token, projectId, documentId, instruction, brief?)
regenerateBlog(token, projectId, documentId)
```

SSE handling:

- `fetch` with `Authorization` + `Accept: text/event-stream`;
- `ReadableStream` reader + frame parser;
- reconnect with backoff;
- stop on `done`/`error`;
- `AbortController` cleanup on unmount/session switch.

### 7.2 Store — `frontend/src/store/slices/blogSlice.ts`

Add to `frontend/src/store/index.ts`.

State:

- `currentSessionId`
- `sessions`
- `messages`
- `thoughts`
- `task`
- `documents`
- `activeDocumentId`
- `preview`
- `isStreaming`
- `error`

Reducers:

- `setSession`, `setSessions`, `setMessages`, `addThought`, `setThoughts`,
  `setTask`, `setDocuments`, `setActiveDocument`, `setPreview`,
  `setStreaming`, `setError`, `resetBlog`.

### 7.3 Components

- [ ] `frontend/src/app/blog/page.tsx` — auth guard, mirrors `app/chat/page.tsx`.
- [ ] `frontend/src/features/blog/BlogWorkspace.tsx`
  - layout: sidebar + chat + preview pane;
  - workspace bootstrap;
  - session restore from `localStorage`;
  - send/revise/regenerate;
  - stream lifecycle.
- [ ] `BlogSidebar.tsx` — sessions, new draft, delete confirmation.
- [ ] `BlogHeader.tsx` — `WorkspaceEmblem3D variant="blog"`, progress bar,
  mobile history/new buttons.
- [ ] `BlogComposer.tsx`
  - large textarea;
  - audience input;
  - tone select;
  - length select (600 / 1200 / 1800 / 2500 / custom);
  - research mode (`Auto`, `Always research`, `Direct`);
  - image mode (`Auto`, `Include images`, `Text only`);
  - keywords chips;
  - submit on Cmd/Ctrl+Enter;
  - disabled while generating.
- [ ] `BlogThread.tsx` — user bubbles, assistant progress messages, completion
  card.
- [ ] `BlogActivity.tsx`
  - groups thoughts by node;
  - live spinner for the current node;
  - durations;
  - expandable details (sources, queries, section word counts);
  - `aria-live="polite"`.
- [ ] `BlogSectionChecklist.tsx` — queued/writing/done/failed.
- [ ] `SourceStrip.tsx` — source cards with outbound links.
- [ ] `BlogPreview.tsx`
  - tabs: Preview / Sources;
  - `react-markdown` + `remark-gfm` + `rehype-sanitize`;
  - TOC;
  - images with captions;
  - empty/loading/error states.
- [ ] `BlogActions.tsx` — Preview, Download PDF, Copy Markdown, Revise,
  Regenerate; busy states and errors.
- [ ] `BlogEmptyState.tsx` — three example briefs.
- [ ] `WorkspaceEmblem3D.tsx` — add `"blog"` variant.
- [ ] `WorkspaceShell.tsx` — add the Blog nav item and section type.
- [ ] `frontend/src/app/globals.css` — `blog-*` classes only where Tailwind
  utilities are insufficient; reuse `ws-*` first.

### 7.4 Frontend behavior details

- Empty state shows a big composer and examples; no fake data.
- While streaming, the activity timeline is the focus; the composer stays
  visible but disabled.
- On completion, the preview pane opens automatically on `xl` screens; on
  smaller screens, the completion card offers a Preview action.
- Errors are safe and actionable, using `formatError`-style extraction.
- 401 triggers the same session-expired redirect as chat.
- Local cache: read immediately, reconcile with server, never trust stale
  signed URLs.

### 7.5 Frontend tests

- [ ] API client SSE parser and reconnect.
- [ ] `BlogWorkspace` renders empty/loading/generating/ready/error.
- [ ] Composer validation and Cmd+Enter.
- [ ] Activity groups thoughts and shows the current node.
- [ ] Preview renders headings, lists, links, images, and strips unsafe HTML.
- [ ] PDF download creates a blob URL and revokes it.
- [ ] Session restore from `localStorage` and server reconciliation.
- [ ] `WorkspaceShell` marks `/blog` active and keeps existing nav intact.

### Done when

- `npm run type-check`, `npm run lint`, and `npm test` pass.
- A user can write a brief, watch the full trace, preview the article, and
  download a PDF without leaving `/blog`.
- Chat and reports pages are visually unchanged.

---

## 8. Phase 6 — Preview, PDF, and polish

Goal: the output feels finished, not just functional.

- [ ] Preview typography: readable measure (65–75ch), heading hierarchy, figure
  spacing, caption styling.
- [ ] Sticky preview toolbar with title, word count, reading time, and actions.
- [ ] Source list with domain favicons (graceful fallback), dates, and
  `target="_blank" rel="noopener noreferrer"`.
- [ ] Copy Markdown with a success toast.
- [ ] PDF: cover, TOC, images, references, page numbers, correct margins.
- [ ] PDF error state with retry.
- [ ] Revision flow: instruction input, new version badge, "Version 2 of 2"
  selector, old versions readable.
- [ ] Warnings surface as a dismissible banner, not a blocking error.
- [ ] Reduced motion, keyboard navigation, focus rings, screen-reader labels.
- [ ] Mobile: slide-over sidebar, full-height preview sheet, composer safe area.
- [ ] Landing page: Blog Generation card links to `/blog` and "Coming soon" is
  removed only after the workspace is verified.
- [ ] Empty/loading/error skeletons match the workspace style.

### Done when

- Visual QA at 1280, 1440, and 390 px widths.
- No layout shift when images load.
- PDF opens in Preview/Acrobat with selectable text and embedded images.
- Every action has a visible busy and error state.

---

## 9. Phase 7 — Hardening, docs, rollout

### 9.1 Hardening

- [ ] Rate limits verified.
- [ ] Max word count/sections enforced end to end.
- [ ] Prompt-injection fencing reviewed.
- [ ] Tavily failure, image failure, LLM timeout, and PDF failure paths tested.
- [ ] Cache size bounded; stale entries cleaned on startup.
- [ ] Storage cleanup on session delete.
- [ ] Logs contain no prompts, article text, keys, or signed URLs.
- [ ] Database indexes checked with `EXPLAIN` for the main list queries.
- [ ] `BLOG_ENABLED=false` hides the nav item and returns a safe error.

### 9.2 Docs

- [ ] `README.md`: blog feature, env vars, run instructions.
- [ ] `docs/architecture.md`: blog graph and data flow.
- [ ] `docs/SETUP_ENV_AND_DATABASE.md`: migration `0007`, bucket, keys.
- [ ] `docs/PROGRESS.md`: phase status and verification notes.
- [ ] `backend/.env.example`: final blog block.
- [ ] `frontend/.env.example`: no new vars expected.

### 9.3 Verification commands

```bash
make check-migrations
make -C backend lint
make -C backend format
make -C backend test
npm run lint --prefix frontend
npm run type-check --prefix frontend
npm test --prefix frontend -- --run
```

### 9.4 Manual acceptance script

1. Sign in, open `/blog`.
2. Create a draft with: "Write a 1,200-word article for RevOps leaders on why
   data quality is a revenue lever. Analytical tone. Include sources."
3. Confirm the router chooses research.
4. Watch query building, Tavily calls, source ranking, planning, section
   writing, merge, QA, SEO, image generation, and finalization in the chat.
5. Confirm at least 3 sources and at least 1 image.
6. Open Preview: headings, paragraphs, links, images, references render.
7. Download PDF: cover, TOC, sections, images, references, page numbers.
8. Ask: "Make the playbook section more practical and add a governance
   section."
9. Confirm a new version is created, the old one is still readable, and the PDF
   reflects the revision.
10. Reload the page: session, trace, document, and preview restore.
11. Delete the session: it disappears from the sidebar and media is cleaned up.

---

## 10. File map

### Backend — new

```text
backend/app/blog/__init__.py
backend/app/blog/state.py
backend/app/blog/schemas.py
backend/app/blog/prompts.py
backend/app/blog/llm.py
backend/app/blog/graph.py
backend/app/blog/orchestration.py
backend/app/blog/memory.py
backend/app/blog/cache.py
backend/app/blog/media.py
backend/app/blog/pdf.py
backend/app/blog/tools/__init__.py
backend/app/blog/tools/tavily.py
backend/app/blog/tools/images.py
backend/app/blog/nodes/__init__.py
backend/app/blog/nodes/router.py
backend/app/blog/nodes/research.py
backend/app/blog/nodes/orchestrator.py
backend/app/blog/nodes/dispatch.py
backend/app/blog/nodes/workers.py
backend/app/blog/nodes/reduce.py
backend/app/blog/nodes/merge.py
backend/app/blog/nodes/quality.py
backend/app/blog/nodes/seo.py
backend/app/blog/nodes/images.py
backend/app/blog/nodes/finalize.py
backend/app/api/endpoints/blog.py
backend/app/schemas/blog.py
backend/app/db/repositories/blog.py
backend/app/assets/fonts/DejaVuSans.ttf
backend/app/assets/fonts/DejaVuSans-Bold.ttf
backend/tests/blog_fixtures.py
backend/tests/test_blog_schemas.py
backend/tests/test_blog_cache.py
backend/tests/test_blog_memory.py
backend/tests/test_blog_tavily.py
backend/tests/test_blog_images.py
backend/tests/test_blog_pdf.py
backend/tests/test_blog_graph.py
backend/tests/test_blog_orchestration.py
backend/tests/test_blog_api.py
backend/tests/test_blog_media.py
supabase/migrations/0007_blog_agent.sql
```

### Backend — modified

```text
backend/pyproject.toml
backend/uv.lock
backend/app/main.py
backend/app/config/settings.py
backend/app/core/errors.py
backend/app/core/limiter.py
backend/app/db/models.py
backend/app/db/repositories/conversations.py
backend/app/services/orchestrator.py        # only to register blog recovery, if needed
backend/app/api/endpoints/workspace.py      # filter chat surface
backend/.env.example
scripts/check_migration.py
backend/tests/test_schema_readiness.py
```

### Frontend — new

```text
frontend/src/app/blog/page.tsx
frontend/src/features/blog/BlogWorkspace.tsx
frontend/src/features/blog/BlogSidebar.tsx
frontend/src/features/blog/BlogHeader.tsx
frontend/src/features/blog/BlogComposer.tsx
frontend/src/features/blog/BlogThread.tsx
frontend/src/features/blog/BlogActivity.tsx
frontend/src/features/blog/BlogSectionChecklist.tsx
frontend/src/features/blog/SourceStrip.tsx
frontend/src/features/blog/BlogPreview.tsx
frontend/src/features/blog/BlogActions.tsx
frontend/src/features/blog/BlogEmptyState.tsx
frontend/src/features/blog/blog-cache.ts
frontend/src/lib/api/blog.ts
frontend/src/store/slices/blogSlice.ts
frontend/src/features/blog/*.test.ts(x)
```

### Frontend — modified

```text
frontend/src/features/workspace/WorkspaceShell.tsx
frontend/src/features/workspace/WorkspaceEmblem3D.tsx
frontend/src/store/index.ts
frontend/src/app/globals.css
frontend/src/features/marketing/HomeLandingPage.tsx
frontend/package.json
frontend/package-lock.json
```

---

## 11. API contract summary

| Method | Path | Request | Response |
| --- | --- | --- | --- |
| POST | `/api/v1/projects/{p}/blog/sessions` | `{title?}` | `BlogSessionResponse` |
| GET | `/api/v1/projects/{p}/blog/sessions` | — | `BlogSessionResponse[]` |
| DELETE | `/api/v1/projects/{p}/blog/sessions/{s}` | — | 204 |
| POST | `/api/v1/projects/{p}/blog/sessions/{s}/messages` | `{message, brief?, client_request_id?}` | `{message_id, task_id, document_id, status}` |
| GET | `/api/v1/projects/{p}/blog/sessions/{s}/state` | — | `BlogStateResponse` |
| GET | `/api/v1/projects/{p}/blog/sessions/{s}/stream` | — | SSE |
| GET | `/api/v1/projects/{p}/blog/documents/{d}` | — | `BlogDocumentResponse` |
| GET | `/api/v1/projects/{p}/blog/documents/{d}/preview` | — | `BlogPreviewResponse` |
| GET | `/api/v1/projects/{p}/blog/documents/{d}/pdf` | — | `application/pdf` |
| GET | `/api/v1/blog/media/{image}` | `?token=` | image bytes |
| POST | `/api/v1/projects/{p}/blog/documents/{d}/revise` | `{instruction, brief?}` | `{task_id, document_id}` |
| POST | `/api/v1/projects/{p}/blog/documents/{d}/regenerate` | `{force_refresh?}` | `{task_id, document_id}` |

SSE event types: `thought`, `task`, `sources`, `plan`, `section`, `image`,
`blog`, `done`, `error`.

---

## 12. State and progress contract

```python
PIPELINE_STEPS = [
    ("router", "Choosing a generation route"),
    ("research", "Researching sources"),
    ("orchestrator", "Planning the article"),
    ("workers", "Writing sections"),
    ("reduce", "Collecting section drafts"),
    ("merge", "Merging and checking quality"),
    ("seo", "Optimizing title and metadata"),
    ("images", "Creating and placing images"),
    ("finalize", "Finalizing the article"),
]
```

`agent_tasks.completed_steps` stores these node names. `current_step` uses the
human label. `progress_percent` follows the table in Phase 4.

---

## 13. Test matrix

| Area | Unit | Integration | Manual |
| --- | --- | --- | --- |
| Router | mode parsing, overrides | direct + research runs | check reason copy |
| Research | ranking, dedupe | fake Tavily | 3+ sources with links |
| Planning | schema, word budget, image policy | plan persists | outline visible |
| Workers | citations, word count, retry | map-reduce order | section checklist |
| Merge | ordering, duplicates | repair cycle | coherent transitions |
| Quality | citation/number checks | failing draft repair | warning banner |
| SEO | slug, meta, keywords | persists | preview metadata |
| Images | provider parsing, Pillow validation | failure fallback | images in article |
| Memory | surface isolation, dedupe | follow-up uses memory | revision respects tone |
| Cache | key/TTL/invalidation | second run skips Tavily | faster repeat |
| PDF | layout, fonts, images | endpoint bytes | open in Acrobat |
| Media | token expiry/owner | signed URL loads | images render |
| API | schemas, auth | CRUD + SSE | full flow |
| Frontend | parser, states, preview | mocked stream | visual QA |

---

## 14. Definition of done

- [ ] Router, research, direct, map-reduce, merge subgraph, QA, SEO, image, and
  finalize nodes exist and execute in the documented order.
- [ ] Euri text and image models are called through the OpenAI SDK /
  LangChain `ChatOpenAI`; Tavily is called through the official client.
- [ ] The blog cites sources with inline `[n]` markers and a references section.
- [ ] Direct mode never invents statistics or URLs.
- [ ] Images are generated, stored privately, placed with alt text and captions,
  and render in preview and PDF.
- [ ] Short-term and long-term memory work and stay scoped to the blog surface.
- [ ] Local caching works on the backend and in the browser.
- [ ] Every agent action streams to the blog chat in real time and survives a
  reload.
- [ ] `/blog` is a clean, chat-first workspace aligned with the existing UI.
- [ ] Preview and PDF export both work, with proper text formatting and images.
- [ ] Owner scoping, project boundaries, rate limits, and secret handling are
  verified.
- [ ] All backend and frontend checks pass.
- [ ] `docs/PROGRESS.md` and docs are updated.
- [ ] No analysis-agent regressions.

---

## 15. Suggested commit sequence

1. `feat(blog): add dependencies, settings, and env placeholders`
2. `feat(blog): add schema, models, repositories, and migration`
3. `feat(blog): add LLM, Tavily, image, cache, memory, and media adapters`
4. `feat(blog): add LangGraph nodes, subgraphs, and map-reduce workers`
5. `feat(blog): add orchestration, API, SSE, and PDF endpoints`
6. `feat(blog): add /blog workspace, API client, store, and navigation`
7. `feat(blog): add preview, PDF actions, revisions, and polish`
8. `test(blog): add graph, API, PDF, and UI coverage`
9. `docs(blog): update env, architecture, and progress`

Ask for approval before pushing, per `docs/AGENT.md`.

---

## 16. Risks and mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Euri structured-output incompatibility | Nodes fail or loop | JSON-mode fallback + Pydantic validation + one repair |
| Tavily quota/timeouts | Slow or incomplete research | Per-query cache, bounded queries, direct fallback |
| Worker fan-out overload | Rate limits/timeouts | Semaphore, per-call timeout, retry budget |
| Long blogs exceed context | Truncated sections | Section-only prompts + digests, not full drafts |
| Citation drift | Unsupported claims | Structured citation ids, QA checks, no invented URLs |
| Image model unavailable | Missing visuals | Text-only fallback + typographic PDF cover |
| PDF layout regressions | Ugly exports | Deterministic tests + visual QA samples |
| Migration constraint mismatch | Runtime insert failures | Static migration check + schema readiness test |
| Blog drafts leak into chat | Confusing UI | `surface` filter everywhere |
| Secrets in logs | Security incident | No prompt/content logging; safe error envelope |

---

## 17. Decisions

Confirmed with the user:

1. **Workspace:** separate `/blog` workspace with its own nav item, drafts
   sidebar, big chat interface, and preview pane. Do not add a blog mode to
   `/chat`.
2. **Revisions:** a follow-up instruction creates a new version in the same
   session (`supersedes_id` chain). Older versions remain readable and the PDF
   is regenerated for the new version.
3. **Landing page:** keep the Blog Generation card on "Coming soon" until
   `/blog` passes visual QA, then link it to `/blog`. Phase 6 owns this change.

Technical checks to perform during the build (not blocking):

4. **Image endpoint shape:** does Euri accept `response_format="b64_json"` for
   `euri-image-fast`, or should the adapter expect a URL? Support both; pick the
   default after one live call.
5. **Image sizes:** confirm supported sizes (1024×1024, 1024×1536, 1536×1024).
   Default to 1024×1024 until confirmed.
6. **PDF fonts:** confirm it is acceptable to commit DejaVuSans and
   DejaVuSans-Bold (license permits redistribution) for Unicode support.

If a technical check fails, adjust the affected adapter, not the architecture.
