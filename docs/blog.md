# InsightFlow AI — Blog Generation Agent

## Architecture & Design

Status: design proposal (pre-implementation)
Owner: InsightFlow AI
Related: `docs/blog_agent_architucture.md` (source architecture), `docs/blog_plan.md` (implementation plan)

---

## 1. Purpose

Add a **Blog Generation Agent** to InsightFlow AI that turns a short brief into a
long-form, source-backed article, with optional generated imagery, a live agent
trace, a chat-first workspace, preview, and PDF export.

The agent must:

- choose between **web research** and **direct generation** with a router node;
- research with **Tavily** and carry structured, citable results forward;
- plan the article and write it with **map-reduce workers** (one worker per section);
- merge worker output in a **subgraph**, then run quality and SEO passes;
- decide images, write prompts, generate images with the **OpenAI SDK against
  Euri**, and place them in the article;
- keep **short-term and long-term memory**;
- use **local caching** for research, plans, and repeated requests;
- stream every agent action into the blog chat in real time;
- preview the result and export a **properly formatted PDF with text and images**;
- preserve provenance: sources, outbound links, and no invented statistics.

The architecture follows `docs/blog_agent_architucture.md`. This document records what
is kept, what is tightened for a production FastAPI service, and how the agent
plugs into the existing InsightFlow backend and UI.

---

## 2. What the attached architecture gives us

The source architecture defines:

```text
USER -> ROUTER
          |-- research --> RESEARCHER -> TAVILY -> RESEARCH DATA --+
          |-- direct: TOPIC ----------------------------------------+
                                                                    v
                                                              ORCHESTRATOR
                                                                    |
                                                                 PLANNER
                                                                    |
                                                               TASK LIST
                                                                    |
                                                             MAP / DISPATCH
                                                                    |
                          +-----------------+---------------+---------+
                          v                 v               v
                       WORKER 1          WORKER 2        WORKER N
                          +-----------------+---------------+
                                            v
                                        REDUCE NODE
                                            |
                                       MERGE CONTENT
                                            |
                                        QUALITY CHECK
                                            |
                                        SEO OPTIMIZATION
                                            |
                                     DECIDE IMAGE NEEDS
                                            |
                                     GENERATE AND PLACE
                                            |
                                       FINAL FORMATTER
                                            |
                                        FINAL BLOG
```

We keep that topology exactly. The changes below are implementation contracts,
not architectural changes:

| Source model | Implementation decision |
| --- | --- |
| Router chooses research or direct | `router` node returns a validated `RouterDecision` with confidence and reason. A user override (`research_mode`) can force a route. |
| Researcher → Tavily → research data | `research` **subgraph**: query builder → parallel Tavily calls → dedupe/rank/extract → `ResearchBundle`. |
| Orchestrator + planner + outline + tasks | One `orchestrator` node produces a single validated `BlogPlan` (title, thesis, sections, SEO seed, image policy). |
| Map/dispatch → N workers | LangGraph `Send` fan-out, bounded by a semaphore. One worker invocation per `SectionTask`. |
| `worker_outputs` reducer | `Annotated[list[SectionDraft], operator.add]` plus deterministic ordering by section id. |
| Reduce → merge → QA → SEO | `reduce` node, then a compiled **merge subgraph** (`merge → quality → seo`) invoked once. |
| Image decision → prompts → generate → place | `image_decider`, `image_prompt_builder`, `image_generator`, `image_placer` nodes; provider abstraction over Euri/OpenAI-compatible images API. |
| Final formatter | `finalize` node writes Markdown + metadata + sources + image references, persists the blog, and exposes PDF generation. |

The source document's rule that **only worker output reaches the reduce node**
is preserved: research data is shared context for workers, never a worker result.

---

## 3. System context in this repository

The blog agent is a sibling feature of the existing data-analysis chat, not a
replacement. It reuses proven infrastructure.

```mermaid
flowchart LR
    subgraph Browser
        B1["/blog BlogWorkspace"]
        B2["Blog chat + trace + preview"]
    end

    subgraph FastAPI
        A1["blog endpoints"]
        A2["blog orchestration service"]
        A3["LangGraph blog graph"]
        A4["event bus (SSE)"]
        A5["memory service"]
        A6["cache service"]
        A7["storage adapter"]
        A8["blog PDF renderer"]
    end

    subgraph External
        E1["Euri chat completions (OpenAI SDK)"]
        E2["Euri images (OpenAI SDK)"]
        E3["Tavily"]
    end

    subgraph Data
        D1["PostgreSQL / Supabase"]
        D2["private object storage"]
        D3["local cache directory"]
    end

    B1 --> A1
    A1 --> A2
    A2 --> A3
    A3 --> A4
    A3 --> A5
    A3 --> A6
    A3 --> E1
    A3 --> E2
    A3 --> E3
    A2 --> D1
    A3 --> A7
    A7 --> D2
    A6 --> D3
    A8 --> A7
```

### Reused from the existing backend

| Capability | Existing module | Reuse |
| --- | --- | --- |
| Auth + owner scoping | `core/auth.py`, `core/ownership.py` | Unchanged |
| Projects / workspace | `api/endpoints/workspace.py` | The blog uses the same auto-created project |
| Conversations + messages | `db/models.py`, `db/repositories/conversations.py`, `messages.py` | Reused with a `surface` discriminator |
| Durable task state, leases, recovery | `services/orchestrator.py`, `db/repositories/agent_tasks.py` | Same pattern, new task types |
| Live activity rows | `agent_thoughts` | Reused; new `node` metadata |
| SSE event bus | `services/events.py` | Reused; channel is the conversation UUID |
| Short/long-term memory | `services/memory.py` | Reused; blog-scoped metadata |
| LLM transport | `services/llm.py` (httpx) | Kept for the analysis agent; blog adds LangChain/OpenAI SDK |
| Object storage + signed URLs | `services/storage.py` | Reused; new `blog-media` bucket |
| PDF writer | `services/pdf.py` | Not reused for blogs (no image support); new renderer |
| Error envelope | `core/errors.py` | New blog-specific subclasses |
| Rate limiting | `core/limiter.py` | New route limits |

Key schema constraint in the existing DB: `agent_tasks.task_type` has a check
constraint with only the analysis task types. Migration `0007` must extend it
with `blog_generate` and `blog_revise`.

---

## 4. Backend architecture

### 4.1 Package layout

