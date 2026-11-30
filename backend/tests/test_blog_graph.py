"""Full fake runs of the compiled blog LangGraph.

Every adapter is faked and persistence uses in-memory SQLite, so these tests
exercise the whole pipeline without a single live network call.
"""

from __future__ import annotations

import re
import threading
from typing import Any

import pytest
from app.blog.cancellation import BlogCancelled
from app.blog.graph import (
    REPAIR_NODE,
    build_blog_graph,
    fanout_after_plan,
    fanout_after_quality,
    route_after_image_wait,
)
from app.blog.nodes import Thought
from app.blog.nodes.dispatch import WORKER_NODE
from app.blog.nodes.finalize import FINALIZE_NOT_PERSISTED
from app.blog.nodes.images import IMAGE_GENERATION_FAILED
from app.blog.nodes.merge import MERGE_UNAVAILABLE
from app.blog.schemas import FinalBlog
from app.db.repositories.blog import (
    BlogDocumentRepository,
    BlogImageRepository,
    BlogSourceRepository,
)

from blog_fixtures import (
    FakeImageProvider,
    FakeStorage,
    FakeTavily,
    RecordingSink,
    in_memory_session,
    initial_state,
    make_brief,
    make_model,
    make_plan,
    make_runtime,
    seed_blog_document,
)

EXPECTED_NODES = {
    "router",
    WORKER_NODE,
    "dispatch",
    "orchestrator",
    "quality",
    "reduce",
    "merge",
    "seo",
}

ALL_GRAPH_NODES = EXPECTED_NODES | {
    "research",
    "repair_dispatch",
    "image_decider",
    "image_prompts",
    "image_generate",
    "image_wait",
    "image_place",
    "finalize",
}


def _final(result: dict[str, Any]) -> FinalBlog:
    assert result.get("final") is not None
    return FinalBlog.model_validate(result["final"])


def _normalize_media(markdown: str) -> str:
    """Replace random blog-media UUIDs so two runs can be compared."""

    return re.sub(r"blog-media://[0-9a-f-]{36}", "blog-media://IMAGE_ID", markdown)


def test_fanout_after_plan_starts_writing_and_images_together() -> None:
    assert fanout_after_plan({}) == ["dispatch", "image_decider"]
    assert fanout_after_plan({"plan": {"title": "Planned"}}) == ["dispatch", "image_decider"]


def test_fanout_after_quality_finishes_seo_or_repairs() -> None:
    assert fanout_after_quality({}) == ["seo"]
    assert fanout_after_quality({"repair_sections": []}) == ["seo"]
    assert fanout_after_quality({"repair_sections": ["conclusion"]}) == [REPAIR_NODE]


def test_image_wait_routes_to_placement_only_after_generation() -> None:
    assert route_after_image_wait({}) == "wait"
    assert route_after_image_wait({"images_ready": False}) == "wait"
    assert route_after_image_wait({"images_ready": True}) == "place"


def test_direct_route_completes_without_tavily() -> None:
    plan = make_plan()
    model = make_model(plan, mode="direct")
    sink = RecordingSink()
    runtime = make_runtime(
        model,
        sink,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
    )

    result = build_blog_graph(runtime).invoke(initial_state())
    final = _final(result)

    assert result["mode"] == "direct"
    # The direct route never runs the research node, so the key is absent.
    assert result.get("research") is None
    assert final.mode == "direct"
    assert final.sources == []
    for section in plan["sections"]:
        assert section["heading"] in final.markdown
    assert "Table of Contents" in final.markdown
    assert final.word_count > 0
    assert result["quality"]["passed"] is True
    assert EXPECTED_NODES <= sink.nodes
    assert FINALIZE_NOT_PERSISTED in final.warnings


