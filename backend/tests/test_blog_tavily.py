"""Unit tests for the bounded Tavily research client.

A fake client stands in for the Tavily SDK, so nothing here touches the network.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from app.blog.cache import HOUR_SECONDS, BlogCache
from app.blog.tools.tavily import (
    DEFAULT_MAX_WORKERS,
    TavilyQueryEvent,
    TavilyResult,
    TavilySearchClient,
    TavilySearchError,
    build_tavily_client,
    normalize_results,
)
from app.config.settings import Settings
from tavily.errors import InvalidAPIKeyError


class FakeSession:
    """Records a close call made through the SDK client."""

    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeTavilyClient:
    """Small stand-in for ``tavily.TavilyClient``."""

    def __init__(self, handler: Callable[[str, dict[str, Any]], Any]) -> None:
        self._handler = handler
        self.calls: list[dict[str, Any]] = []
        self.session = FakeSession()

    def search(self, query: str, **kwargs: Any) -> Any:
        self.calls.append({"query": query, **kwargs})
        return self._handler(query, kwargs)


def _payload(*items: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return {"results": list(items)}


def _client(
    handler: Callable[[str, dict[str, Any]], Any],
    *,
    cache: BlogCache | None = None,
    retries: int = 1,
) -> tuple[TavilySearchClient, FakeTavilyClient]:
    fake = FakeTavilyClient(handler)
    return (
        TavilySearchClient(
            "test-key",
            client=fake,
            cache=cache,
            retries=retries,
        ),
        fake,
    )


def test_normalize_results_filters_and_deduplicates() -> None:
    results = normalize_results(
        _payload(
            {
                "title": "",
                "url": "https://Example.com/a/",
                "content": "first",
                "score": 1.7,
                "published_date": "2026-01-01",
            },
            {"url": "https://example.com/a", "content": "duplicate", "score": 0.2},
            {"title": "Bad scheme", "url": "ftp://example.com/a", "content": "x"},
            {"title": "Bad URL", "url": "https://", "content": "x"},
            {
                "title": "Raw",
                "url": "https://b.example/x",
                "raw_content": "raw body",
                "score": "high",
                "published_at": "2026-01-02",
            },
            "not a result",
        )
    )

    assert [result.url for result in results] == [
        "https://Example.com/a/",
        "https://b.example/x",
    ]
    assert results[0].title == "Example.com"
    assert results[0].content == "first"
    assert results[0].score == 1.0
    assert results[0].published_date == "2026-01-01"
    assert results[1].title == "Raw"
    assert results[1].content == "raw body"
    assert results[1].score == 0.0
    assert results[1].published_date == "2026-01-02"


def test_normalize_results_rejects_non_payloads() -> None:
    assert normalize_results(None) == []
    assert normalize_results({"results": "nope"}) == []
    assert normalize_results({"results": []}) == []


def test_missing_key_is_unavailable_and_search_fails_safely(tmp_path: Path) -> None:
    client = TavilySearchClient(None)
    assert client.available is False
    assert "TAVILY_API_KEY" in str(pytest.raises(TavilySearchError, client.search, "topic").value)

    settings = Settings(_env_file=None, tavily_api_key=None)
    built = build_tavily_client(settings, cache=BlogCache(tmp_path))
    assert built.available is False


def test_blank_query_returns_empty_without_calling_tavily(tmp_path: Path) -> None:
    client, fake = _client(
        lambda query, kwargs: _payload({"url": "https://a.example/x"}),
        cache=BlogCache(tmp_path),
    )

    assert client.search("   ") == []
    assert fake.calls == []


def test_search_normalizes_and_persists_a_json_safe_cache_entry(tmp_path: Path) -> None:
    payload = _payload(
        {
            "title": "Source",
            "url": "https://source.example/a",
            "content": "body",
            "score": 0.8,
            "published_date": "2026-02-01",
        }
    )
    client, fake = _client(lambda query, kwargs: payload, cache=BlogCache(tmp_path))

    first = client.search("  AI   analytics ")
    second = client.search("AI analytics")

    assert (
        first
        == second
        == [
            TavilyResult(
                title="Source",
                url="https://source.example/a",
                content="body",
                score=0.8,
                published_date="2026-02-01",
            )
        ]
    )
    assert len(fake.calls) == 1
    assert fake.calls[0]["query"] == "AI analytics"
    assert fake.calls[0]["include_images"] is False

    files = list(tmp_path.glob("*/*.json"))
    assert len(files) == 1
    entry = json.loads(files[0].read_text(encoding="utf-8"))
    assert entry["namespace"] == "tavily"
    assert entry["payload"]["results"][0]["url"] == "https://source.example/a"
    assert entry["expires_at"] - entry["created_at"] == 24 * HOUR_SECONDS

    reloaded, fresh_fake = _client(
        lambda query, kwargs: pytest.fail("cache hit should not call Tavily"),
        cache=BlogCache(tmp_path),
    )
    assert reloaded.search("AI analytics") == first
    assert fresh_fake.calls == []


def test_transient_failure_retries_once(tmp_path: Path) -> None:
    calls = {"count": 0}

    def handler(query: str, kwargs: dict[str, Any]) -> Any:
        calls["count"] += 1
        if calls["count"] == 1:
            raise TimeoutError("slow")
        return _payload({"url": "https://ok.example/a", "content": "ok"})

    client, _ = _client(handler, cache=BlogCache(tmp_path), retries=1)

    assert [result.url for result in client.search("retry")] == ["https://ok.example/a"]
    assert calls["count"] == 2


def test_transient_failure_exhausts_retries_with_a_safe_message(tmp_path: Path) -> None:
    calls = {"count": 0}

    def handler(query: str, kwargs: dict[str, Any]) -> Any:
        calls["count"] += 1
        raise TimeoutError("socket detail token=secret")

    client, _ = _client(handler, cache=BlogCache(tmp_path), retries=1)

    with pytest.raises(TavilySearchError) as raised:
        client.search("failing")
    assert str(raised.value) == "Web research could not be completed."
    assert "secret" not in str(raised.value)
    assert calls["count"] == 2


def test_permanent_failure_is_not_retried_and_hides_details(tmp_path: Path) -> None:
    calls = {"count": 0}

    def handler(query: str, kwargs: dict[str, Any]) -> Any:
        calls["count"] += 1
        raise InvalidAPIKeyError("bad key sk-live-secret")

    client, _ = _client(handler, cache=BlogCache(tmp_path), retries=2)

    with pytest.raises(TavilySearchError) as raised:
        client.search("rejected")
    assert "rejected" in str(raised.value)
    assert "sk-live-secret" not in str(raised.value)
    assert calls["count"] == 1


def test_search_many_deduplicates_queries_and_urls(tmp_path: Path) -> None:
    def handler(query: str, kwargs: dict[str, Any]) -> Any:
        slug = query.lower().replace(" ", "-")
        return _payload(
            {"url": f"https://{slug}.example/a", "content": query, "score": 0.2},
            {"url": "https://shared.example/x", "content": "shared", "score": 0.9},
        )

    client, fake = _client(handler, cache=BlogCache(tmp_path))
    results = client.search_many(["Alpha", "alpha", "Beta", "  gamma  ", ""])

    assert sorted(call["query"] for call in fake.calls) == ["Alpha", "Beta", "gamma"]
    assert [result.url for result in results] == [
        "https://shared.example/x",
        "https://alpha.example/a",
        "https://beta.example/a",
        "https://gamma.example/a",
    ]


def test_search_many_bounds_concurrency(tmp_path: Path) -> None:
    state = {"active": 0, "peak": 0}
    lock = threading.Lock()

    def handler(query: str, kwargs: dict[str, Any]) -> Any:
        with lock:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
        time.sleep(0.02)
        with lock:
            state["active"] -= 1
        return _payload({"url": f"https://{query}.example/a", "content": query})

    client, fake = _client(handler, cache=BlogCache(tmp_path))
    queries = [f"query-{index}" for index in range(8)]
    results = client.search_many(queries)

    assert len(fake.calls) == 8
    assert len(results) == 8
    assert 1 < state["peak"] <= DEFAULT_MAX_WORKERS


def test_search_many_stream_emits_starts_before_results() -> None:
    release_slow = threading.Event()

    def handler(query: str, kwargs: dict[str, Any]) -> Any:
        if query == "slow":
            release_slow.wait(timeout=2)
        return _payload({"url": f"https://{query}.example/a", "content": query})

    client, _fake = _client(handler)
    events: list[TavilyQueryEvent] = []
    for event in client.search_many_stream(["slow", "fast"]):
        events.append(event)
        if event.query == "fast" and event.status == "completed":
            release_slow.set()

    assert [(event.query, event.status) for event in events[:2]] == [
        ("slow", "started"),
        ("fast", "started"),
    ]
    assert events[2].query == "fast"
    assert events[2].status == "completed"
    assert events[-1].query == "slow"
    assert events[-1].status == "completed"


def test_build_tavily_client_uses_settings_and_shares_the_cache(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        tavily_api_key="test-key",
        tavily_search_depth="basic",
        tavily_max_results=5,
        tavily_timeout_seconds=12,
    )
    cache = BlogCache(tmp_path)
    fake = FakeTavilyClient(
        lambda query, kwargs: _payload({"url": "https://settings.example/a", "content": "x"})
    )
    client = build_tavily_client(settings, cache=cache, client=fake)

    assert client.available is True
    assert client.search_depth == "basic"
    assert client.max_results == 5
    assert client.timeout_seconds == 12
    assert client.retries == 1

    client.search("cached")
    client.search("cached")
    assert len(fake.calls) == 1


def test_close_closes_the_underlying_session() -> None:
    client, fake = _client(lambda query, kwargs: _payload())

    client.close()

    assert fake.session.closed is True