```text
backend/app/blog/
├── __init__.py
├── graph.py                 # top-level StateGraph + compiled app
├── state.py                 # BlogGraphState TypedDict + reducers
├── schemas.py               # Pydantic contracts for every node boundary
├── prompts.py               # versioned system/user prompts
├── llm.py                   # LangChain ChatOpenAI + OpenAI SDK helpers
├── tools/
│   ├── __init__.py
│   ├── tavily.py            # Tavily client + normalized search results
│   └── images.py            # provider abstraction (Euri/OpenAI-compatible)
├── nodes/
│   ├── __init__.py
│   ├── router.py
│   ├── research.py          # research subgraph
│   ├── orchestrator.py      # analysis + plan + image policy
│   ├── dispatch.py          # Send fan-out
│   ├── workers.py           # section writer
│   ├── reduce.py
│   ├── merge.py             # merge subgraph (merge -> quality -> seo)
│   ├── quality.py
│   ├── seo.py
│   ├── images.py            # decide -> prompts -> generate -> place
│   └── finalize.py
├── orchestration.py         # background run, checkpoints, events, persistence
├── memory.py                # blog-scoped short/long-term memory adapter
├── cache.py                 # research/plan/request cache
├── media.py                 # image persistence + signed media URLs
└── pdf.py                   # Markdown + images -> PDF
```

New API surface:

```text
backend/app/api/endpoints/blog.py
backend/app/schemas/blog.py
backend/app/db/repositories/blog.py
```

### 4.2 Graph topology

Top-level graph:

```mermaid
flowchart TB
    START([start]) --> ROUTER[router]
    ROUTER -->|research| RESEARCH[research subgraph]
    ROUTER -->|direct| ORCH[orchestrator / planner]
    RESEARCH --> ORCH
    ORCH --> DISPATCH[dispatch]
    DISPATCH -->|Send per section| WORKER[write_section]
    WORKER --> REDUCE[reduce]
    REDUCE --> MERGE[merge subgraph]
    MERGE --> IMG_DECIDE[image decider]
    IMG_DECIDE --> IMG_PROMPT[image prompt builder]
    IMG_PROMPT --> IMG_GEN[image generator]
    IMG_GEN --> IMG_PLACE[image placer]
    IMG_PLACE --> FINAL[finalize]
    FINAL --> END([end])
```

Research subgraph:

```mermaid
flowchart LR
    S([start]) --> Q[build_queries]
    Q --> T1[Tavily query 1]
    Q --> T2[Tavily query 2]
    Q --> T3[Tavily query N]
    T1 --> R[rank_and_extract]
    T2 --> R
    T3 --> R
    R --> E([ResearchBundle])
```

Merge subgraph (the "sub graph" in the requested flow):

```mermaid
flowchart LR
    S([merged draft]) --> M[merge]
    M --> Q[quality check]
    Q -->|pass| SEO[seo optimizer]
    Q -->|repair| W[failing sections]
    W --> M
    SEO --> E([SeoMetadata + markdown])
```

The repair edge is bounded: at most **one** repair cycle
(`BLOG_MAX_REPAIR_CYCLES=1`). A second failure records a warning and continues,
so the user still receives a usable draft.

Image subgraph:

```mermaid
flowchart LR
    S([SEO draft]) --> D[decide image needs]
    D --> P[build prompts]
    P --> G[generate images in parallel]
    G -->|ok| PL[place + captions]
    G -->|failed| WARN[record warning, continue]
    WARN --> PL
    PL --> E([blog with images])
```

### 4.3 State contract

LangGraph state is a `TypedDict` carrying plain JSON-safe payloads; Pydantic
models are validated at node boundaries and dumped into the state. This keeps
checkpointing and SSE payloads serializable.

```python
# backend/app/blog/state.py
import operator
from typing import Annotated, Any, Literal, TypedDict


class BlogGraphState(TypedDict, total=False):
    # identity
    task_id: str
    conversation_id: str
    project_id: str
    owner_id: str
    blog_id: str | None
    version: int

    # input
    brief: dict[str, Any]                 # BlogBrief
    user_message: str
    short_term: dict[str, Any]
    relevant_memories: list[dict[str, Any]]

    # routing
    mode: Literal["research", "direct"]
    route_reason: str

    # research
    research: dict[str, Any] | None       # ResearchBundle
    source_urls: list[str]

    # planning
    plan: dict[str, Any] | None           # BlogPlan
    section_tasks: list[dict[str, Any]]   # SectionTask

    # map-reduce
    worker_outputs: Annotated[list[dict[str, Any]], operator.add]
    worker_errors: Annotated[list[dict[str, Any]], operator.add]

    # reduce / merge / quality / seo
    merged: dict[str, Any] | None         # MergedDraft
    quality: dict[str, Any] | None        # QualityReport
    seo: dict[str, Any] | None            # SeoMetadata

    # images
    image_plan: dict[str, Any] | None     # ImagePlan
    images: Annotated[list[dict[str, Any]], operator.add]

    # finish
    final: dict[str, Any] | None          # FinalBlog
    warnings: Annotated[list[str], operator.add]
    progress: dict[str, Any]
```

Why dicts instead of Pydantic objects in state:

- LangGraph checkpointers and SSE both need deterministic serialization.
- Node boundaries call `Model.model_validate(state["..."])`, so validation is
  still strict.
- A failed node can write a structured error into state without breaking the
  checkpoint.

### 4.4 Nodes and responsibilities

| Node | Input | Output | User-visible trace |
| --- | --- | --- | --- |
| `router` | brief, short-term context, memories | `mode`, `route_reason` | "Research needed because…" |
| `build_queries` | topic, audience, gaps | 3–6 queries | "Preparing search queries" |
| `tavily_search` | one query | raw results | One `tool_call` + result count per query |
| `rank_and_extract` | raw results | `ResearchBundle` | "Ranked N sources; kept M" |
| `orchestrator` | brief + research | `BlogPlan` | Outline preview, word budget, image policy |
| `dispatch` | plan | `SectionTask`s | "Dispatching 6 section writers" |
| `write_section` | one `SectionTask` | `SectionDraft` | One line per section start/finish |
| `reduce` | worker outputs | ordered drafts | "All 6 sections returned" |
| `merge` | ordered drafts | `MergedDraft` | "Merging transitions and removing overlap" |
| `quality` | merged + research | `QualityReport` | Issues found / pass |
| `seo` | reviewed draft | `SeoMetadata` | Slug, meta description, keyword coverage |
| `image_decider` | draft + plan policy | `ImagePlan` | "2 images add value" or "text only" |
| `image_prompt_builder` | `ImagePlan` | prompts + alt text | Prompt count |
| `image_generator` | prompts | `GeneratedImage`s | Per-image progress |
| `image_placer` | draft + images | draft with image blocks | Placement anchors |
| `finalize` | everything | `FinalBlog` + DB/storage | Word count, reading time, export ready |

Every node emits an `agent_thoughts` row and an SSE event **before** doing its
work (status `running`) and after it completes (status `completed` or `failed`).
This is what makes the whole run visible in the chat.

### 4.5 Research subgraph

**Query builder.** The LLM returns a `QueryPlan`:

```python
class QueryPlan(BaseModel):
    queries: list[str]          # 3-6
    intent: str
    recency_required: bool
```

Rules:

- At least one broad query, one comparison/analysis query, and one
  recency/statistics query when the topic is time-sensitive.
