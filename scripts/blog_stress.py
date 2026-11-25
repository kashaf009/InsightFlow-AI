#!/usr/bin/env python3
"""Local stress and latency harness for the blog agent.

Everything is faked: models return canned structured objects, Tavily returns
fixed results, images are in-memory PNGs, and databases are SQLite. A
configurable artificial delay emulates provider round trips, so wall-clock
numbers reflect graph/API overhead and parallelism rather than a live vendor.

This is a measurement tool, not a unit test. It never reads credentials and
never makes a network call.

Examples::

    cd backend
    uv run --locked --offline python ../scripts/blog_stress.py graph --runs 12
    uv run --locked --offline python ../scripts/blog_stress.py api --versions 12
"""

from __future__ import annotations

import argparse
import math
import re
import statistics
import sys
import tempfile
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "tests")]

import jwt  # noqa: E402
from app.api.endpoints import blog as blog_module  # noqa: E402
from app.blog import orchestration  # noqa: E402
from app.blog.cache import BlogCache  # noqa: E402
from app.blog.cancellation import event_for  # noqa: E402
from app.blog.graph import build_blog_graph  # noqa: E402
from app.config.settings import Settings, get_settings  # noqa: E402
from app.core.limiter import limiter  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.models import BlogImage, BlogSource, Conversation, Project  # noqa: E402
from app.db.repositories.agent_thoughts import AgentThoughtRepository  # noqa: E402
from app.db.repositories.blog import BlogDocumentRepository  # noqa: E402
from app.db.session import get_db_session  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.events import event_bus  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from blog_fixtures import (  # noqa: E402
    OWNER,
    FakeChatModel,
    FakeImageProvider,
    FakeTavily,
    RecordingSink,
    in_memory_session,
    initial_state,
    make_brief,
    make_model,
    make_plan,
    make_runtime,
    make_sources,
    seed_blog_document,
)

TEST_SECRET = "blog-stress-test-secret-that-is-long-enough"
TEST_PROJECT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def summarize(label: str, values: list[float], unit: str = "ms") -> str:
    return (
        f"{label}: p50 {percentile(values, 0.50):.0f} {unit} | "
        f"p95 {percentile(values, 0.95):.0f} {unit} | "
        f"min {min(values):.0f} {unit} | max {max(values):.0f} {unit}"
    )


class DelayedRunnable:
    """Wrap a canned runnable with a provider-like delay."""

    def __init__(self, inner: Any, delay_ms: int) -> None:
        self.inner = inner
        self.delay_ms = delay_ms

    def invoke(self, messages: Any) -> Any:
        if self.delay_ms:
            time.sleep(self.delay_ms / 1000)
        return self.inner.invoke(messages)


class DelayedModel(FakeChatModel):
    """Fake chat model whose structured calls take a fixed wall-clock delay."""

    def __init__(self, outcomes: dict[str, Any], delay_ms: int) -> None:
        super().__init__(outcomes)
        self.delay_ms = delay_ms

    def with_structured_output(
        self, schema: type[Any], *, method: str, include_raw: bool
    ) -> DelayedRunnable:
        inner = super().with_structured_output(schema, method=method, include_raw=include_raw)
        return DelayedRunnable(inner, self.delay_ms)

    def invoke(self, messages: Any) -> Any:
        if self.delay_ms:
            time.sleep(self.delay_ms / 1000)
        return super().invoke(messages)


class DelayedTavily(FakeTavily):
    """Fake search whose queries run concurrently, as the real client does."""

    def __init__(self, delay_ms: int) -> None:
        super().__init__()
        self.delay_ms = delay_ms

    def search(self, query: str) -> list[Any]:
        if self.delay_ms:
            time.sleep(self.delay_ms / 1000)
        return super().search(query)

    def search_many(self, queries: Iterable[str]) -> list[Any]:
        unique = list(dict.fromkeys(query.strip() for query in queries if query.strip()))
        if not unique:
            return []
        workers = min(4, len(unique))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            batches = list(pool.map(self.search, unique))
        seen: set[str] = set()
        merged: list[Any] = []
        for batch in batches:
            for result in batch:
                if result.url in seen:
                    continue
                seen.add(result.url)
                merged.append(result)
        return sorted(merged, key=lambda item: item.score, reverse=True)