def test_every_node_emits_at_least_one_thought() -> None:
    # One run that exercises research and the repair loop visits every node.
    plan = make_plan()
    sink = RecordingSink()
    state = initial_state(brief=make_brief(research_mode="always"))
    with in_memory_session() as (session, project_id):
        seed_blog_document(session, project_id, state)
        runtime = make_runtime(
            make_model(
                plan,
                mode="research",
                cite=True,
                fail_section="conclusion",
                fail_until_call=4,
            ),
            sink,
            session=session,
            tavily=FakeTavily(),
            image_provider=FakeImageProvider(),
            storage=FakeStorage(),
        )
        result = build_blog_graph(runtime).invoke(state)

    assert result["repair_count"] == 1
    assert ALL_GRAPH_NODES <= sink.nodes
    assert sink.nodes <= ALL_GRAPH_NODES


def test_images_are_planned_during_writing_and_joined_before_finalize() -> None:
    plan = make_plan()
    sink = RecordingSink()
    runtime = make_runtime(
        make_model(plan, mode="direct"),
        sink,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
    )

    result = build_blog_graph(runtime).invoke(initial_state())
    indices: dict[str, int] = {}
    for index, thought in enumerate(sink.thoughts):
        indices.setdefault(thought.node, index)

    assert indices["orchestrator"] < indices["image_decider"]
    assert indices["image_decider"] < indices["image_prompts"] < indices["image_generate"]
    assert indices["image_generate"] < indices["image_wait"] < indices["image_place"]
    assert indices["image_place"] < indices["finalize"]
    assert indices["seo"] < indices["image_wait"]
    assert result["images"]


def test_research_route_keeps_only_cited_sources_in_document() -> None:
    plan = make_plan()
    model = make_model(plan, mode="research", cite=True)
    sink = RecordingSink()
    tavily = FakeTavily()
    state = initial_state(brief=make_brief(research_mode="always"))
    with in_memory_session() as (session, project_id):
        seed_blog_document(session, project_id, state)
        runtime = make_runtime(
            model,
            sink,
            session=session,
            tavily=tavily,
            image_provider=FakeImageProvider(),
            storage=FakeStorage(),
        )
        result = build_blog_graph(runtime).invoke(state)
        final = _final(result)

        assert result["mode"] == "research"
        assert len(result["research"]["sources"]) == 3  # type: ignore[index]
        # Only the source the draft actually cites reaches the article.
        assert [source.id for source in final.sources] == ["s1"]
        assert final.sources[0].used_in_sections
        assert "## References" in final.markdown
        assert "[s1](#references)" in final.markdown
        assert "[s2]" not in final.markdown
        assert all(source.url in final.markdown for source in final.sources)
        assert tavily.calls  # web search actually ran
        document = BlogDocumentRepository.get_for_owner(
            session, _uuid(state["document_id"]), _uuid(state["owner_id"])
        )
        assert document is not None
        stored = BlogSourceRepository.list_for_blog(session, document.id)
        assert [source.source_key for source in stored] == ["s1"]
        assert stored[0].used_in_sections
        assert EXPECTED_NODES <= sink.nodes
        assert "research" in sink.nodes


def test_worker_output_order_is_deterministic_regardless_of_completion_order() -> None:
    plan = make_plan()
    model = make_model(plan, mode="direct")
    sink = RecordingSink()
    runtime = make_runtime(
        model,
        sink,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
    )

    first = _final(build_blog_graph(runtime).invoke(initial_state()))
    second = _final(build_blog_graph(runtime).invoke(initial_state()))

    headings = [section["heading"] for section in plan["sections"]]
    # Introduction and Conclusion keep their plain headings; middle subtopics
    # are numbered by the renderer.
    assert f"## {headings[0]}" in first.markdown
    assert f"## {headings[-1]}" in first.markdown
    positions = [
        first.markdown.index(f"## {index}. {heading}")
        for index, heading in enumerate(headings[1:-1], start=1)
    ]
    assert positions == sorted(positions)
    intro_index = first.markdown.index(f"## {headings[0]}")
    toc_index = first.markdown.index("## Table of Contents")
    assert intro_index < toc_index < positions[0]
    # Image ids are random UUIDs, so compare the structure with those normalized.
    assert _normalize_media(first.markdown) == _normalize_media(second.markdown)


