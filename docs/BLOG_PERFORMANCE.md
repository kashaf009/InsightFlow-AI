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

# Browser-visible send latency: POST, then the first streamed thought.
.venv/bin/python ../scripts/blog_stress.py live --runs 8 --latency-ms 120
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
actually waits on: `POST /messages` to accepted response, `POST` to the first SSE
frame, and `POST` to the first thought the thread can render. It replaces the
graph worker with a fake that persists and publishes one thought, but keeps the
real sync FastAPI endpoint, task scheduler, SSE replay/subscription, and SQLite
database. It also starts the stream only after the POST response, matching the
browser.

## Baseline after optimization

Measured on the same machine with the commands above:

| Path | Before | After |
| --- | --- | --- |
| `GET .../blog/sessions/{id}/state`, 12 versions | p50 73 ms, 30 SELECTs/request | p50 33 ms, 8 SELECTs/request |
| Full graph, research, 6 sections, 120 ms latency | p50 1302 ms, 4.35 runs/s | p50 1171 ms, 4.65 runs/s |
| Browser send path, 120 ms fake worker | POST failed with `500 INTERNAL_ERROR`; no SSE frame | POST accepted p50 12 ms, first thought p50 142 ms |

With `--latency-ms 0`, a full six-section research run completes in about
26 ms, so framework overhead is not the bottleneck: production latency is
dominated by provider round trips. The `live` path with a zero-delay fake worker
is about 8 ms from send to first thought, showing that the earlier `/state` wait
and the sync-endpoint scheduling crash were the user-visible delays, not graph
setup.

In production the thought arrives after the first provider round trip, so the
UI must show the optimistic user message and queued task before SSE; the first
thought is an incremental update, not the first visible feedback.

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

Both changes are covered by unit tests (`test_blog_api.py`,
`test_blog_graph.py`) and the full fake graph suite.

## Interpreting live results

The harness cannot measure Euri or Tavily latency. For the live environment,
reuse the same structure with real providers: record per-node timings from the
activity trace for one generation and one revision, and compare the number of
sequential editor round trips. If a provider call fails and falls back to a
deterministic result, check the trace for `*_unavailable` warnings — a fallback
is fast but changes output quality, so it should not be mistaken for an
optimization.
