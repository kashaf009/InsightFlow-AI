# Blog performance and stress testing

`scripts/blog_stress.py` is a local, network-free harness for the blog agent. It
drives the real LangGraph and the real FastAPI `/state` endpoint with the
existing fake providers, in-memory SQLite, and a temp cache. It reads no
credentials and makes no external calls, so it is safe to run in CI or on a
laptop.

## Run it

From the repository root (the script puts `backend/` on `sys.path`):

```bash
# Full graph, 8 concurrent runs, 6 sections, 120 ms per simulated provider call.
cd backend
.venv/bin/python ../scripts/blog_stress.py graph \
  --runs 8 --concurrency 4 --sections 6 --workers 4 --latency-ms 120 --research

# Owner-scoped state reads with 12 document versions.
.venv/bin/python ../scripts/blog_stress.py api \
  --requests 120 --concurrency 8 --versions 12

# Browser-visible chat path: narration, exact queries, source pages, and Stop.
.venv/bin/python ../scripts/blog_stress.py live \
  --runs 8 --stop-runs 4 --latency-ms 120
```

`--latency-ms` emulates one provider round trip. It is applied to every
structured LLM call, Tavily query, and image render, so the resulting wall-clock
numbers reflect graph/API overhead and real parallelism rather than a vendor's
speed. `--research` adds the web-research branch; `--workers` and
`--image-concurrency` control the two existing `Send`/thread fan-outs.

The `graph` report prints p50/p95 wall clock, throughput, article word count,
and the first trace event for each node — the last of these makes sequential
tails visible. The `api` report prints p50/p95 latency and the average number of
`SELECT` statements per request. The `live` report times the path the chat UI
actually waits on: `POST /messages` to accepted response, then `POST` to the
first SSE frame, first narration, first exact search query, and first web page.
A separate run opens the stream, sends `POST .../cancel`, and times the path to
the terminal frame. The fake worker publishes the same typed events the real
graph persists (`thought`, `search_query`, `source`), so the harness exercises
SSE replay and live event naming as the browser sees them. It keeps the real
sync FastAPI endpoint, task scheduler, cancellation registry, SSE subscription,
and SQLite database. Every stream starts only after the POST response, matching
the browser.

## Baseline after optimization

Measured on the same machine with the commands above (`live`: 8 sends, 4 stops):

| Path | Before | After |
| --- | --- | --- |
| `GET .../blog/sessions/{id}/state`, 12 versions | p50 73 ms, 30 SELECTs/request | p50 33 ms, 8 SELECTs/request |
| Full graph, research, 6 sections, 120 ms latency | p50 1302 ms, 4.35 runs/s | p50 1171 ms, 4.65 runs/s |
| Browser send path, 120 ms fake worker | POST failed with `500 INTERNAL_ERROR`; no SSE frame | POST accepted p50 10 ms, first narration p50 140 ms |
| Live chat narration, 120 ms fake worker | Not measurable (no streamed narration) | First narration p50 140 ms, first exact query p50 140 ms, first source page p50 140 ms |
| Stop control, 120 ms fake worker | Not available | Cancel request to terminal frame p50 8 ms |

With `--latency-ms 0`, a full six-section research run completes in about
26 ms, so framework overhead is not the bottleneck: production latency is
dominated by provider round trips. The `live` path with a zero-delay fake worker
is about 8 ms from send to narration, query, and source, and about 10 ms from
Stop to the terminal frame. This shows that the earlier `/state` wait and the
sync-endpoint scheduling crash were the user-visible delays, not graph setup.

The typed narration frames all share the same first-frame cost because the fake
worker publishes them back-to-back once the stream is subscribed. In production
the first query still arrives after the router and provider round trips, while
the exact page follows Tavily's response. The UI therefore shows the optimistic
user message, queued task, progress, and ETA before SSE; each streamed event is
an incremental update, not the first visible feedback. Router and planner fast
paths skip model calls for unambiguous briefs, removing up to two provider round
trips from that first-narration path.

## Changes made

- **Batched document counts.** `/state` previously called
  `list_for_blog` twice per document version to compute `source_count` and
  `image_count`. `BlogDocumentRepository.resource_counts` now fetches both in
  two grouped queries for all versions at once. Counts are still exact and
  owner scoping is unchanged.
- **Parallel post-quality editors.** SEO metadata and the image plan both read
  only the settled merged draft. They now run in one LangGraph superstep and
  join before `image_prompts`, removing one sequential LLM round trip. Repair
  stays exclusive: it regenerates sections and re-enters merge, so editors must
  not see a stale draft.
- **Typed live narration.** Research nodes persist query, result, source, and
  step phases on `agent_thoughts`; SSE replays the same event names it streams
  live, so a reconnect does not lose a query or a page the user already saw.
- **Cooperative stop.** `POST .../cancel` sets a task-scoped event that running
  graph nodes check, marks the task cancelled, and publishes the terminal frame
  without waiting for the current provider call to finish.
- **Router and planner fast paths.** Explicit research/no-research wording and
  short default direct briefs skip structured model calls, removing round trips
  before the first useful line appears in the chat.

These paths are covered by unit tests (`test_blog_api.py`, `test_blog_graph.py`,
`test_blog_router.py`, `test_blog_map_reduce.py`) and the full fake graph suite.

## Interpreting live results

The harness cannot measure Euri or Tavily latency. For the live environment,
reuse the same structure with real providers: record per-node timings from the
activity trace for one generation and one revision, and compare the number of
sequential editor round trips. If a provider call fails and falls back to a
deterministic result, check the trace for `*_unavailable` warnings — a fallback
is fast but changes output quality, so it should not be mistaken for an
optimization.