class DelayedImageProvider(FakeImageProvider):
    """Fake image provider with a provider-like render delay."""

    def __init__(self, delay_ms: int) -> None:
        super().__init__()
        self.delay_ms = delay_ms

    def generate(self, spec: Any, *, size: str | None = None) -> Any:
        if self.delay_ms:
            time.sleep(self.delay_ms / 1000)
        return super().generate(spec, size=size)


class TimingSink(RecordingSink):
    """Recording sink that stamps trace events for a stage timeline."""

    def __init__(self) -> None:
        super().__init__()
        self.events: list[tuple[float, str, str]] = []

    def emit(self, thought: Any) -> None:
        super().emit(thought)
        self.events.append((time.perf_counter(), thought.node, thought.status))


def build_plan(sections: int, target_words: int) -> dict[str, Any]:
    plan = make_plan(target_word_count=target_words)
    per_section = max(60, round(target_words / max(sections, 1)))
    plan["sections"] = [
        {
            "id": f"section-{index}",
            "heading": f"Section {index}",
            "purpose": f"Cover point {index} in the article.",
            "target_words": per_section,
            "key_points": [f"Point {index}", "Practical context"],
        }
        for index in range(1, sections + 1)
    ]
    return plan


def _unique_body(section_id: str, words: int) -> str:
    """Deterministic but distinct section text so merge does not dedupe it away."""

    sentence = f"{section_id} establishes a practical example for revenue teams."
    repeats = max(2, math.ceil(words / len(sentence.split())))
    return " ".join([sentence] * repeats)


def run_graph_once(args: argparse.Namespace, cache: BlogCache, index: int) -> dict[str, Any]:
    mode = "research" if args.research else "direct"
    target = 900 if args.sections >= 6 else 600
    plan = build_plan(args.sections, target)
    outcomes = make_model(plan, mode=mode).outcomes
    section_words = max(60, round(target / max(args.sections, 1)))

    def section_draft(messages: Any) -> dict[str, Any]:
        text = "\n".join(str(getattr(item, "content", "")) for item in messages)
        match = re.search(r'"section_id"\s*:\s*"([^"]+)"', text)
        section_id = match.group(1) if match else "unknown"
        return {
            "section_id": section_id,
            "heading": section_id.replace("-", " ").title(),
            "markdown": f"## {section_id}\n\n{_unique_body(section_id, section_words)}\n",
            "citations": [],
        }

    def merge_result(_messages: Any) -> dict[str, Any]:
        body = "\n\n".join(
            f"## {section['heading']}\n\n{_unique_body(section['id'], section_words)}"
            for section in plan["sections"]
        )
        return {"markdown": f"# {plan['title']}\n\n{body}\n", "transition_notes": []}

    outcomes["SectionDraft"] = section_draft
    outcomes["MergeResult"] = merge_result
    review = {
        "passed": True,
        "score": 0.9,
        "issues": [],
        "required_revisions": [],
    }
    outcomes["QualityReview"] = review
    outcomes["SeoMetadata"] = {
        "slug": plan["slug"],
        "meta_title": plan["title"],
        "meta_description": "A practical overview for revenue leaders.",
        "keywords": ["data quality", "revenue operations"],
    }
    outcomes["RefinedImageSet"] = {
        "images": [
            {
                "id": image["id"],
                "prompt": image["prompt"],
                "alt_text": image["alt_text"],
                "caption": image["caption"],
            }
            for image in outcomes["ImagePlan"]["images"]
        ]
    }
    model = DelayedModel(outcomes, args.latency_ms)
    sink = TimingSink()
    runtime = make_runtime(
        model,
        sink,
        tavily=DelayedTavily(args.latency_ms),
        image_provider=DelayedImageProvider(args.latency_ms),
        storage=_FakeStorage(),
        cache=cache,
        blog_max_workers=args.workers,
        blog_image_concurrency=args.image_concurrency,
        blog_image_max_per_blog=2,
        blog_default_word_count=target,
        blog_max_word_count=target,
    )
    with in_memory_session() as (session, project_id):
        state = initial_state(
            project_id=project_id,
            brief=make_brief(
                target_word_count=target,
                research_mode="always" if args.research else "never",
                image_mode="always",
            ),
            mode=mode,
        )
        seed_blog_document(session, project_id, state)
        started = time.perf_counter()
        result = build_blog_graph(runtime).invoke(state)
        elapsed = (time.perf_counter() - started) * 1000
    final = result.get("final")
    if not isinstance(final, dict) or not final.get("word_count"):
        raise RuntimeError(f"run {index} produced no final article")
    firsts: dict[str, float] = {}
    for stamp, node, _status in sink.events:
        firsts.setdefault(node, (stamp - started) * 1000)
    return {"elapsed": elapsed, "words": int(final["word_count"]), "firsts": firsts}