- Deduplicate near-identical queries.
- Honor `BLOG_TAVILY_MAX_QUERIES`.

**Tavily.** `backend/app/blog/tools/tavily.py` uses the official
`tavily-python` client:

```python
client.search(
    query=query,
    search_depth=settings.tavily_search_depth,   # "advanced"
    max_results=settings.tavily_max_results,
    include_answer=False,
    include_raw_content=False,
    include_domains=None,
    exclude_domains=None,
)
```

Each call is independently timeout-guarded and retried once for transient
network errors. Per-query results are cached (see §4.17).

**Rank and extract.** Deterministic post-processing, not another LLM call:

1. Normalize URLs, drop duplicates and tracking parameters.
2. Drop non-http(s) URLs, unsafe hosts, and results with empty titles.
3. Score by relevance, recency, domain quality, and snippet completeness.
4. Keep the top `BLOG_MAX_SOURCES` (default 8).
5. Build a compact research digest for prompts (title, domain, date, snippet,
   extracted facts).
6. Optionally run one LLM extraction pass to produce `key_facts`, each tied to
   source ids.

**Output contract:**

```python
class KeyFact(BaseModel):
    statement: str
    source_ids: list[str]
    confidence: Literal["high", "medium", "low"]


class SourceRecord(BaseModel):
    id: str                    # "s1", "s2", ...
    url: str
    title: str
    domain: str
    snippet: str
    published_at: str | None
    score: float
    credibility: Literal["high", "medium", "low"]


class ResearchBundle(BaseModel):
    queries: list[str]
    summary: str
    key_facts: list[KeyFact]
    sources: list[SourceRecord]
    gaps: list[str]
```

**Fallback.** If Tavily is not configured or all calls fail, the run continues in
direct mode with a visible warning (`research_unavailable`). The blog is then
written without external claims; the QA pass blocks invented statistics.

### 4.6 Orchestrator / planner

The planner receives the brief, research bundle, short-term context, and
relevant long-term memories. It returns a `BlogPlan`:

```python
class SectionPlan(BaseModel):
    id: str                    # "intro", "section-1", ...
    heading: str
    purpose: str
    target_words: int
    key_points: list[str]
    must_cite: bool
    requires_image: bool
    image_intent: str | None


class BlogPlan(BaseModel):
    title: str
    slug: str
    angle: str
    thesis: str
    audience: str
    tone: str
    language: str
    target_word_count: int
    sections: list[SectionPlan]
    seo_keywords: list[str]
    meta_description: str
    image_required: bool
    image_policy: Literal["none", "cover", "inline", "cover_and_inline"]
```

Validation rules:

- 3–`BLOG_MAX_SECTIONS` sections (default max 12).
- Sum of `target_words` within ±20% of the requested length.
- The first and last sections are introduction and conclusion.
- `requires_image` is only true when the plan's image policy allows images.
- `slug` is lowercase, ASCII, hyphenated, and deduplicated per project.
- If the user chose `image_mode="never"`, `image_required` must be false.
- If the user chose `image_mode="always"`, at least a cover image is required.

Word budget example for 1,200 words:

| Section | Words |
| --- | --- |
| Introduction | 120 |
| Context / why it matters | 180 |
| 3 body sections | 220 each |
| Practical playbook | 180 |
| Conclusion + takeaways | 120 |

### 4.7 Map-reduce workers

`dispatch` builds one `SectionTask` per section and uses LangGraph's `Send` API:

```python
return [Send("write_section", {"task": task, **shared}) for task in tasks]
```

Each worker receives:

```python
class SectionTask(BaseModel):
    section: SectionPlan
    order: int
    brief: BlogBrief
    plan_digest: str              # title, thesis, all headings, neighbor summaries
    research_digest: str          # only relevant facts/sources
    style_guide: str              # voice, tone, banned phrases, formatting
    previous_summary: str | None
    next_summary: str | None
```

The worker returns:

```python
class CitationUse(BaseModel):
    source_id: str
    claim: str


class SectionDraft(BaseModel):
    section_id: str
    heading: str
    markdown: str
    citations: list[CitationUse]
    word_count: int
    image_anchor: str | None
```

Worker rules:

- Write only its own section; never repeat the introduction or conclusion.
- Use short paragraphs, descriptive headings, and concrete examples.
- In research mode, every external fact or number must carry `[sN]`.
- In direct mode, never invent statistics, dates, quotes, or studies.
- Do not add a References section (the finalizer does that once).
- Return a complete draft; truncation is detected by word-count validation.

Concurrency: a `threading.Semaphore(BLOG_MAX_WORKERS)` limits simultaneous
worker calls. Default 4. Each worker call has its own timeout and one retry on
transport/validation failure. Failed workers are recorded and replaced by a
short placeholder section only after the retry budget is exhausted; the user
sees a warning and can regenerate.

Ordering: `worker_outputs` is reduced with `operator.add`; `reduce` sorts by
`plan.sections` order and rejects duplicate or missing section ids.

### 4.8 Merge subgraph

`merge` (a compiled subgraph invoked by the top-level graph):

1. **Merge node.** Joins sections, writes transitions, removes duplicated
   sentences, normalizes heading levels, keeps citation markers intact.
   Output: `MergedDraft`.
2. **Quality node.** Deterministic checks plus one structured LLM review:

   - every planned section exists, in order;
   - word count within tolerance;
   - each section has an introduction/body/conclusion shape;
   - citation ids exist and every `must_cite` section cites at least one source;
   - no fabricated URLs;
   - no duplicated paragraphs (> 40-token shingle overlap);
   - tone and reading level match the brief;
   - direct mode: no statistics/studies presented as fact;
   - research mode: numeric claims carry a citation.

   Output: `QualityReport` with `passed`, `score`, `issues[]`,
   `required_revisions[]`.
3. **SEO node.** Produces slug, meta title, meta description, keyword
   coverage, heading audit, and link suggestions (outbound from sources,
   optional internal links to dashboards/reports when the user asks). It must
   not add claims or keyword-stuff.

If quality fails, the graph routes the failing section ids back to
`write_section` once, then re-runs merge/quality. After the repair budget, the
blog is finalized with `warnings`.

### 4.9 Image pipeline

**Decider.** The decider sees the SEO draft, the plan image policy, and the
user's image mode. It returns:

```python
class ImageSpec(BaseModel):
    id: str
    role: Literal["cover", "inline"]
    section_id: str | None
    anchor: str | None             # exact heading or paragraph marker
    prompt: str
    negative_prompt: str | None
    alt_text: str
    caption: str
    size: str                      # provider-specific, e.g. "1024x1024"
    style: str


class ImagePlan(BaseModel):
    required: bool
    rationale: str
    images: list[ImageSpec]
```

Rules:

- Hard cap `BLOG_IMAGE_MAX_PER_BLOG` (default 3).
- At most one inline image per section.
- Never illustrate a section that is purely textual (legal, code, tables).
- Prompts describe editorial illustrations, not photorealistic depictions of
  real people or brand logos.