def test_failing_worker_is_retried_then_replaced_with_a_warning() -> None:
    plan = make_plan()
    counter: dict[str, int] = {}
    model = make_model(
        plan,
        mode="direct",
        fail_section="why-it-matters",
        fail_forever=True,
        counter=counter,
    )
    sink = RecordingSink()
    runtime = make_runtime(
        model,
        sink,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
    )

    result = build_blog_graph(runtime).invoke(initial_state())
    final = _final(result)

    # At least 4 = two JSON modes x two attempts (one retry); the placeholder
    # also triggers a repair pass, so the observed count is normally 8.
    assert counter["why-it-matters"] >= 4
    assert "worker_failed" in result["warnings"]
    assert any(
        error["section_id"] == "why-it-matters" and error["code"] == "worker_failed"
        for error in result["worker_errors"]
    )
    assert "placeholder" in final.markdown.lower()
    assert any(
        thought.node == WORKER_NODE and thought.status == "warning" for thought in sink.thoughts
    )


def test_quality_repair_runs_once_and_not_twice() -> None:
    plan = make_plan()
    counter: dict[str, int] = {}
    model = make_model(
        plan,
        mode="direct",
        fail_section="why-it-matters",
        fail_until_call=4,
        counter=counter,
    )
    sink = RecordingSink()
    runtime = make_runtime(
        model,
        sink,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
    )

    result = build_blog_graph(runtime).invoke(initial_state())
    final = _final(result)

    assert result["repair_count"] == 1
    # 4 failed invocations in the first pass (2 modes x 2 attempts), then the
    # repair pass succeeds on its first mode. A second repair would exceed 5.
    assert counter["why-it-matters"] == 5
    quality_runs = [
        thought
        for thought in sink.thoughts
        if thought.node == "quality" and thought.status == "running"
    ]
    assert len(quality_runs) == 2  # initial check + one re-check after repair
    assert "repair_dispatch" in sink.nodes
    assert result["quality"]["passed"] is True
    assert "placeholder" not in final.markdown.lower()
    # The first pass failed, but the single repair resolved it, so no exhaustion.
    assert "quality_repair_exhausted" not in result["warnings"]
    assert MERGE_UNAVAILABLE in result["warnings"]


def test_image_failure_still_finalizes() -> None:
    plan = make_plan()
    model = make_model(plan, mode="direct")
    sink = RecordingSink()
    provider = FakeImageProvider(fail=True)
    runtime = make_runtime(model, sink, image_provider=provider, storage=FakeStorage())

    result = build_blog_graph(runtime).invoke(initial_state())
    final = _final(result)

    assert provider.calls
    assert IMAGE_GENERATION_FAILED in result["warnings"]
    assert final.images == []
    assert final.markdown
    assert any(thought.node == "finalize" for thought in sink.thoughts)


def test_cache_hit_skips_tavily(tmp_path: Any) -> None:
    from app.blog.cache import BlogCache

    plan = make_plan()
    state = initial_state(brief=make_brief(research_mode="always"))
    cache = BlogCache(tmp_path)
    first_tavily = FakeTavily()
    first_sink = RecordingSink()
    first_runtime = make_runtime(
        make_model(plan, mode="research", cite=True),
        first_sink,
        tavily=first_tavily,
        cache=cache,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
    )
    build_blog_graph(first_runtime).invoke(dict(state))
    assert first_tavily.calls

    second_tavily = FakeTavily()
    second_sink = RecordingSink()
    second_runtime = make_runtime(
        make_model(plan, mode="research", cite=True),
        second_sink,
        tavily=second_tavily,
        cache=cache,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
    )
    second_result = build_blog_graph(second_runtime).invoke(dict(state))

    assert second_tavily.calls == []
    assert len(second_result["research"]["sources"]) == 3  # type: ignore[index]
    assert any("Reused cached research" in thought.message for thought in second_sink.thoughts)


