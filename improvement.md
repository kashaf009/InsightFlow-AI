# Complete unified plan — chat improvement + blog generation improvement

## Ground rules

- Backend work stays strictly **FastAPI + LangGraph + LangChain**.
- **One sub-phase feature per commit**; no bundling graph/API/UI work.
- No push without explicit approval.
- Tests use fakes, temp dirs, and in-memory SQLite only. No live Tavily/Euri calls in tests.
- Credentials stay only in `backend/.env`; never committed or printed.
- Tailwind utilities only; minimal primitive CSS. Icons vertically centered with labels.
- Blog stays separate from data-analysis: no Chat/Dashboards/Reports nav inside blog.

---

## Confirmed root causes

### Chat

- Composer is disabled while sending/switching/busy, so the user cannot keep instructing the chat.
- Stop only aborts the browser SSE fetch; it does not cancel/pause the backend task.
- Conversation state cache is short-lived and not a full per-chat workspace model.
- Switching/deleting is not fully optimistic or instant.
- Artifacts are not reliably delivered as chat cards with inline preview/PDF.
- Right-side preview competes with the chat; it should become a separate Report Preview section.
- Cross-chat memory retrieval is not conversation-isolated everywhere.

### Blog

- Workers generate six complete sections (~1100 words), but the merge LLM collapses them to 9 words. Quality then sees all sections missing and continues with warnings. Final output becomes only title + TOC + references.
- Image generation fails because the model emits `size: "16:9"`. Euri rejects that with HTTP 400; valid sizes include `1024x1024`, `1344x768`, `768x1344`, etc.
- References are flat; `[s1]` markers are plain text and not tied to the respective source info.
- Current Stop cancels the task, marks the document failed, and adds a message — it does not pause/preserve.
- Backend PDF rendering works; frontend likely cancels the object URL too early after `link.click()`.

---

## Target behavior

### Chat workspace

- Each chat is independent: no shared cache, no shared memory, no cross-chat relation.
- Only the user’s own chats are visible.
- One default chat exists on first open; no extra chats until explicitly created.
- Create/delete/switch are instant and optimistic.
- Chat stays open while work runs.
- Pause and Stop work immediately and are scoped to the active conversation.
- Research/planning/generation/export steps stream live with exact queries, pages, ETA, and Stop.
- Completed tasks deliver PDF and preview directly in chat.
- Report preview is a separate section, not a right-side chat panel.

### Blog

- Typed `stop` + Enter or Stop/Pause button pauses the run; nothing is deleted or marked failed.
- Resume continues from checkpoint.
- Article order is always:
  1. Topic
  2. Table of Contents
  3. Subtopics with real info and images
  4. References tied to the respective info
- PDF export works reliably.
- Images generate with valid Euri sizes and appear inside relevant subtopics.

---

# Commit plan

## Phase 1 — Chat workspace isolation and cache

### Commit 1 — Per-conversation cache and draft model

Files: `ChatWorkspace.tsx`, new chat cache helper, tests.

- Replace the single 10-minute state cache with a per-conversation workspace cache:
  - messages,
  - thoughts,
  - uploads/actions,
  - active task,
  - composer draft,
  - attachments,
  - scroll/selection state.
- Hydrate cached chat before network.
- Prune quota-safe entries; clear all caches on sign-out.
- Keep cache strictly keyed by conversation id and owner/session context.
- Tests: cache hit, cache miss, corrupt cache, quota pruning, sign-out clearing.

### Commit 2 — Default one chat, no auto-extra chats

Files: chat API/backend workspace bootstrap, frontend initialization, tests.

- On first workspace open, create exactly one default chat only if none exists.
- Reuse existing chats otherwise.
- Never auto-create another chat on render/switch/reload.
- Ensure list/state/query endpoints filter by owner and chat surface only.
- Tests: zero chats → one default; one chat → unchanged; user A cannot see user B’s chats.

### Commit 3 — Instant create, delete, and switch

Files: `ChatWorkspace.tsx`, chat API client, tests.

- New chat: optimistic sidebar entry, backend create, rollback only on failure.
- Delete: optimistic removal, remove cache, cancel/pause active task if needed, select next chat immediately.
- If the last chat is deleted, create one fresh default chat to preserve the invariant.
- Switch: load cache first, then reconcile network in the background.
- Guard all async responses by conversation id so stale chats cannot overwrite the active one.
- Tests: rapid create/delete/switch, stale response ignored, delete-last-chat behavior.

### Commit 4 — Always-open composer with per-chat draft

Files: `ChatWorkspace.tsx`, tests.

