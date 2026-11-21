"""Unit tests for the blog two-layer cache.

Every test uses a temporary directory and a fake clock, so nothing touches the
network or the developer's real cache.
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from app.blog.cache import (
    HOUR_SECONDS,
    BlogCache,
    canonical_json,
    get_blog_cache,
    make_cache_key,
    reset_blog_cache,
)
from app.config.settings import Settings


class FakeClock:
    """A controllable monotonic clock for TTL tests."""

    def __init__(self, now: float = 1_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _entry_path(cache: BlogCache, kind: str, payload: Any) -> Path:
    key = make_cache_key(kind, payload)
    return cache.root / key[:2] / f"{key}.json"


def _files(cache: BlogCache) -> list[Path]:
    return sorted(cache.root.glob("*/*.json"))


def test_canonical_json_and_key_are_order_independent() -> None:
    first = {"topic": "AI", "brief": {"tone": "formal", "keywords": ["a", "b"]}}
    second = {"brief": {"keywords": ["a", "b"], "tone": "formal"}, "topic": "AI"}

    assert canonical_json(first) == canonical_json(second)
    assert make_cache_key("plan", first) == make_cache_key("plan", second)
    assert make_cache_key("plan", first) != make_cache_key("draft", first)

    key = make_cache_key("plan", first)
    assert len(key) == 64
    assert all(character in "0123456789abcdef" for character in key)


def test_lru_hit_respects_ttl(tmp_path: Path) -> None:
    clock = FakeClock()
    cache = BlogCache(tmp_path, clock=clock)
    payload = {"topic": "freshness"}

    cache.set("plan", payload, {"outline": ["one"]}, ttl_seconds=10)
    assert cache.get("plan", payload) == {"outline": ["one"]}

    clock.now += 11
    assert cache.get("plan", payload) is None
    assert not _entry_path(cache, "plan", payload).exists()


def test_cached_none_is_not_treated_as_a_miss(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path)
    calls: list[int] = []

    def producer() -> None:
        calls.append(1)
        return None

    assert cache.get_or_set("draft", {"id": "s1"}, producer) is None
    assert cache.get_or_set("draft", {"id": "s1"}, producer) is None
    assert calls == [1]
    assert cache.get("draft", {"id": "s1"}) is None


def test_get_or_set_force_refresh_bypasses_the_cache(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path)
    values = iter(["first", "second"])

    assert cache.get_or_set("plan", {"topic": "refresh"}, lambda: next(values)) == "first"
    assert cache.get_or_set("plan", {"topic": "refresh"}, lambda: next(values)) == "first"
    assert (
        cache.get_or_set("plan", {"topic": "refresh"}, lambda: next(values), force_refresh=True)
        == "second"
    )
    assert cache.get("plan", {"topic": "refresh"}) == "second"


def test_namespaced_invalidation_leaves_other_entries_alone(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path)
    cache.set("plan", {"topic": "a"}, {"outline": "a"}, namespace="blog:a")
    cache.set("final", {"topic": "b"}, {"document": "b"}, namespace="blog:b")

    assert cache.invalidate("blog:a") == 1
    assert cache.get("plan", {"topic": "a"}) is None
    assert cache.get("final", {"topic": "b"}) == {"document": "b"}
    assert cache.invalidate("blog:a") == 0


def test_corrupted_and_incomplete_entries_are_dropped(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path)
    payload = {"topic": "broken"}
    path = _entry_path(cache, "plan", payload)
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")

    assert cache.get("plan", payload) is None
    assert not path.exists()

    path.write_text(json.dumps({"expires_at": 9_999.0}), encoding="utf-8")
    assert cache.get("plan", payload) is None
    assert not path.exists()

    path.write_text(
        json.dumps({"payload": {"outline": []}, "expires_at": "tomorrow"}),
        encoding="utf-8",
    )
    assert cache.get("plan", payload) is None
    assert not path.exists()


def test_expired_file_is_deleted(tmp_path: Path) -> None:
    clock = FakeClock()
    cache = BlogCache(tmp_path, clock=clock)
    payload = {"topic": "expire"}
    cache.set("research", payload, {"results": []}, ttl_seconds=5)
    path = _entry_path(cache, "research", payload)
    assert path.exists()

    clock.now += 6
    assert cache.get("research", payload) is None
    assert not path.exists()


def test_oversized_or_unserializable_value_removes_stale_entry(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path, max_entry_bytes=200)
    payload = {"topic": "stale"}
    cache.set("plan", payload, {"outline": ["small"]})
    assert cache.get("plan", payload) == {"outline": ["small"]}

    cache.set("plan", payload, {"blob": "x" * 500})
    assert cache.get("plan", payload) is None
    assert not _entry_path(cache, "plan", payload).exists()

    cache.set("plan", payload, {"outline": ["small"]})
    cache.set("plan", payload, {"unsupported": object()})
    assert cache.get("plan", payload) is None
    assert not _entry_path(cache, "plan", payload).exists()


def test_entry_cap_prunes_the_oldest_files(tmp_path: Path) -> None:
    clock = FakeClock()
    cache = BlogCache(tmp_path, max_entries=3, clock=clock)
    payloads = [{"topic": f"topic-{index}"} for index in range(5)]

    for payload in payloads:
        cache.set("final", payload, {"document": payload["topic"]}, ttl_seconds=60)
        clock.now += 1

    files = _files(cache)
    assert len(files) == 3

    reloaded = BlogCache(tmp_path, max_entries=3, clock=clock)
    assert reloaded.get("final", payloads[0]) is None
    assert reloaded.get("final", payloads[1]) is None
    assert reloaded.get("final", payloads[4]) == {"document": "topic-4"}


def test_prune_removes_expired_and_corrupt_files_on_startup(tmp_path: Path) -> None:
    clock = FakeClock()
    cache = BlogCache(tmp_path, max_entries=10, clock=clock)
    fresh = {"topic": "fresh"}
    stale = {"topic": "stale"}
    cache.set("final", fresh, {"ok": True}, ttl_seconds=60)
    cache.set("final", stale, {"old": True}, ttl_seconds=10)

    stale_path = _entry_path(cache, "final", stale)
    expired = json.loads(stale_path.read_text(encoding="utf-8"))
    expired["expires_at"] = clock.now - 1
    stale_path.write_text(json.dumps(expired), encoding="utf-8")

    corrupt = cache.root / "ff" / "corrupt.json"
    corrupt.parent.mkdir(parents=True, exist_ok=True)
    corrupt.write_text("not json", encoding="utf-8")

    reloaded = BlogCache(tmp_path, max_entries=10, clock=clock)
    assert reloaded.prune() == 2
    assert len(_files(reloaded)) == 1
    assert reloaded.get("final", fresh) == {"ok": True}
    assert reloaded.get("final", stale) is None


def test_lru_eviction_falls_back_to_the_file(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path, lru_size=1)
    first = {"topic": "first"}
    second = {"topic": "second"}

    cache.set("plan", first, {"outline": "first"})
    cache.set("plan", second, {"outline": "second"})
    assert cache.get("plan", first) == {"outline": "first"}


def test_concurrent_writes_never_leave_partial_json(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path, max_entry_bytes=1_000_000)
    start = threading.Event()
    values = [{"document": f"value-{index}-" + "x" * 2_000} for index in range(16)]

    def write(value: dict[str, str]) -> None:
        start.wait(timeout=5)
        cache.set("final", {"topic": "shared"}, value, ttl_seconds=60, namespace="blog:one")
        cache.set("final", {"topic": value["document"][:20]}, value, ttl_seconds=60)

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(write, value) for value in values]
        start.set()
        for future in futures:
            future.result(timeout=10)

    files = _files(cache)
    assert files
    seen: list[str] = []
    for path in files:
        entry = json.loads(path.read_text(encoding="utf-8"))
        assert entry["key"] == path.stem
        assert isinstance(entry["payload"], dict)
        seen.append(entry["payload"]["document"])
    assert len(seen) == len(files)


def test_concurrent_get_or_set_runs_the_producer_once(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path)
    start = threading.Event()
    calls: list[int] = []
    calls_lock = threading.Lock()

    def producer() -> dict[str, int]:
        with calls_lock:
            calls.append(1)
        time.sleep(0.05)
        return {"value": 1}

    def run() -> dict[str, int]:
        start.wait(timeout=5)
        return cache.get_or_set("plan", {"topic": "single-flight"}, producer)

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(run) for _ in range(8)]
        start.set()
        results = [future.result(timeout=10) for future in futures]

    assert results == [{"value": 1}] * 8
    assert len(calls) == 1


def test_get_blog_cache_uses_settings_root_and_default_ttl(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        blog_cache_dir=str(tmp_path),
        blog_cache_ttl_hours=2,
    )
    reset_blog_cache()
    try:
        cache = get_blog_cache(settings)
        assert get_blog_cache(settings) is cache
        assert cache.root == tmp_path

        cache.set("unknown-kind", {"topic": "settings"}, {"ok": True})
        entry = json.loads(_entry_path(cache, "unknown-kind", {"topic": "settings"}).read_text())
        assert entry["expires_at"] - entry["created_at"] == 2 * HOUR_SECONDS

        cache.set("tavily", {"query": "settings"}, {"results": []})
        entry = json.loads(_entry_path(cache, "tavily", {"query": "settings"}).read_text())
        assert entry["expires_at"] - entry["created_at"] == 24 * HOUR_SECONDS
    finally:
        reset_blog_cache()


def test_clear_removes_all_files_and_reports_a_count(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path)
    cache.set("plan", {"topic": "a"}, {"outline": "a"})
    cache.set("plan", {"topic": "b"}, {"outline": "b"})

    assert cache.clear() == 2
    assert _files(cache) == []