- Alt text is descriptive and does not repeat the caption.

**Generator.** Provider abstraction:

```python
class ImageProvider(Protocol):
    def generate(self, spec: ImageSpec) -> GeneratedImageBytes: ...
```

Default implementation uses the **OpenAI Python SDK** against Euri:

```python
from openai import OpenAI

client = OpenAI(
    api_key=settings.euri_api_key,
    base_url=settings.euri_base_url,
    timeout=settings.blog_image_timeout_seconds,
)
result = client.images.generate(
    model=settings.image_model,      # IMAGE_MODEL=euri-image-fast
    prompt=spec.prompt,
    size=spec.size,
    n=1,
    response_format="b64_json",
)
```

The adapter accepts both `b64_json` and `url` responses. If Euri's image
endpoint rejects `response_format`, retry without it and download the URL.
Generated bytes are validated with Pillow (format, dimensions, size cap) before
storage.

**Placement.** The placer inserts a Markdown block at the planned anchor:

```markdown
![Alt text](blog-media://IMAGE_ID "Caption")

*Caption text*
```

The finalizer resolves `blog-media://` to a signed media URL for storage and
HTML/PDF rendering, so the stored Markdown stays provider-independent.

**Failure behavior.** If an image fails, the blog continues without it and
records `image_generation_failed` in `warnings`. If the cover fails, the blog
uses the first successful inline image as the cover; if none succeed, it renders
a typographic cover in the PDF.

### 4.10 Execution, checkpoints, and real-time trace

The run happens in a background thread, exactly like the existing analysis
orchestrator:

```text
POST /messages
  -> create user message
  -> create agent_tasks row (task_type="blog_generate")
  -> return {task_id, status:"processing"}
  -> asyncio.create_task(asyncio.to_thread(run_blog_task, task_id, ...))
       -> claim lease
       -> build graph
       -> graph.stream(stream_mode="updates")
       -> persist each node result + emit thought/SSE
       -> finalize + release lease
```

Checkpointing:

- `agent_tasks.state_json` stores the latest graph state (node outputs are
  trimmed to prompt-safe sizes; full drafts live in `blog_documents`).
- `agent_tasks.completed_steps` stores completed node names.
- On restart, `recover_stale_tasks` resumes from the first missing node.
- The graph itself uses LangGraph's in-memory checkpointer for the lifetime of
  one run. A Postgres checkpointer is an optional later upgrade; durable
  resumability already comes from `agent_tasks`.

Events:

| Event | Payload | UI use |
| --- | --- | --- |
| `thought` | id, task_id, thought_type, content, metadata | Activity timeline |
| `task` | progress_percent, current_step, completed_steps | Progress bar |
| `sources` | list of source cards | Source chips |
| `plan` | outline summary | Outline preview |
| `section` | section id, heading, status, word count | Section checklist |
| `image` | image id, status, url, alt | Image tiles |
| `blog` | blog id, version, title, word count | Preview enablement |
| `done` | task_id, blog_id | Stop stream |
| `error` | code, message, next_step | Error card |

SSE endpoint mirrors `chat.py`: replay persisted thoughts first, then tail the
in-process bus, then fall back to polling persisted thoughts every second.
Keep-alive comments every 15 seconds.

### 4.11 Persistence model

Migration: `supabase/migrations/0007_blog_agent.sql`.

#### Conversation discriminator

Add `surface` to `conversations`:

```sql
alter table public.conversations
  add column if not exists surface text not null default 'chat'
  check (surface in ('chat', 'blog'));
```

This keeps chat history out of the blog sidebar and blog drafts out of the
analysis workspace. `ConversationRepository` gains a `surface` filter with
`"chat"` as the default for existing callers.

#### Task types

```sql
alter table public.agent_tasks drop constraint if exists agent_tasks_task_type_check;
alter table public.agent_tasks add constraint agent_tasks_task_type_check
  check (task_type in (
    'upload_process', 'clean_validate', 'analyze',
    'create_dashboard', 'create_report',
    'blog_generate', 'blog_revise'
  ));
```

#### `blog_documents`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | uuid pk | |
| `owner_id` | uuid | indexed |
| `project_id` | uuid fk projects | cascade |
| `conversation_id` | uuid fk conversations | cascade |
| `task_id` | uuid fk agent_tasks | set null |
| `version` | integer | unique with conversation |
| `supersedes_id` | uuid fk blog_documents | revision chain |
| `status` | text | `draft`, `generating`, `ready`, `failed` |
| `title`, `slug` | text | slug unique per project |
| `mode` | text | `research` / `direct` |
| `audience`, `tone`, `language` | text | brief snapshot |
| `target_word_count` | integer | |
| `word_count` | integer | |
| `reading_time_minutes` | integer | |
| `brief_json` | jsonb | full `BlogBrief` |
| `plan_json` | jsonb | full `BlogPlan` |
| `research_json` | jsonb | full `ResearchBundle` |
| `outline_json` | jsonb | section summaries |
| `seo_json` | jsonb | `SeoMetadata` |
| `quality_json` | jsonb | `QualityReport` |
| `content_markdown` | text | canonical article |
| `content_html` | text | optional sanitized render |
| `cover_image_id` | uuid fk blog_images | |
| `pdf_storage_path` | text | cached PDF |
| `pdf_version` | integer | invalidate on edit |
| `warnings_json` | jsonb | |
| `created_at`, `updated_at` | timestamptz | |

Indexes: `(owner_id, updated_at desc)`, `(project_id, updated_at desc)`,
`(conversation_id, version desc)`, unique `(project_id, slug)` where status is
`ready`.

#### `blog_sources`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | uuid pk | |
| `blog_id` | uuid fk blog_documents | cascade |
| `source_key` | text | `s1`, `s2`, … |
| `url`, `title`, `domain` | text | |
| `snippet` | text | |
| `published_at` | date | nullable |
| `credibility` | text | high/medium/low |
| `score` | real | |
| `used_in_sections` | jsonb | section ids |
| `accessed_at` | timestamptz | |

Unique `(blog_id, source_key)`.

#### `blog_images`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | uuid pk | |
| `blog_id` | uuid fk blog_documents | cascade |
| `owner_id` | uuid | indexed |
| `role` | text | cover/inline |
| `section_id` | text | nullable |
| `anchor` | text | nullable |
| `prompt` | text | |
| `negative_prompt` | text | |
| `alt_text`, `caption` | text | |
| `provider`, `model`, `size` | text | |
| `storage_path` | text | `blog-media` bucket |
| `width`, `height`, `bytes` | integer | |
| `status` | text | ready/failed |
| `error_code` | text | |
| `created_at` | timestamptz | |

#### Storage

New private bucket `blog-media` (local storage root + Supabase bucket). Media
keys:

```text
projects/{project_id}/blog/{blog_id}/images/{image_id}.png
projects/{project_id}/blog/{blog_id}/exports/{slug}-v{version}.pdf
```

`scripts/check_migration.py` is extended to assert the new table, columns,
bucket, and task-type constraint.

### 4.12 API surface

All routes are owner-scoped and verify the project boundary, matching `chat.py`.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/projects/{project_id}/blog/sessions` | Create a blog session |
| `GET` | `/api/v1/projects/{project_id}/blog/sessions` | List blog sessions |
| `DELETE` | `/api/v1/projects/{project_id}/blog/sessions/{session_id}` | Delete a session and its blogs |
| `POST` | `/api/v1/projects/{project_id}/blog/sessions/{session_id}/messages` | Send a brief or revision |
| `GET` | `/api/v1/projects/{project_id}/blog/sessions/{session_id}/state` | Full state for reload |
| `GET` | `/api/v1/projects/{project_id}/blog/sessions/{session_id}/stream` | SSE trace |
| `GET` | `/api/v1/projects/{project_id}/blog/documents/{blog_id}` | Blog document + metadata |
| `GET` | `/api/v1/projects/{project_id}/blog/documents/{blog_id}/preview` | Markdown/HTML preview |
| `GET` | `/api/v1/projects/{project_id}/blog/documents/{blog_id}/pdf` | PDF download |
| `GET` | `/api/v1/blog/media/{image_id}` | Signed media bytes |
| `POST` | `/api/v1/projects/{project_id}/blog/documents/{blog_id}/revise` | Create a new version |
| `POST` | `/api/v1/projects/{project_id}/blog/documents/{blog_id}/regenerate` | Re-run generation |

Request for the first message (`multipart/form-data` is unnecessary; JSON keeps
the contract clean):

```json
{
  "message": "Write a 1,200-word article on why revenue teams should treat data quality as a growth lever.",
  "brief": {
    "audience": "revenue leaders at B2B SaaS companies",
    "tone": "analytical",
    "target_word_count": 1200,
    "language": "en",
    "keywords": ["data quality", "revenue operations"],
    "must_include": [],
    "must_avoid": [],
    "research_mode": "auto",
    "image_mode": "auto"
  },
  "client_request_id": "uuid"
}
```

`GET /state` returns:

```json
{
  "conversation": { "...": "..." },
  "messages": [],
  "task": { "status": "running", "progress_percent": 42 },
  "thoughts": [],
  "documents": [
    {
      "id": "uuid",
      "version": 1,
      "title": "…",
      "status": "generating",
      "mode": "research",
      "word_count": null,
      "has_pdf": false
    }
  ],
  "active_document_id": "uuid"
}
```

`GET /preview` returns Markdown plus resolved image URLs and an `ETag`. `GET
/pdf` returns `application/pdf` with `Content-Disposition: attachment` and an
`ETag` derived from `blog_id + version + pdf_version`.

### 4.13 LLM layer

Two paths share one configuration:

1. **LangChain for graph nodes.** `langchain_openai.ChatOpenAI` pointed at Euri
   with `TEXT_MODEL` (`euri-auto`). This keeps LangGraph node code idiomatic and
   gives us prompt templates, message history, and structured output.
2. **OpenAI SDK for images.** `openai.OpenAI` pointed at the same Euri base URL
   with `IMAGE_MODEL` (`euri-image-fast`).

`backend/app/blog/llm.py`:

```python
from langchain_openai import ChatOpenAI
from openai import OpenAI


def build_chat_model(settings: Settings) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.text_model,
        api_key=settings.euri_api_key,
        base_url=settings.euri_base_url,
        temperature=settings.blog_temperature,
        timeout=settings.blog_llm_timeout_seconds,
        max_retries=settings.blog_max_retries,
    )


def build_image_client(settings: Settings) -> OpenAI:
    return OpenAI(
        api_key=settings.euri_api_key,
        base_url=settings.euri_base_url,
        timeout=settings.blog_image_timeout_seconds,
        max_retries=settings.blog_max_retries,
    )
```

Structured output helper:

```python
def invoke_structured(model, schema: type[BaseModel], system: str, user: str):
    # 1. with_structured_output(schema, method="json_schema")
    # 2. fall back to method="json_mode"
    # 3. validate with Pydantic; one repair round-trip with the validation error
    ...