- Keep textarea and new-chat control usable while a task is running.
- Replace the useless draft/plus affordance with one clear new-chat icon/button.
- Store draft text and attachments per conversation.
- Enter sends only when appropriate; Shift+Enter remains newline.
- Icons centered with labels/ARIA names.
- Tests: typing while busy, draft restored per chat, no cross-chat draft leakage.

---

## Phase 2 — Chat execution control and live narration

### Commit 5 — Chat backend pause/stop API

Files: chat endpoint, orchestrator, task repository, tests.

- Add conversation-scoped pause and stop endpoints.
- Use cooperative cancellation with in-process events plus durable task state.
- Pause preserves checkpoint and files; Stop ends current run without deleting chat/history.
- Publish typed `paused`/`stopped`/`task`/`done` events.
- Tests with fakes: active task only, wrong conversation rejected, terminal task safe, no live model calls.

### Commit 6 — Chat frontend Pause/Stop and stale-stream guard

Files: `ChatWorkspace.tsx`, `agentSlice.ts`, chat API client, tests.

- Add explicit Pause and Stop controls in the chat composer/thread.
- Abort local SSE immediately and call the backend pause/stop endpoint.
- Mark the task paused/stopped optimistically.
- Ignore late SSE events from the stopped run.
- Keep composer open after pause/stop.
- Tests: immediate UI state, backend called once, stale frames ignored, chat remains usable.

### Commit 7 — Full live step/query/page/ETA streaming

Files: backend thought/event mapping, `agentSlice.ts`, `ChatWorkspace.tsx`, tests.

- Map agent activity to typed SSE events:
  - `step`,
  - `search_query`,
  - `search_result`,
  - `source`,
  - `artifact`,
  - `eta`,
  - `task`.
- Show exact search queries and web pages in the chat timeline.
- Show deterministic ETA and progress.
- Narrate actions: researching, planning, generating, exporting.
- Persist only allowed `thought_type="thought"`; keep node/status in `metadata_json`.
- Tests cover typed events and replay; no network calls.

---

## Phase 3 — Chat artifacts and separate preview

### Commit 8 — PDF and preview delivery inside chat

Files: orchestrator/final chat task, SSE schema, chat API client, chat UI, tests.

- On completed analysis/report task, emit artifact metadata:
  - report id/version,
  - preview URL,
  - PDF URL,
  - generated_at,
  - ETag.
- Render an artifact card directly in the chat thread:
  - “Open preview”
  - “Download PDF”
- Store artifact metadata in message/task state so it survives reload.
- Tests: artifact event, replay, download action, failed artifact does not break chat.

### Commit 9 — Separate Report Preview section

Files: `ChatWorkspace.tsx`, reports route/presentation components, tests.

- Remove the right-side preview section from the chat layout.
- Add a dedicated Report Preview section/surface opened from the chat artifact card.
- Keep chat usable while preview is open.
- No Chat/Dashboards/Reports nav inside blog.
- Tests: preview opens from artifact, chat remains available, no right-side preview remains.

### Commit 10 — API stability and error normalization

Files: chat API client, error parser, health/CORS checks, tests.

- Eliminate user-facing `Workspace unavailable`, `INTERNAL_ERROR`, and accidental `NETWORK_ERROR` for recoverable states.
- Add clear browser-origin/mixed-content hints only where relevant.
- Use `make run-stable` and `make check-local-api` as verification.
- Tests: timeout, 401, 5xx, mixed-content hint, retry-safe behavior.

---

## Phase 4 — Blog pause/resume

### Commit 11 — Blog backend pause state

Files: task repository, schemas, blog API, tests.

- Add durable `paused` task status.
- Add pause endpoint that sets the in-process event and persists checkpoint.
- Do not publish `done`, do not mark document failed, do not add messages.
- Keep paused tasks out of stale-task recovery but visible in active state.
- Tests: pause endpoint, ownership, no artifact mutation.

### Commit 12 — Blog worker pause checkpoint

Files: `orchestration.py`, `graph.py`, cancellation helpers, tests.

- On `BlogCancelled`, call `_pause_task()` instead of `_cancel_task()`.
- Persist graph state and completed steps.
- Add cancellation checks around long research/image loops.
- Tests: pause from router, research, writing, image generation; no live calls.

### Commit 13 — Blog resume endpoint and checkpoint replay

Files: blog API, orchestration, tests.

- Add Resume endpoint for paused tasks.
- Clear cancel event/lease, set task pending, replay from checkpoint.
- Never resume another user’s or another session’s task.
- Tests: resume from checkpoint, stale event ignored, wrong session rejected.

### Commit 14 — Blog typed stop UI

Files: `BlogComposer.tsx`, `BlogWorkspace.tsx`, `BlogThread.tsx`, tests.

