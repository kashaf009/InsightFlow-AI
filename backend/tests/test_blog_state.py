"""Tests for the blog graph state contract and node runtime."""

from __future__ import annotations

import json
from typing import Any

from app.blog.nodes import BlogRuntime, NullTraceSink, Thought
from app.blog.state import BlogGraphState
from app.config.settings import Settings
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send


class RecordingSink:
    """Collects trace lines so tests can assert what a node emitted."""

    def __init__(self) -> None:
        self.thoughts: list[Thought] = []

    def emit(self, thought: Thought) -> None:
        self.thoughts.append(thought)


def _append_first(state: BlogGraphState) -> dict[str, Any]:
    return {"worker_outputs": [{"section_id": "intro"}], "warnings": ["first warning"]}


def _append_second(state: BlogGraphState) -> dict[str, Any]:
    return {"worker_outputs": [{"section_id": "body"}], "warnings": ["second warning"]}


def test_list_channels_accumulate_across_nodes() -> None:
    builder = StateGraph(BlogGraphState)
    builder.add_node("first", _append_first)
    builder.add_node("second", _append_second)
    builder.add_edge(START, "first")
    builder.add_edge("first", "second")
    builder.add_edge("second", END)

    result = builder.compile().invoke({"worker_outputs": [], "warnings": []})

    assert result["worker_outputs"] == [
        {"section_id": "intro"},
        {"section_id": "body"},
    ]
    assert result["warnings"] == ["first warning", "second warning"]


def test_zero_argument_reducer_channels_start_empty() -> None:
    builder = StateGraph(BlogGraphState)
    builder.add_node("first", _append_first)
    builder.add_edge(START, "first")
    builder.add_edge("first", END)

    result = builder.compile().invoke({})

    assert result["worker_outputs"] == [{"section_id": "intro"}]
    assert result["warnings"] == ["first warning"]


def test_send_fan_out_merges_worker_outputs_and_keeps_shared_state() -> None:
    def fan_out(state: BlogGraphState) -> list[Send]:
        return [Send("worker", {"task": {"section_id": f"section-{index}"}}) for index in range(3)]

    def worker(state: BlogGraphState) -> dict[str, Any]:
        task = state.get("task") or {}
        return {"worker_outputs": [task]}

    builder = StateGraph(BlogGraphState)
    builder.add_node("worker", worker)
    builder.add_conditional_edges(START, fan_out, ["worker"])
    builder.add_edge("worker", END)

    result = builder.compile().invoke(
        {"worker_outputs": [], "brief": {"topic": "Analytics"}, "section_tasks": []}
    )

    section_ids = sorted(output["section_id"] for output in result["worker_outputs"])
    assert section_ids == ["section-0", "section-1", "section-2"]
    assert result["brief"] == {"topic": "Analytics"}


def test_a_filled_state_is_json_serializable() -> None:
    state: BlogGraphState = {
        "task_id": "task-1",
        "conversation_id": "conversation-1",
        "project_id": "project-1",
        "owner_id": "owner-1",
        "document_id": None,
        "version": 2,
        "brief": {"topic": "Analytics governance", "target_word_count": 1200},
        "user_message": "Write about analytics governance",
        "short_term": {"summary": "Earlier discussion"},
        "relevant_memories": [{"content": "Prefers short paragraphs"}],
        "force_refresh": False,
        "router": {"mode": "research", "reason": "Needs current sources"},
        "mode": "research",
        "route_reason": "Needs current sources",
        "research": {"sources": [{"id": "s1", "url": "https://example.com"}]},
        "source_urls": ["https://example.com"],
        "plan": {"title": "A plan", "sections": []},
        "section_tasks": [{"order": 0}],
        "task": None,
        "worker_outputs": [{"section_id": "intro", "markdown": "Hello"}],
        "worker_errors": [{"section_id": "body", "error": "timeout"}],
        "merged": {"title": "Draft", "markdown": "# Draft"},
        "quality": {"passed": True, "score": 0.9},
        "repair_sections": [],
        "repair_count": 0,
        "seo": {"slug": "draft"},
        "image_plan": {"required": False, "images": []},
        "images": [{"spec_id": "cover", "status": "ready"}],
        "final": {"title": "Draft", "markdown": "# Draft"},
        "warnings": ["image_generation_failed"],
        "progress": {"percent": 80, "step": "finalize"},
    }

    encoded = json.dumps(state)
    decoded = json.loads(encoded)

    assert decoded["worker_outputs"] == [{"section_id": "intro", "markdown": "Hello"}]
    assert decoded["warnings"] == ["image_generation_failed"]


def test_thought_payload_is_json_safe_and_independent_of_its_metadata() -> None:
    metadata: dict[str, Any] = {"sources": 3, "mode": "research"}
    thought = Thought(
        node="research",
        status="completed",
        message="Ranked 3 sources",
        metadata=metadata,
    )

    payload = thought.as_dict()
    payload["metadata"]["sources"] = 99

    assert thought.metadata["sources"] == 3
    assert json.loads(json.dumps(payload))["metadata"] == {"sources": 99, "mode": "research"}
    assert payload["node"] == "research"
    assert payload["status"] == "completed"


def test_null_trace_sink_accepts_thoughts() -> None:
    sink = NullTraceSink()

    assert sink.emit(Thought(node="router", status="running", message="Routing")) is None


def test_runtime_defaults_to_a_null_sink_and_optional_adapters() -> None:
    runtime = BlogRuntime(settings=Settings(_env_file=None), model=object())

    assert isinstance(runtime.trace, NullTraceSink)
    assert runtime.tavily is None
    assert runtime.image_provider is None
    assert runtime.cache is None
    assert runtime.storage is None


def test_runtime_accepts_an_injected_trace_sink() -> None:
    sink = RecordingSink()
    runtime = BlogRuntime(settings=Settings(_env_file=None), model=object(), trace=sink)

    runtime.trace.emit(Thought(node="router", status="completed", message="Direct mode"))

    assert [thought.message for thought in sink.thoughts] == ["Direct mode"]