```

This matters because `euri-auto` may not accept every structured-output mode.
The fallback keeps the graph deterministic and testable.

Model selection: `TEXT_MODEL` and `IMAGE_MODEL` are blog-specific. If they are
blank, fall back to `EURI_MODEL` / `LLM_PROVIDER` behavior and surface a clear
configuration error in the chat rather than failing silently.

Prompt versioning: every prompt lives in `prompts.py` with a
`PROMPT_VERSION` constant included in the cache key. Changing a prompt
invalidates cached plans and drafts.

### 4.14 Tavily

Settings:

```env
TAVILY_API_KEY=
TAVILY_SEARCH_DEPTH=advanced
TAVILY_MAX_RESULTS=8
TAVILY_MAX_QUERIES=5
TAVILY_TIMEOUT_SECONDS=30
```

Client behavior:

- sync client used inside worker threads (matches the existing orchestrator's
  thread model);
- timeout per request;
- one retry on timeout/5xx;
- normalized result shape (`title`, `url`, `content`, `score`, `published_date`);
- per-query cache with a 24-hour TTL;
- if the key is missing, router forces direct mode and the UI explains why.

### 4.15 Memory

**Short-term memory.** Reuse `short_term_context()` and
`refresh_short_term_summary()`. The blog brief, plan, and last version summary
are also stored in `conversation.metadata_json`:

```json
{
  "surface": "blog",
  "summary": "…",
  "blog": {
    "last_document_id": "uuid",
    "last_version": 2,
    "last_title": "…",
    "last_mode": "research"
  }
}
```

Follow-up messages ("make it more practical", "add a section on governance")
carry: last document markdown, plan, quality report, and the user's instruction.

**Long-term memory.** Store only durable facts, using existing `agent_memories`
types:

| Fact | `memory_type` | Example |
| --- | --- | --- |
| Voice/tone preference | `preference` | "Prefers direct, practical tone; dislikes hype." |
| Audience | `preference` | "Writes for revenue leaders, not engineers." |
| Banned phrases | `preference` | "Never use 'game-changer' or 'unlock'." |
| Recurring topic | `pattern` | "Publishes about RevOps data quality." |
| Strong outline pattern | `pattern` | "Prefers a playbook section near the end." |
| Post-publication insight | `insight` | "Longer intros underperform for this audience." |

Scope memories with `metadata_json.surface = "blog"` and retrieve with the
existing hybrid scoring. The blog memory adapter filters by `surface` so
analysis memories do not leak into article prompts.

When to write long-term memory:

- only when the user explicitly states a preference, or
- when the same preference is observed in two separate sessions, or
- after a successful revision where the user's instruction clearly implies a
  durable rule.

Never copy the full article into memory.

### 4.16 Caching (local)

Two layers.

**Backend local cache** (`backend/app/blog/cache.py`):

- Root: `BLOG_CACHE_DIR` (default `.data/cache/blog`).
- Entries: JSON files with `{key, created_at, expires_at, payload}`.
- Atomic writes (`tmp` + `os.replace`), size cap per entry.
- In-process `LRU` for hot reads.
- Key: SHA-256 of canonical JSON:

  ```json
  {
    "kind": "research" | "plan" | "draft" | "request",
    "prompt_version": "blog-v1",
    "model": "euri-auto",
    "topic": "…",
    "brief": { "…": "…" },
    "research_hash": "…",
    "section_id": "…"
  }
  ```

TTLs:

| Kind | TTL | Reason |
| --- | --- | --- |
| Tavily query results | 24 h | Save quota, tolerate retries |
| Research bundle | 24 h | Same sources for the same queries |
| Plan | 7 days | Repeat requests are common |
| Section draft | 7 days | Only reused with identical inputs |
| Final document | 30 days | Preview/PDF regeneration |

Invalidation:

- deleting a blog session deletes its cache namespace;
- changing the prompt version or model changes the key;
- a "Regenerate" action bypasses the cache (`force_refresh=true`).

**Frontend local cache** (`localStorage`):

- `insightflow.blog.lastSession` — last session id.
- `insightflow.blog.state.<sessionId>` — messages, thoughts, task, documents,
  blog preview, with a 10-minute TTL (matches `ChatWorkspace`).
- Cache is read on mount and on session switch, then reconciled with the server;
  server state always wins.
- Never cache access tokens or signed media URLs; media URLs are refreshed from
  the server.

### 4.17 PDF export

The existing `services/pdf.py` is a Helvetica-only writer with no image support,
so blogs get a dedicated renderer: `backend/app/blog/pdf.py` using **fpdf2**.

Coverage:

- cover page: title, subtitle, author/workspace, date, cover image;
- table of contents with page numbers;
- headings (`h1`–`h3`), paragraphs, bold/italic inline text, bullet and numbered
  lists, blockquotes, horizontal rules;
- images: resolved from object storage, scaled to content width, centered,
  caption underneath, page-break aware;
- code blocks: monospaced font with light background (no syntax highlighting);
- tables: basic pipe tables with header shading;
- references: numbered list with clickable URLs and access dates;
- footer: page number, blog title, "Generated by InsightFlow AI";
- deterministic layout: same content + same image bytes = same PDF bytes.

Pipeline:

1. Fetch `blog_documents.content_markdown`, `blog_sources`, `blog_images`.
2. Parse Markdown with a small, explicit parser (headings, paragraphs, lists,
   quotes, images, links, tables, code fences).
3. Resolve `blog-media://IMAGE_ID` to bytes through the storage adapter.
4. Render with fpdf2 + bundled DejaVuSans/DejaVuSans-Bold (Unicode-safe).
5. Store at `projects/{project_id}/blog/{blog_id}/exports/{slug}-v{version}.pdf`.
6. Set `pdf_storage_path` and `pdf_version`.

ETag: `"{blog_id}-v{version}-pdf{pdf_version}"`. A changed Markdown or image set
increments `pdf_version`. The endpoint regenerates on demand if the stored PDF
is missing or stale.

Why fpdf2: pure Python (no native Cairo/Pango), predictable in Docker, supports
embedded images and Unicode with bundled fonts, and is easy to unit test.

### 4.18 Media serving

Images and PDFs live in a private bucket. `<img>` tags cannot send an
`Authorization` header, so media URLs use a short-lived HMAC token:

```text
GET /api/v1/blog/media/{image_id}?token=<owner>.<exp>.<signature>
```

- HMAC-SHA256 over `image_id + owner_id + exp` using
  `BLOG_MEDIA_SIGNING_SECRET` (falls back to `EXPORT_SIGNING_SECRET`).
- TTL `SIGNED_URL_TTL_SECONDS` (default 300 s), refreshed by `/state` and
  `/preview`.
- The endpoint verifies the token, loads the `blog_images` row, checks the
  project/owner boundary, and streams bytes with a long cache header for the
  browser but `private` visibility.
- PDFs use the standard authenticated endpoint and a `Blob` download in the
  browser, mirroring `downloadReportPdf`.

### 4.19 Security, limits, and failure handling

Security:

- Every route scopes by `owner_id` and verifies `project_id`.
- Tavily URLs are treated as data, never fetched server-side except through
  Tavily itself. This avoids SSRF.
- Image prompts are length-capped; user text is fenced in prompts to reduce
  prompt injection.
- Markdown is rendered with sanitization on the client; no raw user HTML.
- Media tokens are owner-scoped and expire quickly.
- Secrets never appear in logs, responses, or error payloads.
- PDF generation never evaluates HTML or JavaScript.

Limits:

```env
BLOG_ENABLED=true
BLOG_MAX_WORKERS=4
BLOG_MAX_SECTIONS=12
BLOG_DEFAULT_WORD_COUNT=1200
BLOG_MAX_WORD_COUNT=5000
BLOG_MAX_REPAIR_CYCLES=1
BLOG_LLM_TIMEOUT_SECONDS=90
BLOG_TASK_TIMEOUT_SECONDS=600
BLOG_MAX_RETRIES=2
BLOG_TEMPERATURE=0.4
BLOG_IMAGE_MAX_PER_BLOG=3
BLOG_IMAGE_TIMEOUT_SECONDS=120
BLOG_IMAGE_CONCURRENCY=2
BLOG_MAX_SOURCES=8
BLOG_CACHE_DIR=.data/cache/blog
BLOG_CACHE_TTL_HOURS=168
BLOG_MEDIA_BUCKET=blog-media
```

Rate limits:

- `POST /messages`, `/revise`, `/regenerate`: `BLOG_RATE_LIMIT` (default
  `10/hour`).
- PDF: `60/hour`.
- Preview/state/stream: no route-level limit beyond the global default.

Failure matrix:

| Failure | Behavior |
| --- | --- |
| Router LLM fails | Default to direct mode, warning, continue |
| Tavily missing/failing | Direct mode, warning, no external claims |
| Planner invalid twice | Fall back to a deterministic 6-section outline |
| One worker fails | Retry once; then placeholder + warning |
| Merge LLM fails | Concatenate sections with a deterministic join |
| QA fails after repair | Finalize with warnings and a lower quality score |
| SEO fails | Use plan-level slug/meta description |
| Image generation fails | Text-only blog, warning, PDF typographic cover |
| PDF fails | API error with retry; blog remains previewable |
| Task lease expires | Existing recovery resumes from the last checkpoint |

---

## 5. Frontend architecture

### 5.1 Route and navigation

New route:

