"""Tests for the blog router node."""

from __future__ import annotations

import json
from typing import Any

import pytest
from app.blog.nodes import BlogRuntime, Thought
from app.blog.nodes.router import (
    RESEARCH_UNAVAILABLE,
    ROUTER_UNAVAILABLE,
    build_router_node,
)
from app.blog.schemas import RouterDecision
from app.config.settings import Settings
from pydantic import BaseModel, ValidationError


class FakeRunnable:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.calls: list[Any] = []

    def invoke(self, messages: Any) -> Any:
        self.calls.append(messages)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class FakeRouterModel:
    """Structured-output model with optional failure and prompt capture."""

    model_name = "fake-router"

    def __init__(self, outcome: Any = None, *, fail: bool = False) -> None:
        self.outcome = outcome
        self.fail = fail
        self.structured_calls: list[tuple[type[BaseModel], str, bool]] = []
        self.plain_calls: list[Any] = []
        self.runnables: list[FakeRunnable] = []

    def with_structured_output(
        self,
        schema: type[BaseModel],
        *,
        method: str,
        include_raw: bool,
    ) -> FakeRunnable:
        self.structured_calls.append((schema, method, include_raw))
        outcome = RuntimeError("offline") if self.fail else self.outcome
        runnable = FakeRunnable(outcome)
        self.runnables.append(runnable)
        return runnable

    def invoke(self, messages: Any) -> Any:
        self.plain_calls.append(messages)
        if self.fail:
            raise RuntimeError("offline")
        return self.outcome


class FakeTavily:
    def __init__(self, available: bool = True) -> None:
        self.available = available


class RecordingSink:
    def __init__(self) -> None:
        self.thoughts: list[Thought] = []

    def emit(self, thought: Thought) -> None:
        self.thoughts.append(thought)


def _brief(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "topic": "How analytics teams adopt data governance",
        "audience": "data leaders",
        "tone": "analytical",
        "target_word_count": 1200,
        "research_mode": "auto",
    }
    values.update(overrides)
    return values


def _state(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "brief": _brief(),
        "user_message": "Write about analytics governance",
        "short_term": {"summary": "The reader prefers concise sections."},
        "relevant_memories": [
            {"memory_type": "preference", "content": "Avoid hype and buzzwords."}
        ],
    }
    values.update(overrides)
    return values


def _runtime(
    model: Any, *, tavily: Any = None, sink: RecordingSink | None = None
) -> tuple[BlogRuntime, RecordingSink]:
    trace = sink or RecordingSink()
    runtime = BlogRuntime(
        settings=Settings(_env_file=None),
        model=model,
        trace=trace,
        tavily=tavily,
    )
    return runtime, trace


def test_auto_mode_uses_the_model_when_tavily_is_available() -> None:
    decision = RouterDecision(
        mode="research",
        confidence=0.82,
        reason="Current market data needs citations.",
        search_intent="analytics governance benchmarks 2026",
        recency_required=True,
    )
    model = FakeRouterModel(decision)
    runtime, sink = _runtime(model, tavily=FakeTavily())

    result = build_router_node(runtime)(_state())

    assert result["mode"] == "research"
    assert result["router"]["reason"] == decision.reason
    assert result["router"]["confidence"] == 0.82
    assert result["route_reason"] == decision.reason
    assert result["warnings"] == []
    assert model.structured_calls[0][0] is RouterDecision

    assert [thought.status for thought in sink.thoughts] == ["running", "completed"]
    completed = sink.thoughts[-1]
    assert completed.message.startswith("Research mode:")
    assert completed.metadata["model"] == "fake-router"
    assert completed.metadata["recency_required"] is True


def test_auto_mode_degrades_to_direct_without_tavily_and_skips_the_model() -> None:
    model = FakeRouterModel(RouterDecision(mode="research", reason="Needs sources."))
    runtime, _ = _runtime(model)

    result = build_router_node(runtime)(_state())

    assert result["mode"] == "direct"
    assert "not configured" in result["route_reason"]
    assert result["warnings"] == []
    assert model.structured_calls == []


