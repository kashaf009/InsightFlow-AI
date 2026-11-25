"""Tests for the blog research node.

Every test uses a fake model, fake Tavily client, and temporary cache, so no
test touches the network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.blog.cache import BlogCache
from app.blog.nodes import BlogRuntime, Thought
from app.blog.nodes.research import (
    RESEARCH_UNAVAILABLE,
    SEARCH_QUERY_PHASE,
    SEARCH_RESULT_PHASE,
    SOURCE_FOUND_PHASE,
    build_research_node,
    canonical_url,
    rank_sources,
)
from app.blog.schemas import KeyFact, QueryPlan
from app.blog.tools.tavily import TavilyQueryEvent, TavilyResult, TavilySearchError
from app.config.settings import Settings


class FakeRunnable:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome

    def invoke(self, messages: Any) -> Any:
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class FakeModel:
    """Structured-output model keyed by schema name."""

    model_name = "fake-research"

    def __init__(self, outcomes: dict[str, Any] | None = None, *, fail: bool = False) -> None:
        self.outcomes = outcomes or {}
        self.fail = fail
        self.structured_calls: list[str] = []
        self.plain_calls = 0

    def with_structured_output(
        self,
        schema: type[Any],
        *,
        method: str,
        include_raw: bool,
    ) -> FakeRunnable:
        self.structured_calls.append(schema.__name__)
        if self.fail:
            return FakeRunnable(RuntimeError("offline"))
        outcome = self.outcomes.get(schema.__name__, RuntimeError("no outcome"))
        return FakeRunnable(outcome)

    def invoke(self, messages: Any) -> Any:
        self.plain_calls += 1
        raise RuntimeError("offline")


class FakeTavily:
    def __init__(
        self,
        results: list[TavilyResult] | None = None,
        *,
        error: Exception | None = None,
        available: bool = True,
    ) -> None:
        self.results = results or []
        self.error = error
        self.available = available
        self.calls: list[list[str]] = []

    def search_many(self, queries: Any) -> list[TavilyResult]:
        self.calls.append(list(queries))
        if self.error is not None:
            raise self.error
        return self.results

    def search_many_stream(self, queries: Any) -> Any:
        cleaned = list(queries)
        self.calls.append(cleaned)
        for query in cleaned:
            yield TavilyQueryEvent(query=query, status="started")
        if self.error is not None:
            raise self.error
        yield TavilyQueryEvent(
            query=cleaned[0] if cleaned else "",
            status="completed",
            results=tuple(self.results),
        )


class RecordingSink:
    def __init__(self) -> None:
        self.thoughts: list[Thought] = []

    def emit(self, thought: Thought) -> None:
        self.thoughts.append(thought)


def _brief(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "topic": "Data governance for analytics teams",
        "audience": "data leaders",
        "tone": "analytical",
        "target_word_count": 1200,
        "research_mode": "always",
    }
    values.update(overrides)
    return values


def _state(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "brief": _brief(),
        "mode": "research",
        "router": {"mode": "research", "recency_required": True},
        "force_refresh": False,
    }
    values.update(overrides)
    return values


def _runtime(
    model: FakeModel,
    tavily: FakeTavily | None,
    *,
    cache: BlogCache | None = None,
    settings: Settings | None = None,
) -> tuple[BlogRuntime, RecordingSink]:
    sink = RecordingSink()
    runtime = BlogRuntime(
        settings=settings or Settings(_env_file=None),
        model=model,
        trace=sink,
        tavily=tavily,
        cache=cache,
    )
    return runtime, sink


def _queries(*queries: str) -> QueryPlan:
    return QueryPlan(queries=list(queries), intent="benchmarks", recency_required=True)


def _results() -> list[TavilyResult]:
    return [
        TavilyResult(
            title="Analytics governance benchmarks",
            url="https://hbr.org/2026/01/governance-benchmarks?utm_source=newsletter",
            content="A survey of data leaders describing governance adoption trends. " * 4,
            score=0.9,
            published_date="2026-01-15",
        ),
        TavilyResult(
            title="Governance operating models",
            url="https://mckinsey.com/capabilities/governance",
            content="Operating model patterns for analytics teams. " * 3,
            score=0.7,
            published_date="2025-06-01",
        ),
        TavilyResult(
            title="Generic blog",
            url="https://example.com/generic",
            content="short",
            score=0.1,
        ),
        TavilyResult(
            title="Duplicate result",
            url="https://hbr.org/2026/01/governance-benchmarks",
            content="Duplicate copy with a lower score. " * 2,
            score=0.4,
        ),
        TavilyResult(
            title="Internal host",
            url="http://localhost:8000/secret",
            content="Should never become a citation.",
            score=1.0,
        ),
        TavilyResult(
            title="Non-http scheme",
            url="javascript:alert(1)",
            content="Should never become a citation.",
            score=1.0,
        ),
    ]


def test_research_mode_builds_a_ranked_bundle_with_stable_ids() -> None:
    model = FakeModel(
        {
            "QueryPlan": _queries(
                "data governance benchmarks",
                "analytics governance operating models",
                "data governance statistics 2026",
            )
        }
    )
    tavily = FakeTavily(_results())
    runtime, sink = _runtime(model, tavily)

    result = build_research_node(runtime)(_state())

    bundle = result["research"]
    assert [source["id"] for source in bundle["sources"]] == ["s1", "s2", "s3"]
    assert bundle["sources"][0]["url"] == "https://hbr.org/2026/01/governance-benchmarks"
    assert bundle["sources"][0]["domain"] == "hbr.org"
    assert bundle["sources"][0]["credibility"] == "high"
    assert all("localhost" not in source["url"] for source in bundle["sources"])
    assert result["source_urls"] == [source["url"] for source in bundle["sources"]]
    assert result["warnings"] == []
    assert tavily.calls == [
        [
            "data governance benchmarks",
            "analytics governance operating models",
            "data governance statistics 2026",
        ]
    ]
    assert model.structured_calls[:1] == ["QueryPlan"]

    statuses = [thought.status for thought in sink.thoughts]
    assert statuses[0] == "running"
    assert statuses.count("completed") >= 3
    assert any("Ranked 3 sources" in thought.message for thought in sink.thoughts)


def test_research_streams_queries_and_pages_as_thoughts() -> None:
    model = FakeModel({"QueryPlan": _queries("governance benchmarks")})
    tavily = FakeTavily(_results())
    runtime, sink = _runtime(model, tavily)

    build_research_node(runtime)(_state())

    phases = [thought.metadata.get("phase") for thought in sink.thoughts]
    assert SEARCH_QUERY_PHASE in phases
    assert SEARCH_RESULT_PHASE in phases
    assert SOURCE_FOUND_PHASE in phases
    query_start = next(
        thought for thought in sink.thoughts if thought.metadata.get("phase") == SEARCH_QUERY_PHASE
    )
    assert "governance benchmarks" in query_start.message
    source = next(
        thought for thought in sink.thoughts if thought.metadata.get("phase") == SOURCE_FOUND_PHASE
    )
    assert source.metadata["domain"] == "hbr.org"
    assert "utm_source" not in source.metadata["url"]
    assert all(
        "localhost" not in str(thought.metadata.get("url", ""))
        and "javascript:" not in str(thought.metadata.get("url", ""))
        for thought in sink.thoughts
    )


def test_extraction_filters_facts_with_unknown_source_ids() -> None:
    model = FakeModel(
        {
            "QueryPlan": _queries("data governance benchmarks"),
            "_Extraction": {
                "summary": "Governance adoption is rising, led by regulated industries.",
                "key_facts": [
                    {"statement": "Adoption rose in 2025.", "source_ids": ["s1", "s9"]},
                    {"statement": "Invented claim.", "source_ids": ["s9"]},
                    {"statement": "Operating models vary.", "source_ids": []},
                ],
                "gaps": ["No cost data.", " "],
            },
        }
    )
    runtime, _ = _runtime(model, FakeTavily(_results()))

    result = build_research_node(runtime)(_state())

    bundle = result["research"]
    assert bundle["summary"].startswith("Governance adoption is rising")
    assert len(bundle["key_facts"]) == 1
    assert bundle["key_facts"][0]["source_ids"] == ["s1"]
    assert bundle["gaps"] == ["No cost data."]


def test_extraction_failure_falls_back_to_snippets_without_warning() -> None:
    class QueryOnlyModel(FakeModel):
        def with_structured_output(self, schema: type[Any], **kwargs: Any) -> FakeRunnable:
            self.structured_calls.append(schema.__name__)
            if schema.__name__ == "QueryPlan":
                return FakeRunnable(_queries("data governance benchmarks"))
            return FakeRunnable(RuntimeError("offline"))

    model = QueryOnlyModel()
    runtime, sink = _runtime(model, FakeTavily(_results()))

    result = build_research_node(runtime)(_state())

    bundle = result["research"]
    assert bundle["key_facts"] == []
    assert "Analytics governance benchmarks" in bundle["summary"]
    assert result["warnings"] == []
    assert any(
        thought.status == "warning" and thought.metadata.get("code") == "extraction_unavailable"
        for thought in sink.thoughts
    )


def test_query_plan_failure_uses_fallback_queries_and_keeps_research() -> None:
    model = FakeModel(fail=True)
    tavily = FakeTavily(_results())
    runtime, sink = _runtime(model, tavily, settings=Settings(_env_file=None, tavily_max_queries=3))

    result = build_research_node(runtime)(_state())

    assert result["research"] is not None
    assert result["warnings"] == []
    assert len(tavily.calls[0]) == 3
    assert tavily.calls[0][0] == "Data governance for analytics teams"
    assert any(
        thought.metadata.get("code") == "query_plan_unavailable" for thought in sink.thoughts
    )


def test_query_count_is_bounded_by_settings() -> None:
    model = FakeModel(
        {
            "QueryPlan": _queries("one", "two", "three", "four", "five", "six", "seven"),
            "_Extraction": {"summary": "Summary.", "key_facts": [], "gaps": []},
        }
    )
    tavily = FakeTavily(_results())
    runtime, _ = _runtime(model, tavily, settings=Settings(_env_file=None, tavily_max_queries=2))

    build_research_node(runtime)(_state())

    assert tavily.calls == [["one", "two"]]


def test_missing_tavily_degrades_to_direct_with_a_warning() -> None:
    model = FakeModel({"QueryPlan": _queries("anything")})
    runtime, sink = _runtime(model, None)

    result = build_research_node(runtime)(_state())

    assert result["mode"] == "direct"
    assert result["research"] is None
    assert result["source_urls"] == []
    assert result["warnings"] == [RESEARCH_UNAVAILABLE]
    assert "not configured" in result["route_reason"]
    assert model.structured_calls == []
    assert any(thought.status == "warning" for thought in sink.thoughts)


def test_empty_results_degrade_to_direct() -> None:
    model = FakeModel({"QueryPlan": _queries("anything")})
    runtime, _ = _runtime(model, FakeTavily([]))

    result = build_research_node(runtime)(_state())

    assert result["mode"] == "direct"
    assert result["warnings"] == [RESEARCH_UNAVAILABLE]
    assert "no usable sources" in result["route_reason"]


def test_all_search_failures_degrade_to_direct() -> None:
    model = FakeModel({"QueryPlan": _queries("anything")})
    runtime, _ = _runtime(model, FakeTavily(error=TavilySearchError("down")))

    result = build_research_node(runtime)(_state())

    assert result["mode"] == "direct"
    assert result["warnings"] == [RESEARCH_UNAVAILABLE]
    assert "could not be completed" in result["route_reason"]


def test_direct_mode_skips_queries_and_search() -> None:
    model = FakeModel()
    tavily = FakeTavily(_results())
    runtime, sink = _runtime(model, tavily)

    result = build_research_node(runtime)(_state(mode="direct"))

    assert result == {"research": None, "source_urls": [], "warnings": []}
    assert tavily.calls == []
    assert model.structured_calls == []
    assert [thought.message for thought in sink.thoughts] == ["Direct mode: skipped web research."]


def test_cached_bundle_skips_tavily_and_the_extraction_pass(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path)
    model = FakeModel(
        {
            "QueryPlan": _queries("data governance benchmarks"),
            "_Extraction": {
                "summary": "Governance adoption is rising.",
                "key_facts": [{"statement": "Adoption rose.", "source_ids": ["s1"]}],
                "gaps": [],
            },
        }
    )
    first = FakeTavily(_results())
    runtime, _ = _runtime(model, first, cache=cache)

    first_result = build_research_node(runtime)(_state())

    second = FakeTavily(error=TavilySearchError("must not be called"))
    cached_model = FakeModel({"QueryPlan": _queries("data governance benchmarks")})
    cached_runtime, sink = _runtime(cached_model, second, cache=cache)

    second_result = build_research_node(cached_runtime)(_state())

    assert second.calls == []
    assert cached_model.structured_calls == ["QueryPlan"]
    assert second_result["research"] == first_result["research"]
    assert any(thought.metadata.get("cached") is True for thought in sink.thoughts)


def test_force_refresh_bypasses_the_cached_bundle(tmp_path: Path) -> None:
    cache = BlogCache(tmp_path)
    model = FakeModel({"QueryPlan": _queries("data governance benchmarks")})
    runtime, _ = _runtime(model, FakeTavily(_results()), cache=cache)
    build_research_node(runtime)(_state())

    refreshed = FakeTavily(_results())
    refreshed_runtime, _ = _runtime(model, refreshed, cache=cache)
    build_research_node(refreshed_runtime)(_state(force_refresh=True))

    assert refreshed.calls


def test_research_patch_is_json_safe() -> None:
    model = FakeModel({"QueryPlan": _queries("data governance benchmarks")})
    runtime, _ = _runtime(model, FakeTavily(_results()))

    result = build_research_node(runtime)(_state())

    decoded = json.loads(json.dumps(result))
    assert decoded["research"]["sources"][0]["id"] == "s1"


def test_rank_sources_orders_by_score_and_caps_the_count() -> None:
    sources = rank_sources(_results(), max_sources=2)

    assert [source.id for source in sources] == ["s1", "s2"]
    assert sources[0].score >= sources[1].score
    assert sources[0].title == "Analytics governance benchmarks"


def test_canonical_url_strips_tracking_and_rejects_private_hosts() -> None:
    assert (
        canonical_url("https://Example.com/path/?utm_source=x&b=2&a=1#section")
        == "https://example.com/path?a=1&b=2"
    )
    assert canonical_url("http://127.0.0.1:8000/admin") is None
    assert canonical_url("http://192.168.1.10/report") is None
    assert canonical_url("https://service.internal/report") is None
    assert canonical_url("ftp://example.com/file") is None
    assert canonical_url("https://user:pass@example.com/") is None


def test_key_facts_remain_typed_records_after_validation() -> None:
    fact = KeyFact(statement="A claim.", source_ids=["s1"], confidence="high")

    assert fact.source_ids == ["s1"]