```text
frontend/src/app/blog/page.tsx          # auth guard, mirrors app/chat/page.tsx
frontend/src/features/blog/BlogWorkspace.tsx
frontend/src/features/blog/*            # components below
frontend/src/lib/api/blog.ts
frontend/src/store/slices/blogSlice.ts
```

`WorkspaceShell`:

- extend `WorkspaceSection` to `"chat" | "blog" | "dashboards" | "reports"`;
- add `{ label: "Blog", icon: "edit_note", section: "blog", href: "/blog" }`;
- keep the existing rail/mobile behavior.

`WorkspaceEmblem3D`:

- extend the variant union with `"blog"`;
- add a pen/page/wordmark geometry in the same navy/cyan material language;
- fall back gracefully if WebGL is unavailable.

Landing page: change the Blog Generation card from "Coming soon" to an
"Open blog studio" link. Keep the existing `AgentEmblem3D variant="blog"`.

### 5.2 Workspace layout

A clean, chat-first page with a big conversation column.

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ WorkspaceShell (existing header + rail)                                  │
├───────────────┬─────────────────────────────────────┬────────────────────┤
│ Drafts        │ Blog chat                           │ Preview pane       │
│ (sessions)    │                                     │ (xl and up)        │
│               │  header: Blog studio + emblem       │                    │
│ + New draft   │  progress bar                       │                    │
│               │                                     │  Preview | Sources │
│ Draft 1       │  user brief bubble                  │  rendered markdown │
│ Draft 2       │  assistant progress cards           │  images, TOC       │
│               │  live activity timeline             │                    │
│               │  section checklist                  │  Download PDF      │
│               │                                     │  Copy markdown     │
│               │  ┌───────────────────────────────┐  │                    │
│               │  │ Brief composer                │  │                    │
│               │  │ topic / audience / tone /     │  │                    │
│               │  │ length / images / research    │  │                    │
│               │  └───────────────────────────────┘  │                    │
└───────────────┴─────────────────────────────────────┴────────────────────┘
```

Behavior:

- **No active draft:** a large centered hero composer with a one-line brief
  input, quick-start chips, and three example briefs.
- **Generating:** the activity timeline is the main content; the composer is
  disabled with a "working" state. The preview pane shows the outline as it is
  planned.
- **Ready:** the chat shows a completion card (title, word count, reading time,
  source count, image count) with **Preview**, **Download PDF**, **Revise**, and
  **Regenerate** actions.
- **Mobile:** sidebar becomes a slide-over; the preview opens as a full-height
  sheet; the composer stays pinned above the safe-area inset.

### 5.3 Components

| Component | Responsibility |
| --- | --- |
| `BlogWorkspace` | Owns session loading, streaming, send/revise/regenerate, layout |
| `BlogSidebar` | Session list, create, delete, active state |
| `BlogHeader` | Emblem, title, subtitle, progress, mobile actions |
| `BlogComposer` | Brief input, audience/tone/length controls, research/image modes |
| `BlogThread` | User/assistant messages and completion cards |
| `BlogActivity` | Timeline of thoughts grouped by node, live status, durations |
| `BlogSectionChecklist` | Per-section status: queued/writing/done/failed |
| `SourceStrip` | Source cards with domain, title, date, outbound link |
| `BlogPreview` | Markdown render, TOC, images, source list, empty/loading/error |
| `BlogActions` | Preview, PDF, copy, revise, regenerate |
| `BlogEmptyState` | Example briefs and explanation of the flow |

### 5.4 Data flow and state

- `BlogWorkspace` fetches `/workspace` to get the project, then lists blog
  sessions, then loads the last session from `localStorage` or server state.
- Sending a brief:
  1. create a session if none is active;
  2. `POST /messages`;
  3. load state;
  4. open the SSE stream with `streamBlogEvents`.
- SSE handling mirrors `streamChatEvents`:
  - parse `event:`/`data:` frames;
  - deduplicate thoughts by id;
  - update task progress;
  - update document cards;
  - stop on `done`/`error`;
  - reconnect with the last seen thought id after a network drop.
- The preview pane requests `/preview` only when a document is ready or the
  user opens the pane; it uses the returned `ETag` to avoid re-rendering.
- PDF download uses `fetch` + `Blob`, then an object URL click, exactly like
  `downloadReportPdf`.

Redux slice (`blogSlice`) stores:

```ts
type BlogState = {
  currentSessionId: string | null;
  sessions: BlogSession[];
  messages: BlogMessage[];
  thoughts: BlogThought[];
  task: BlogTask | null;
  documents: BlogDocumentSummary[];
  activeDocumentId: string | null;
  preview: BlogPreview | null;
  isStreaming: boolean;
  error: string | null;
};
```

### 5.5 Rendering and design language

- Markdown: `react-markdown` + `remark-gfm`, with `rehype-sanitize` and no
  `dangerouslySetInnerHTML` for article body content.
- Images: `next/image` where possible; signed media URLs otherwise a plain
  `<img>` with explicit width/height to avoid layout shift.
- Typography: existing `font-display` for headings and the workspace's
  navy/cyan palette (`#020a1a`, `#06142b`, `#071733`, `#1b3d6b`, `#38bdf8`,
  `#7dd3fc`, `#eef7ff`, `#93aac8`).
- Buttons: existing `ws-btn3d` variants; composer: `ws-composer`; cards:
  `ws-depth-card`; page wrapper: `ws-page`.
- Motion: respect `prefers-reduced-motion`; use subtle reveal for activity rows
  and no layout-jumping animations while streaming.
- Accessibility: the activity feed is an `aria-live="polite"` region; progress
  uses `role="progressbar"`; all icon buttons have labels; focus rings match
  the existing `#38bdf8` pattern.

---

## 6. Environment variables

The user has already added the blog block to `backend/.env.example`:

```env
# BLOG AGENT
IMAGE_MODEL=euri-image-fast
TEXT_MODEL=euri-auto
EURI_API_KEY=
EURI_BASE_URL=https://api.euron.one/api/v1/euri
TAVILY_API_KEY=
```

Proposed final block (safe placeholders only; real values live in `.env`):