- Keep composer enabled while generating.
- Treat trimmed, case-insensitive `stop` + Enter as pause command.
- Stop command is not sent as a brief and is not added as a message.
- Show Pause while running and Resume when paused.
- Preserve message thread, task card, document, images, and preview.
- Tests: typed stop, button pause, resume, no deletions.

---

## Phase 5 — Blog content, sources, images, PDF

### Commit 15 — Merge integrity

Files: `backend/app/blog/nodes/merge.py`, tests.

- Validate LLM merge result:
  - H1 present,
  - all planned H2 headings present in order,
  - body word count close to reduce output,
  - citation markers preserved.
- Use deterministic merge when validation fails.
- Emit warning when fallback is used.
- Tests with fake models: body dropped, headings reordered, citations preserved.

### Commit 16 — Enforce article sequence

Files: `backend/app/blog/nodes/finalize.py`, tests.

- Enforce:
  `# Topic` → `## Table of Contents` → body sections → `## References`.
- Build TOC from planned body headings only.
- Do not mark document ready if body sections are missing.
- Tests for valid, partial, and empty drafts.

### Commit 17 — Checkpoint content durability

Files: `orchestration.py`, tests.

- Persist content-bearing graph keys in the blog checkpoint: router decision,
  research bundle, source urls, plan, section tasks, worker drafts, worker
  errors, repair sections, and generated image metadata.
- Keep identity, brief, message, owner, project, and document ownership sourced
  from the task row; a checkpoint must never spoof them.
- Verify a pause after writing restores the section drafts and that a
  deterministic merge can rebuild the body from that restored checkpoint.

### Commit 18 — Strict article template

Files: `article_template.py`, `finalize.py`, prompts, tests.

- Render the finished article deterministically in the required order:
  H1 topic, metadata, Introduction, Table of Contents, numbered main sections
  with the generated article body and key points, Practical Tips and
  Recommendations, Conclusion, FAQ, Final Thoughts, Article Information, SEO
  Information, and References.
- TOC entries come from the rendered body headings only; images and citations
  stay with the section that uses them.
- Align planner, worker, and merge prompts with the template, but enforce the
  layout in code so model drift cannot drop subtopics.
- Keep incomplete drafts non-ready with `ARTICLE_SEQUENCE_INCOMPLETE`.

### Commit 19 — Source-to-info citation mapping

Files: `finalize.py`, `pdf.py`, tests.

- Collect citations from section drafts.
- Render only sources actually cited in the article.
- Convert `[s1]` into a link to its matching reference entry.
- Populate `used_in_sections` per source.
- PDF preserves the same citation/reference structure.
- Tests with fake research and section drafts.

### Commit 20 — Image size normalization and inline planning

Files: `schemas.py`, `orchestrator.py`, `nodes/images.py`, tests.

- Normalize:
  - `16:9` → `1344x768`
  - `9:16` → `768x1344`
  - `1:1` → `1024x1024`
  - unknown → `1024x1024`
- Change default image policy to cover + inline when images are enabled.
- Require inline images to reference real planned sections.
- Never place images in TOC or References.
- Tests with fake image clients.

### Commit 21 — Image provider hardening

Files: `tools/images.py`, tests.

- Keep `IMAGE_MODEL=euri-image-fast` and provider lock.
- Retry only invalid-size errors with safe default size.
- Emit stable warning codes such as `IMAGE_INVALID_SIZE`.
- Never print provider text or secrets.
- Tests: success, invalid size, retry success, persistent failure.

### Commit 22 — PDF export reliability

Files: `frontend/src/lib/api/blog.ts`, backend PDF endpoint, tests.

- Delay `URL.revokeObjectURL()` until after download starts.
- Wrap cached PDF media read so stale cache falls back to fresh render.
- Keep `Content-Disposition` filename.
- Tests: object URL lifetime, stale cache fallback, valid PDF bytes.

### Commit 23 — Preview TOC cleanup

Files: `blog-preview-model.ts`, tests.

- Exclude `Table of Contents`, `References`, and source headings from the frontend TOC.
- Keep heading ids aligned with rendered headings.
- Tests with representative markdown.

---

## Final verification

1. Backend: Ruff, pytest, migration checks.
2. Frontend: ESLint, Prettier, TypeScript, Jest, Next build.
3. Restart with `make run-stable`; run `make check-local-api`.
4. Browser QA:
   - create/delete/switch chats instantly,
   - type while task runs,
   - pause/stop/resume,
   - artifact opens preview and downloads PDF,
   - generated blog has full body sections,
   - images appear in subtopics,
   - citations link to correct sources,
   - PDF exports.
5. Regenerate the existing broken article as a new version; do not delete old history.
6. Run `scripts/blog_acceptance.py` only after explicit live-run approval.