def test_finalize_persists_one_document_with_sources_and_images() -> None:
    plan = make_plan()
    sink = RecordingSink()
    state = initial_state(brief=make_brief(research_mode="always"))
    with in_memory_session() as (session, project_id):
        seed_blog_document(session, project_id, state)
        runtime = make_runtime(
            make_model(plan, mode="research", cite=True),
            sink,
            session=session,
            tavily=FakeTavily(),
            image_provider=FakeImageProvider(),
            storage=FakeStorage(),
        )
        result = build_blog_graph(runtime).invoke(state)
        final = _final(result)

        documents = list(
            BlogDocumentRepository.list_for_conversation(
                session, _uuid(state["conversation_id"]), _uuid(state["owner_id"])
            )
        )
        assert len(documents) == 1
        document = documents[0]
        assert document.status == "ready"
        assert document.content_markdown == final.markdown
        assert document.cover_image_id is not None
        stored_sources = BlogSourceRepository.list_for_blog(session, document.id)
        assert [source.source_key for source in stored_sources] == ["s1"]
        assert stored_sources[0].used_in_sections
        # Auto image mode now resolves to cover + inline, so the full run
        # persists a cover and one inline image.
        image_rows = BlogImageRepository.list_for_blog(session, document.id)
        assert len(image_rows) == 2
        assert sorted(image.role for image in image_rows) == ["cover", "inline"]
        assert any(image.section_id for image in image_rows if image.role == "inline")
        assert FINALIZE_NOT_PERSISTED not in final.warnings


def test_cancel_event_stops_graph_before_first_node() -> None:
    cancel = threading.Event()
    cancel.set()
    sink = RecordingSink()
    runtime = make_runtime(
        make_model(make_plan(), mode="direct"),
        sink,
        cancel_event=cancel,
    )

    with pytest.raises(BlogCancelled):
        build_blog_graph(runtime).invoke(initial_state())

    assert sink.thoughts == []


class PausingSink(RecordingSink):
    """Set a pause event as soon as a chosen node starts narrating."""

    def __init__(self, trigger: str, event: threading.Event) -> None:
        super().__init__()
        self.trigger = trigger
        self.event = event

    def emit(self, thought: Thought) -> None:
        super().emit(thought)
        if thought.node == self.trigger:
            self.event.set()


def test_pause_from_router_stops_before_planning() -> None:
    pause = threading.Event()
    sink = PausingSink("router", pause)
    runtime = make_runtime(
        make_model(make_plan(), mode="direct"),
        sink,
        cancel_event=pause,
    )

    with pytest.raises(BlogCancelled):
        build_blog_graph(runtime).invoke(initial_state())

    assert "router" in sink.nodes
    assert "orchestrator" not in sink.nodes


def test_pause_from_research_stops_before_planning() -> None:
    pause = threading.Event()
    sink = PausingSink("research", pause)
    state = initial_state(brief=make_brief(research_mode="always"))
    with in_memory_session() as (session, project_id):
        seed_blog_document(session, project_id, state)
        runtime = make_runtime(
            make_model(make_plan(), mode="research", cite=True),
            sink,
            session=session,
            tavily=FakeTavily(),
            image_provider=FakeImageProvider(),
            storage=FakeStorage(),
            cancel_event=pause,
        )

        with pytest.raises(BlogCancelled):
            build_blog_graph(runtime).invoke(state)

    assert "research" in sink.nodes
    assert "orchestrator" not in sink.nodes


def test_pause_from_writing_stops_before_reduce() -> None:
    pause = threading.Event()
    sink = PausingSink(WORKER_NODE, pause)
    runtime = make_runtime(
        make_model(make_plan(), mode="direct"),
        sink,
        cancel_event=pause,
    )

    with pytest.raises(BlogCancelled):
        build_blog_graph(runtime).invoke(initial_state())

    assert WORKER_NODE in sink.nodes
    assert "reduce" not in sink.nodes


def test_pause_from_image_generation_stops_before_finalize() -> None:
    pause = threading.Event()
    sink = PausingSink("image_generate", pause)
    runtime = make_runtime(
        make_model(make_plan(), mode="direct"),
        sink,
        image_provider=FakeImageProvider(),
        storage=FakeStorage(),
        cancel_event=pause,
    )

    with pytest.raises(BlogCancelled):
        build_blog_graph(runtime).invoke(initial_state())

    assert "image_generate" in sink.nodes
    assert "finalize" not in sink.nodes


def _uuid(value: Any) -> Any:
    from uuid import UUID

    return UUID(str(value))