```env
# ---------------------------------------------------------------------------
# Blog generation agent
# ---------------------------------------------------------------------------
BLOG_ENABLED=true

# Text generation uses the OpenAI SDK through LangChain ChatOpenAI against Euri.
TEXT_MODEL=euri-auto
# Image generation uses the OpenAI SDK images endpoint against Euri.
IMAGE_MODEL=euri-image-fast
# Shared Euri credentials (already used by the analysis agent).
EURI_API_KEY=
EURI_BASE_URL=https://api.euron.one/api/v1/euri

# Research
TAVILY_API_KEY=
TAVILY_SEARCH_DEPTH=advanced
TAVILY_MAX_RESULTS=8
TAVILY_MAX_QUERIES=5
TAVILY_TIMEOUT_SECONDS=30

# Generation budgets
BLOG_MAX_WORKERS=4
BLOG_MAX_SECTIONS=12
BLOG_DEFAULT_WORD_COUNT=1200
BLOG_MAX_WORD_COUNT=5000
BLOG_MAX_REPAIR_CYCLES=1
BLOG_LLM_TIMEOUT_SECONDS=90
BLOG_TASK_TIMEOUT_SECONDS=600
BLOG_MAX_RETRIES=2
BLOG_TEMPERATURE=0.4

# Images
BLOG_IMAGE_MAX_PER_BLOG=3
BLOG_IMAGE_TIMEOUT_SECONDS=120
BLOG_IMAGE_CONCURRENCY=2

# Sources and cache
BLOG_MAX_SOURCES=8
BLOG_CACHE_DIR=.data/cache/blog
BLOG_CACHE_TTL_HOURS=168
BLOG_MEDIA_BUCKET=blog-media
# Optional; falls back to EXPORT_SIGNING_SECRET.
BLOG_MEDIA_SIGNING_SECRET=

# Rate limits
BLOG_RATE_LIMIT=10/hour
BLOG_PDF_RATE_LIMIT=60/hour
```

Notes:

- `EURI_API_KEY`, `EURI_BASE_URL`, and `TAVILY_API_KEY` already exist in
  `backend/.env`; `TEXT_MODEL` and `IMAGE_MODEL` must be added there too.
- `TEXT_MODEL` and `IMAGE_MODEL` are the names from the user's env block and are
  used directly by the blog agent.
- Keep the existing `EURI_MODEL` for the analysis agent; it is not reused for
  blogs.

---

## 7. Dependencies

Backend (`backend/pyproject.toml`, resolved and locked with `uv`):

```toml
"langgraph",
"langchain",
"langchain-core",
"langchain-openai",
"openai",
"tavily-python",
"fpdf2",
"pillow",
```

Notes:

- `langchain-openai` depends on `openai`; pinning both explicitly keeps the
  image client available.
- `fpdf2` requires Pillow for image embedding.
- Pin exact versions during implementation with `uv add` and commit
  `backend/uv.lock`; the ranges above should be resolved against the current
  release, not guessed.
- No native PDF dependency (no WeasyPrint/Cairo), which keeps the Docker image
  reproducible.

Frontend (`frontend/package.json`):

```json
"react-markdown": "^9",
"remark-gfm": "^4",
"rehype-sanitize": "^6"
```

No chart or editor dependency is needed for this phase.

---

## 8. Observability

- Structured logs: `blog_task_start`, `blog_node_start`, `blog_node_complete`,
  `blog_research_sources`, `blog_worker_complete`, `blog_image_complete`,
  `blog_task_complete`, `blog_task_failed`; never log prompts or full drafts.
- Thought metadata: `node`, `section_id`, `duration_ms`, `model`, `tokens`,
  `source_count`, `warning_count`.
- Task row: `progress_percent`, `current_step`, `completed_steps`,
  `state_json`, `error_json`.
- Metrics (later): generation latency, Tavily calls per blog, image failure
  rate, cache hit rate, PDF render time.
- Debug endpoint (development only): `GET /api/v1/projects/{id}/blog/tasks/{task_id}/debug`
  returning the trimmed graph state. Off in production.

---

## 9. Testing strategy

Unit:

- Pydantic schema validation and URL/slug normalization.
- Router decision parsing and override behavior.
- Research dedupe/ranking and credibility scoring.
- Plan validation (section count, word budget, image policy).
- Map-reduce ordering, duplicate detection, missing section handling.
- Citation validation (unknown ids, uncited numeric claims).
- Direct-mode "no invented statistics" rule.
- Cache key stability, TTL expiry, and invalidation.
- Memory scoping (`surface=blog` vs analysis).
- PDF: page count, headings, image presence, references, Unicode.
- Signed media token validation and expiry.

Graph (fake LLM/Tavily/image provider):

- direct route with no research;
- research route with 3 sources and citations;
- worker failure and retry;
- image failure degrades to text-only;
- quality repair cycle;
- cache hit short-circuits research;
- resume from a checkpoint.

API (SQLite in-memory, like `test_chat_api.py`):

- session CRUD is owner-scoped;
- project boundary is enforced;
- send creates a `blog_generate` task;
- state returns documents and thoughts;
- SSE replays persisted thoughts and terminates on `done`;
- preview has an `ETag`;
- PDF returns `application/pdf` and `%PDF-`;
- rate limit returns the standard error envelope.

Frontend:

- API client parses/streams SSE;
- `BlogWorkspace` empty, loading, generating, ready, and error states;
- activity timeline groups thoughts by node;
- preview renders Markdown and images without raw HTML;
- PDF download triggers a blob;
- local cache restores and reconciles.

Migration:

- `scripts/check_migration.py` asserts `blog_documents`, `blog_sources`,
  `blog_images`, `conversations.surface`, the task-type constraint, and the
  `blog-media` bucket.
- `test_schema_readiness.py` asserts the SQLAlchemy models match the migration.

---

## 10. Non-goals (this phase)

- Publishing directly to WordPress/Ghost/LinkedIn.
- Multi-language UI (the article language is a brief field; the UI stays English).
- Real-time collaborative editing.
- Fine-tuning or training on user content.
- A full CMS with scheduling and approval workflows.
- Billing or per-token quotas beyond rate limiting.

These are natural follow-ups once the generation loop is stable.

---

## 11. Decisions and open questions

Confirmed with the user:

1. **Workspace:** separate `/blog` route with a big chat interface, not a mode
   inside `/chat`. New "Blog" item in the existing workspace navigation.
2. **Follow-ups:** revise the same document and create a new version in the same
   session. History is preserved and the PDF is regenerated for the new version.
3. **Landing page:** keep "Coming soon" until `/blog` has passed visual QA, then
   point the card at `/blog`.

Defaults chosen in this design:

4. **Image provider:** OpenAI SDK images endpoint against Euri, model
   `IMAGE_MODEL=euri-image-fast`, with a provider abstraction so another
   OpenAI-compatible endpoint can be swapped in.
5. **Text provider:** OpenAI SDK / LangChain `ChatOpenAI` against Euri, model
   `TEXT_MODEL=euri-auto`.
6. **Research toggle:** automatic router with a user override
   (`research_mode: auto | always | never`).
7. **PDF renderer:** `fpdf2` with bundled DejaVu fonts and embedded images.
8. **LangGraph persistence:** in-memory checkpointer for one run plus
   `agent_tasks` stage checkpoints for restart recovery; Postgres checkpointer
   is an optional later upgrade.

Remaining technical checks for the implementer (do not block Phase 1):

- Does the Euri images endpoint accept `response_format="b64_json"`, or should
  the adapter default to URL responses? The adapter supports both.
- Is `euri-image-fast` available to the provided key, and what sizes does it
  support? Default to 1024×1024 until confirmed.
- Confirm that committing the DejaVuSans/DejaVuSans-Bold fonts (license permits
  redistribution) is acceptable for Unicode PDF output.
