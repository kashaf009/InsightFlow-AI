## 17. Repository structure

```text
ai-bi-agent/
├── frontend/                       # Next.js + TypeScript
│   ├── src/app/
│   ├── src/components/
│   ├── src/features/
│   ├── src/lib/api/                # generated OpenAPI types + client
│   ├── src/lib/supabase/
│   └── package.json
├── backend/                        # FastAPI
│   ├── app/
│   │   ├── api/v1/
│   │   ├── core/                   # config, auth, errors, request IDs
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── analytics/
│   │   ├── cleaning/
│   │   ├── agent/
│   │   └── main.py
│   ├── tests/
│   └── pyproject.toml
├── supabase/
│   └── migrations/
├── docs/
│   ├── PRD.md
│   ├── NEW_PLAN.MD
│   ├── SETUP_ENV_AND_DATABASE.md
│   ├── PROGRESS.md
│   └── DECISIONS.md
├── .env.example files (frontend/ and backend/)
└── README.md
```

## Blog agent graph and data flow

The blog agent lives under `backend/app/blog/` and is exposed through
`backend/app/api/endpoints/blog.py`. It shares auth, storage adapters, and the
event bus with the analysis agent, but owns its graph, cache, media, and
persistence (`blog_documents`, `blog_sources`, `blog_images` from migration
`0007_blog_agent.sql`).

```text
START → router → (research | direct) → orchestrator → dispatch
      → [Send] write_section → reduce → merge → quality
      → (repair | seo) → image_decider → image_prompts
      → image_generate → image_place → finalize → END
```

- `router` classifies the brief and conversation context into research or
  direct drafting. All brief, source, and draft text entering a prompt is
  wrapped with `fence_untrusted` so it is treated as data, never instructions.
- `research` builds Tavily queries, ranks sources, and stores a bounded digest
  in task state. Adapter timeouts and failures degrade to a smaller evidence
  set rather than aborting the run.
- `orchestrator` clamps the requested word count and section count to settings,
  produces a plan digest, and `dispatch` fans out bounded `write_section`
  workers via LangGraph `Send`. `reduce` and `merge` assemble the sections;
  `quality` can route once through `repair` before `seo`.
- `image_decider` chooses anchors, `image_prompts` writes prompts,
  `image_generate` calls Euri through the OpenAI SDK, and `image_place` inserts
  logical `blog-media://` URIs into the Markdown.
- `finalize` persists a versioned document with `supersedes_id`, sources,
  images, quality report, SEO metadata, and warnings. Image bytes and cached
  PDFs go to the private `blog-media` bucket; the API hands the browser only
  short-lived HMAC-signed links.

The frontend `/blog` route mounts a dedicated `BlogShell` (no analysis nav).
`BlogWorkspace` bootstraps sessions, sends briefs over the message endpoint,
consumes SSE thoughts/task/document events, and loads previews per selected
version. Copy, PDF, revise, and regenerate operate on the viewed document;
revise/regenerate are disabled while viewing an older version. The cache strips
image URLs before writing to `localStorage`, so expired signed links are never
replayed from cache. Backend failure paths are exercised with fakes and
temporary directories — tests never call Tavily, Euri, or the network.