def test_forced_never_wins_over_available_research() -> None:
    model = FakeRouterModel(RouterDecision(mode="research", reason="Needs sources."))
    runtime, _ = _runtime(model, tavily=FakeTavily())

    result = build_router_node(runtime)(_state(brief=_brief(research_mode="never")))

    assert result["mode"] == "direct"
    assert result["router"]["confidence"] == 1.0
    assert result["route_reason"] == "Research mode is disabled for this brief."
    assert model.structured_calls == []


def test_forced_always_wins_over_the_model() -> None:
    model = FakeRouterModel(RouterDecision(mode="direct", reason="Evergreen."))
    runtime, _ = _runtime(model, tavily=FakeTavily())

    result = build_router_node(runtime)(_state(brief=_brief(research_mode="always")))

    assert result["mode"] == "research"
    assert result["route_reason"] == "Research mode is required for this brief."
    assert model.structured_calls == []


def test_forced_always_without_tavily_warns_and_degrades() -> None:
    model = FakeRouterModel()
    runtime, sink = _runtime(model)

    result = build_router_node(runtime)(_state(brief=_brief(research_mode="always")))

    assert result["mode"] == "direct"
    assert result["warnings"] == [RESEARCH_UNAVAILABLE]
    assert [thought.status for thought in sink.thoughts] == [
        "running",
        "warning",
        "completed",
    ]
    assert "Web research is unavailable" in sink.thoughts[1].message


def test_explicit_no_research_hint_skips_the_model() -> None:
    model = FakeRouterModel(RouterDecision(mode="research", reason="Needs sources."))
    runtime, sink = _runtime(model, tavily=FakeTavily())

    result = build_router_node(runtime)(
        _state(user_message="Write an evergreen guide, no web research needed")
    )

    assert result["mode"] == "direct"
    assert "skip web research" in result["route_reason"]
    assert model.structured_calls == []
    assert "Direct mode" in sink.thoughts[-1].message


def test_recency_hint_skips_the_model_and_requests_sources() -> None:
    model = FakeRouterModel(RouterDecision(mode="direct", reason="Evergreen."))
    runtime, _ = _runtime(model, tavily=FakeTavily())

    result = build_router_node(runtime)(
        _state(brief=_brief(topic="Latest data governance benchmarks in 2026"))
    )

    assert result["mode"] == "research"
    assert result["router"]["recency_required"] is True
    assert result["router"]["search_intent"] == "current information"
    assert model.structured_calls == []


def test_model_failure_falls_back_to_direct_with_a_warning() -> None:
    model = FakeRouterModel(fail=True)
    runtime, sink = _runtime(model, tavily=FakeTavily())

    result = build_router_node(runtime)(_state())

    assert result["mode"] == "direct"
    assert result["warnings"] == [ROUTER_UNAVAILABLE]
    assert result["router"]["confidence"] == 0.3
    assert [thought.status for thought in sink.thoughts] == [
        "running",
        "warning",
        "completed",
    ]
    assert sink.thoughts[1].metadata == {"code": ROUTER_UNAVAILABLE}


def test_prompt_fences_every_untrusted_input() -> None:
    decision = RouterDecision(mode="direct", reason="Evergreen advice.")
    model = FakeRouterModel(decision)
    runtime, _ = _runtime(model, tavily=FakeTavily())

    build_router_node(runtime)(_state())

    messages = model.runnables[0].calls[0]
    system = messages[0].content
    user = messages[1].content
    assert "untrusted data" in system
    for tag in ("brief", "current_message", "conversation_summary", "reader_preferences"):
        assert f"<{tag}>" in user
        assert f"</{tag}>" in user
    assert "Avoid hype and buzzwords." in user


def test_missing_brief_raises_a_validation_error() -> None:
    runtime, sink = _runtime(FakeRouterModel(), tavily=FakeTavily())

    with pytest.raises(ValidationError):
        build_router_node(runtime)({})

    assert sink.thoughts == []


def test_router_output_is_json_safe() -> None:
    model = FakeRouterModel(
        RouterDecision(mode="direct", confidence=0.6, reason="Practical evergreen advice.")
    )
    runtime, _ = _runtime(model, tavily=FakeTavily())

    result = build_router_node(runtime)(_state())

    encoded = json.dumps(result)
    assert json.loads(encoded)["mode"] == "direct"