class _FakeStorage:
    """Minimal private-media adapter for benchmark runs."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.objects[key] = (content, content_type)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


def stress_graph(args: argparse.Namespace) -> None:
    with tempfile.TemporaryDirectory(prefix="blog-stress-cache-") as cache_dir:
        cache = BlogCache(cache_dir)
        rows: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            futures = [
                pool.submit(run_graph_once, args, cache, index) for index in range(1, args.runs + 1)
            ]
            for future in as_completed(futures):
                rows.append(future.result())

    timings = [row["elapsed"] for row in rows]
    print(
        f"Graph stress: {args.runs} runs, concurrency {args.concurrency}, "
        f"sections {args.sections}, workers {args.workers}, "
        f"latency {args.latency_ms} ms, research={args.research}"
    )
    print("  " + summarize("wall clock", timings))
    print(f"  throughput: {args.runs / (max(timings) / 1000):.2f} runs/s (slowest run)")
    print(f"  words per article: {statistics.mean(row['words'] for row in rows):.0f}")
    names = sorted({name for row in rows for name in row["firsts"]})
    if names:
        print("  first trace event by node (median ms):")
        for name in names:
            values = [row["firsts"][name] for row in rows if name in row["firsts"]]
            print(f"    {name:<18} {statistics.median(values):>8.0f}")


_SELECT_TOTAL = {"count": 0}
_COUNT_LOCK = threading.Lock()
_BENCH_ENGINE: Any | None = None


def _auth_header(user_id: UUID = OWNER) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time.time()) + 3600},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def _api_client(versions: int) -> tuple[Any, str]:
    global _BENCH_ENGINE  # noqa: PLW0603 - benchmark-local engine handle
    limiter.enabled = False  # stress runs must not hit the interactive rate limit
    _clean_bench_db()
    engine = create_engine(
        "sqlite+pysqlite:///blog_stress.db",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enable_wal(dbapi_connection: Any, _record: Any) -> None:
        dbapi_connection.execute("PRAGMA journal_mode=WAL")
        dbapi_connection.execute("PRAGMA busy_timeout=5000")

    @event.listens_for(engine, "before_cursor_execute")
    def count_selects(_conn: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
        if statement.lstrip().upper().startswith("SELECT"):
            with _COUNT_LOCK:
                _SELECT_TOTAL["count"] += 1

    Base.metadata.create_all(engine)
    _BENCH_ENGINE = engine
    with Session(engine) as seed:
        seed.add(Project(id=TEST_PROJECT, owner_id=OWNER, name="Blog stress project"))
        conversation = Conversation(
            id=uuid4(),
            project_id=TEST_PROJECT,
            owner_id=OWNER,
            surface="blog",
            title="Blog stress session",
        )
        seed.add(conversation)
        brief = make_brief()
        for version in range(1, versions + 1):
            document = BlogDocumentRepository.create(
                seed,
                owner_id=OWNER,
                project_id=TEST_PROJECT,
                conversation_id=conversation.id,
                task_id=None,
                version=version,
                brief=brief,
                status="ready",
            )
            document.content_markdown = f"# Article v{version}\n\n## Section\n\nBody."
            for index, source in enumerate(make_sources()):
                seed.add(
                    BlogSource(
                        blog_id=document.id,
                        source_key=f"v{version}-s{index}",
                        url=source["url"],
                        title=source["title"],
                        domain=source["domain"],
                        snippet=source["snippet"],
                        score=source["score"],
                        credibility=source["credibility"],
                    )
                )
            for index in range(2):
                seed.add(
                    BlogImage(
                        blog_id=document.id,
                        owner_id=OWNER,
                        role="inline",
                        prompt="a test image",
                        alt_text="test",
                        status="ready",
                        storage_path=f"v{version}-{index}.png",
                    )
                )
        seed.commit()
        session_id = str(conversation.id)

    settings = Settings(
        _env_file=None,
        database_url="sqlite+pysqlite:///blog_stress.db",
        supabase_jwt_secret=TEST_SECRET,
        supabase_jwt_audience="authenticated",
        euri_api_key="stress-euri-key",
        text_model="euri-auto",
        image_model="euri-image-fast",
        rate_limit_enabled=False,
        blog_enabled=True,
    )
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: settings

    def override_db_session() -> Iterable[Session]:
        with Session(engine) as request_session:
            yield request_session

    application.dependency_overrides[get_db_session] = override_db_session
    application.dependency_overrides[blog_module._blog_media_cleanup_storage] = lambda: None
    client = TestClient(application)
    return client, session_id


def _clean_bench_db() -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(f"blog_stress.db{suffix}").unlink(missing_ok=True)


def _create_live_session(client: Any, headers: dict[str, str], index: int) -> str:
    response = client.post(
        f"/api/v1/projects/{TEST_PROJECT}/blog/sessions",
        json={"title": f"Latency run {index}"},
        headers=headers,
    )
    if response.status_code != 200:
        raise RuntimeError(f"session create failed: HTTP {response.status_code}")
    return str(response.json()["id"])


def _fake_live_worker(
    engine: Any,
    session_id: str,
    delay_ms: int,
    *,
    wait_for_cancel: bool = False,
) -> Any:
    """Publish the same narration frames the real graph emits, in order."""

    def publish_thought(
        task_id: UUID | str,
        name: str,
        content: str,
        metadata: dict[str, Any],
    ) -> None:
        with Session(engine) as session:
            thought = AgentThoughtRepository.create(
                session,
                UUID(str(task_id)),
                UUID(session_id),
                "thought",
                content,
                metadata,
            )
        event_bus.publish(
            session_id,
            {
                "type": name,
                "id": str(thought.id),
                "task_id": str(task_id),
                "thought_type": thought.thought_type,
                "content": content,
                "metadata": thought.metadata_json,
                "created_at": thought.created_at.isoformat(),
            },
        )

    def worker(task_id: UUID | str, _settings: Any, **_kwargs: Any) -> None:
        if delay_ms:
            time.sleep(delay_ms / 1000)
        # The browser starts SSE after the POST response. Wait for that
        # subscription so every frame is delivered live, like production.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with event_bus._lock:  # noqa: SLF001 - benchmark-only readiness probe
                subscribed = str(session_id) in event_bus._subscribers  # noqa: SLF001
            if subscribed:
                break
            time.sleep(0.001)

        publish_thought(
            task_id,
            "thought",
            "Choosing a research strategy",
            {"node": "router", "status": "running"},
        )
        publish_thought(
            task_id,
            "search_query",
            'Searching: "data quality benchmarks"',
            {
                "node": "research",
                "status": "running",
                "phase": "search_query",
                "query": "data quality benchmarks",
            },
        )
        publish_thought(
            task_id,
            "source",
            "Found: HBR — hbr.org",
            {
                "node": "research",
                "status": "completed",
                "phase": "source_found",
                "url": "https://hbr.org/quality",
                "domain": "hbr.org",
            },
        )
        if wait_for_cancel:
            event_for(task_id).wait(timeout=5)
        event_bus.publish(session_id, {"type": "done", "task_id": str(task_id)})

    return worker


def _send_live_brief(client: Any, session_id: str, headers: dict[str, str]) -> tuple[float, float]:
    post_started = time.perf_counter()
    response = client.post(
        f"/api/v1/projects/{TEST_PROJECT}/blog/sessions/{session_id}/messages",
        json={
            "message": "Write a guide to data quality",
            "client_request_id": f"stress-{uuid4()}",
        },
        headers=headers,
    )
    accepted_ms = (time.perf_counter() - post_started) * 1000
    if response.status_code != 200:
        raise RuntimeError(f"brief send failed: HTTP {response.status_code}")
    return post_started, accepted_ms


def _event_name(line: str) -> str | None:
    if not line.startswith("event:"):
        return None
    return line.split(":", 1)[1].strip()


def stress_live(args: argparse.Namespace) -> None:
    """Measure narration, search, source, and stop latency in the chat path."""

    client, _ = _api_client(versions=0)
    # A second TestClient avoids consuming the still-open SSE response: each
    # client owns its own portal, while both share the same app and event bus.
    cancel_client = TestClient(client.app)
    original_worker = orchestration.run_blog_task
    accepted_timings: list[float] = []
    firsts: dict[str, list[float]] = {
        "frame": [],
        "thought": [],
        "query": [],
        "source": [],
    }
    stop_timings: list[float] = []
    headers = _auth_header()
    names = {"thought": "thought", "search_query": "query", "source": "source"}

    with client:
        try:
            for index in range(1, args.runs + 1):
                session_id = _create_live_session(client, headers, index)
                orchestration.run_blog_task = _fake_live_worker(
                    _BENCH_ENGINE, session_id, args.latency_ms
                )
                post_started, accepted_ms = _send_live_brief(client, session_id, headers)
                seen: dict[str, float] = {}
                stream_path = f"/api/v1/projects/{TEST_PROJECT}/blog/sessions/{session_id}/stream"
                with client.stream("GET", stream_path, headers=headers) as stream:
                    if stream.status_code != 200:
                        raise RuntimeError(f"stream failed: HTTP {stream.status_code}")
                    for line in stream.iter_lines():
                        name = _event_name(line)
                        if name is None:
                            continue
                        now_ms = (time.perf_counter() - post_started) * 1000
                        seen.setdefault("frame", now_ms)
                        metric = names.get(name)
                        if metric:
                            seen.setdefault(metric, now_ms)
                        if name == "source":
                            break
                for metric, values in firsts.items():
                    if metric not in seen:
                        raise RuntimeError(f"run {index} produced no {metric} frame")
                    values.append(seen[metric])
                accepted_timings.append(accepted_ms)

            for index in range(1, args.stop_runs + 1):
                session_id = _create_live_session(client, headers, args.runs + index)
                orchestration.run_blog_task = _fake_live_worker(
                    _BENCH_ENGINE, session_id, args.latency_ms, wait_for_cancel=True
                )
                _post_started, _accepted_ms = _send_live_brief(client, session_id, headers)
                stream_path = f"/api/v1/projects/{TEST_PROJECT}/blog/sessions/{session_id}/stream"
                with client.stream("GET", stream_path, headers=headers) as stream:
                    lines = stream.iter_lines()
                    for line in lines:
                        if _event_name(line) == "source":
                            break
                    cancel_started = time.perf_counter()
                    response = cancel_client.post(
                        f"/api/v1/projects/{TEST_PROJECT}/blog/sessions/{session_id}/cancel",
                        headers=headers,
                    )
                    if response.status_code != 200:
                        raise RuntimeError(f"cancel failed: HTTP {response.status_code}")
                    if response.json()["status"] != "cancelled":
                        raise RuntimeError("cancel endpoint did not stop the task")
                    for line in lines:
                        if _event_name(line) in {"cancelled", "done"}:
                            stop_timings.append((time.perf_counter() - cancel_started) * 1000)
                            break
                    else:
                        raise RuntimeError(f"stop run {index} saw no terminal frame")
        finally:
            orchestration.run_blog_task = original_worker
            cancel_client.close()
            client.close()
            _clean_bench_db()

    print(
        f"Live path: {args.runs} sends, fake worker latency {args.latency_ms} ms "
        "(no network, no real graph)"
    )
    print("  " + summarize("POST to accepted", accepted_timings))
    print("  " + summarize("POST to first SSE frame", firsts["frame"]))
    print("  " + summarize("POST to first narration", firsts["thought"]))
    print("  " + summarize("POST to first search query", firsts["query"]))
    print("  " + summarize("POST to first web page", firsts["source"]))
    if stop_timings:
        print("  " + summarize("stop request to terminal frame", stop_timings))


def stress_api(args: argparse.Namespace) -> None:
    client, session_id = _api_client(args.versions)
    path = f"/api/v1/projects/{TEST_PROJECT}/blog/sessions/{session_id}/state"
    headers = _auth_header()

    def one_request(_index: int) -> float:
        started = time.perf_counter()
        response = client.get(path, headers=headers)
        elapsed = (time.perf_counter() - started) * 1000
        if response.status_code != 200:
            raise RuntimeError(f"state request failed: HTTP {response.status_code}")
        return elapsed

    timings: list[float] = []
    with _COUNT_LOCK:
        _SELECT_TOTAL["count"] = 0
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(one_request, index) for index in range(args.requests)]
        for future in as_completed(futures):
            timings.append(future.result())
    client.close()
    _clean_bench_db()

    print(
        f"API stress: {args.requests} GET /state requests, concurrency {args.concurrency}, "
        f"{args.versions} document versions"
    )
    print("  " + summarize("wall clock", timings))
    with _COUNT_LOCK:
        total_selects = _SELECT_TOTAL["count"]
    print(f"  SELECTs per request (average): {total_selects / args.requests:.1f}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)

    graph = sub.add_parser("graph", help="stress the full fake-provider LangGraph")
    graph.add_argument("--runs", type=int, default=12)
    graph.add_argument("--concurrency", type=int, default=4)
    graph.add_argument("--sections", type=int, default=6)
    graph.add_argument("--workers", type=int, default=4)
    graph.add_argument("--image-concurrency", type=int, default=2)
    graph.add_argument("--latency-ms", type=int, default=120)
    graph.add_argument("--research", action="store_true")

    api = sub.add_parser("api", help="stress owner-scoped blog state reads")
    api.add_argument("--requests", type=int, default=120)
    api.add_argument("--concurrency", type=int, default=8)
    api.add_argument("--versions", type=int, default=12)

    live = sub.add_parser("live", help="time narration, search, source, and stop frames")
    live.add_argument("--runs", type=int, default=8)
    live.add_argument("--stop-runs", type=int, default=3)
    live.add_argument("--latency-ms", type=int, default=120)

    args = parser.parse_args()
    if args.mode == "graph":
        stress_graph(args)
    elif args.mode == "live":
        stress_live(args)
    else:
        stress_api(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
