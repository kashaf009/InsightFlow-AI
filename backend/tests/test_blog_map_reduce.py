"""Tests for blog planning, dispatch, workers, and reduce nodes."""

from __future__ import annotations

import json
from typing import Any

from app.blog.nodes import BlogRuntime, Thought
from app.blog.nodes.dispatch import build_dispatch_node, dispatch_sections
from app.blog.nodes.orchestrator import PLAN_UNAVAILABLE, build_orchestrator_node
from app.blog.nodes.reduce import DUPLICATE_SECTION, MISSING_SECTION, build_reduce_node
from app.blog.nodes.workers import WORKER_FAILED, build_write_section_node
from app.blog.schemas import (
    BlogBrief,
    BlogPlan,
    ResearchBundle,
    SectionDraft,
    SectionPlan,
    SectionTask,
)
from app.config.settings import Settings
from langgraph.types import Send


class FakeRunnable:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.calls: list[Any] = []

    def invoke(self, messages: Any) -> Any:
        self.calls.append(messages)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        if callable(self.outcome):
            return self.outcome(messages)
        return self.outcome


class FakeModel:
    model_name = "fake-planner"

    def __init__(
        self, outcomes: dict[str, Any] | None = None, *, fail_names: set[str] | None = None
    ) -> None:
        self.outcomes = outcomes or {}
        self.fail_names = fail_names or set()
        self.calls: list[str] = []
        self.runnables: list[FakeRunnable] = []

    def with_structured_output(
        self, schema: type[Any], *, method: str, include_raw: bool
    ) -> FakeRunnable:
        name = schema.__name__
        self.calls.append(name)
        if name in self.fail_names:
            outcome: Any = RuntimeError("offline")
        else:
            outcome = self.outcomes.get(name, RuntimeError(f"no outcome for {name}"))
        runnable = FakeRunnable(outcome)
        self.runnables.append(runnable)
        return runnable


class RecordingSink:
    def __init__(self) -> None:
        self.thoughts: list[Thought] = []

    def emit(self, thought: Thought) -> None:
        self.thoughts.append(thought)


def _settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **overrides)


def _runtime(model: Any, **overrides: Any) -> tuple[BlogRuntime, RecordingSink]:
    sink = RecordingSink()
    runtime = BlogRuntime(settings=_settings(), model=model, trace=sink, **overrides)
    return runtime, sink


def _brief(**overrides: Any) -> dict[str, Any]:
    values = {
        "topic": "Data quality for revenue teams",
        "audience": "revenue leaders",
        "tone": "analytical",
        "target_word_count": 1200,
        "language": "en",
        "research_mode": "auto",
        "image_mode": "auto",
    }
    values.update(overrides)
    return values


def _research_bundle() -> dict[str, Any]:
    return ResearchBundle.model_validate(
        {
            "queries": ["data quality revenue"],
            "summary": "Data quality improves pipeline trust.",
            "key_facts": [{"statement": "Bad data hurts conversion.", "source_ids": ["s1"]}],
            "sources": [
                {
                    "id": "s1",
                    "url": "https://example.com/data-quality",
                    "title": "Data quality",
                    "domain": "example.com",
                    "snippet": "Revenue teams lose time to bad data.",
                    "score": 0.9,
                    "credibility": "high",
                }
            ],
            "gaps": [],
        }
    ).model_dump(mode="json")


def _plan(**overrides: Any) -> BlogPlan:
    values: dict[str, Any] = {
        "title": "Data Quality for Revenue Teams",
        "slug": "data-quality-for-revenue-teams",
        "angle": "Practical",
        "thesis": "Quality data drives revenue.",
        "audience": "revenue leaders",
        "tone": "analytical",
        "language": "en",
        "target_word_count": 1200,
        "sections": [
            {
                "id": "introduction",
                "heading": "Introduction",
                "purpose": "Set context.",
                "target_words": 180,
                "key_points": ["Context"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
            {
                "id": "why-it-matters",
                "heading": "Why It Matters",
                "purpose": "Explain impact.",
                "target_words": 360,
                "key_points": ["Impact"],
                "must_cite": True,
                "requires_image": True,
                "image_intent": "Illustrate revenue impact",
            },
            {
                "id": "playbook",
                "heading": "Practical Playbook",
                "purpose": "Give steps.",
                "target_words": 360,
                "key_points": ["Steps"],
                "must_cite": True,
                "requires_image": False,
                "image_intent": None,
            },
            {
                "id": "conclusion",
                "heading": "Conclusion",
                "purpose": "Close.",
                "target_words": 300,
                "key_points": ["Takeaways"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
        ],
        "seo_keywords": ["data quality"],
        "meta_description": "Guide to data quality.",
        "image_required": True,
        "image_policy": "cover",
    }
    values.update(overrides)
    return BlogPlan.model_validate(values)


def _task(section: SectionPlan, order: int, *, research: bool = True) -> dict[str, Any]:
    digest = (
        "Summary: Data quality improves pipeline trust.\n"
        "[s1] example.com - Revenue teams lose time."
        if research
        else (
            "No verified external sources are available. "
            "Do not invent facts, numbers, dates, quotes, or studies."
        )
    )
    style = (
        "Tone: analytical\nEvery external fact or number must include an inline citation like [s1]."
        if research
        else "Tone: analytical\nDo not invent statistics, dates, quotes, studies, or URLs."
    )
    return SectionTask(
        section=section,
        order=order,
        brief=BlogBrief.model_validate(_brief()),
        plan_digest="Title: Data Quality\nThesis: Quality data drives revenue.",
        research_digest=digest,
        style_guide=style,
        previous_summary=None if order == 0 else "Previous",
        next_summary=None,
    ).model_dump(mode="json")


def test_orchestrator_uses_model_plan_and_builds_tasks() -> None:
    plan = _plan()
    model = FakeModel({"BlogPlan": plan})
    runtime, sink = _runtime(model)

    result = build_orchestrator_node(runtime)(
        {"brief": _brief(), "research": _research_bundle(), "mode": "research"}
    )

    assert result["plan"]["title"] == plan.title
    assert len(result["section_tasks"]) == 4
    assert result["section_tasks"][0]["section"]["id"] == "introduction"
    assert result["warnings"] == []
    assert [thought.node for thought in sink.thoughts] == ["orchestrator", "orchestrator"]


def test_orchestrator_rebalances_word_budget_within_tolerance() -> None:
    skewed = _plan(
        target_word_count=1000,
        sections=[
            {
                "id": "introduction",
                "heading": "Introduction",
                "purpose": "Intro",
                "target_words": 80,
                "key_points": ["a"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
            {
                "id": "body",
                "heading": "Body",
                "purpose": "Body",
                "target_words": 80,
                "key_points": ["b"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
            {
                "id": "conclusion",
                "heading": "Conclusion",
                "purpose": "Close",
                "target_words": 80,
                "key_points": ["c"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
        ],
    )
    model = FakeModel({"BlogPlan": skewed})
    runtime, _ = _runtime(model)

    result = build_orchestrator_node(runtime)(
        {"brief": _brief(target_word_count=1000), "mode": "direct"}
    )

    total = sum(section["target_words"] for section in result["plan"]["sections"])
    assert 800 <= total <= 1200
    assert result["plan"]["target_word_count"] == 1000


def test_orchestrator_resolves_image_policy_never() -> None:
    plan = _plan(image_policy="cover", image_required=True)
    model = FakeModel({"BlogPlan": plan})
    runtime, _ = _runtime(model)

    result = build_orchestrator_node(runtime)(
        {"brief": _brief(image_mode="never"), "mode": "direct"}
    )

    assert result["plan"]["image_policy"] == "none"
    assert result["plan"]["image_required"] is False
    assert all(section["requires_image"] is False for section in result["plan"]["sections"])


def test_orchestrator_defaults_to_cover_and_inline_for_body_sections() -> None:
    plan = _plan(image_policy="cover", image_required=True)
    for section in plan.sections:
        section.requires_image = False
        section.image_intent = None
    model = FakeModel({"BlogPlan": plan.model_dump(mode="json")})
    runtime, _ = _runtime(model)

    result = build_orchestrator_node(runtime)(
        {"brief": _brief(image_mode="auto"), "mode": "direct"}
    )

    resolved = BlogPlan.model_validate(result["plan"])
    assert resolved.image_policy == "cover_and_inline"
    assert resolved.image_required is True
    assert resolved.sections[0].requires_image is False
    assert resolved.sections[-1].requires_image is False
    inline_sections = [section for section in resolved.sections[1:-1] if section.requires_image]
    assert inline_sections
    assert all(section.image_intent for section in inline_sections)


def test_orchestrator_uses_a_fast_outline_for_short_default_briefs() -> None:
    model = FakeModel({})
    runtime, sink = _runtime(model)

    result = build_orchestrator_node(runtime)(
        {
            "brief": _brief(
                audience="business and data leaders",
                target_word_count=600,
            ),
            "mode": "direct",
        }
    )

    plan = BlogPlan.model_validate(result["plan"])
    assert result["warnings"] == []
    assert 480 <= sum(section.target_words for section in plan.sections) <= 720
    assert model.calls == []
    assert any(thought.metadata.get("fast_path") for thought in sink.thoughts)


def test_orchestrator_falls_back_to_deterministic_outline_on_failure() -> None:
    model = FakeModel(fail_names={"BlogPlan"})
    runtime, sink = _runtime(model)

    result = build_orchestrator_node(runtime)(
        {"brief": _brief(target_word_count=1200, image_mode="always"), "mode": "direct"}
    )

    plan = BlogPlan.model_validate(result["plan"])
    assert result["warnings"] == [PLAN_UNAVAILABLE]
    assert 3 <= len(plan.sections) <= runtime.settings.blog_max_sections
    assert plan.sections[0].id == "introduction"
    assert plan.sections[-1].id == "conclusion"
    assert 960 <= sum(section.target_words for section in plan.sections) <= 1440
    assert plan.image_policy == "cover_and_inline"
    assert plan.image_required is True
    assert any(section.requires_image for section in plan.sections[1:-1])
    assert any(thought.status == "warning" for thought in sink.thoughts)


def test_dispatch_returns_one_send_per_section() -> None:
    plan = _plan()
    tasks = [
        _task(plan.sections[0], 0),
        _task(plan.sections[1], 1),
        _task(plan.sections[2], 2),
    ]
    runtime, sink = _runtime(FakeModel())

    node_result = build_dispatch_node(runtime)({"section_tasks": tasks})
    sends = dispatch_sections({"section_tasks": node_result["section_tasks"]})

    assert len(sends) == 3
    assert all(isinstance(send, Send) for send in sends)
    assert [send.node for send in sends] == ["write_section", "write_section", "write_section"]
    assert sends[1].arg["task"]["section"]["id"] == "why-it-matters"
    assert sink.thoughts[-1].message == "Dispatching 3 section writers."


def test_worker_writes_cited_section_draft() -> None:
    plan = _plan()
    task = _task(plan.sections[1], 1, research=True)
    body = (
        "Bad data slows revenue teams [s1]. "
        "Clean records improve trust, forecasting, and follow-up. "
    ) * 20
    markdown = f"## Why It Matters\n\n{body.strip()}"
    draft = SectionDraft(
        section_id=plan.sections[1].id,
        heading=plan.sections[1].heading,
        markdown=markdown,
        citations=[{"source_id": "s1", "claim": "Bad data slows teams."}],
        word_count=len(markdown.split()),
    )
    model = FakeModel({"SectionDraft": draft})
    runtime, sink = _runtime(model)

    result = build_write_section_node(runtime)({"task": task})

    assert len(result["worker_outputs"]) == 1
    output = result["worker_outputs"][0]
    assert output["section_id"] == "why-it-matters"
    assert "[s1]" in output["markdown"]
    assert result["worker_errors"] == []
    assert result["warnings"] == []
    assert any(thought.message.startswith("Drafted section") for thought in sink.thoughts)


def test_worker_retries_once_then_returns_placeholder() -> None:
    plan = _plan()
    task = _task(plan.sections[1], 1, research=True)
    short = SectionDraft(
        section_id=plan.sections[1].id,
        heading=plan.sections[1].heading,
        markdown="## Why It Matters\n\nToo short.",
        citations=[],
        word_count=5,
    )
    model = FakeModel({"SectionDraft": short})
    runtime, sink = _runtime(model)

    result = build_write_section_node(runtime)({"task": task})

    assert len(model.runnables) == 2  # initial + one retry
    output = result["worker_outputs"][0]
    assert output["section_id"] == "why-it-matters"
    assert "placeholder" in output["markdown"].lower()
    assert result["worker_errors"][0]["code"] == WORKER_FAILED
    assert result["warnings"] == [WORKER_FAILED]
    assert any(thought.status == "warning" for thought in sink.thoughts)


def test_worker_requires_citations_for_research_sections() -> None:
    plan = _plan()
    task = _task(plan.sections[1], 1, research=True)
    uncited = SectionDraft(
        section_id=plan.sections[1].id,
        heading=plan.sections[1].heading,
        markdown="## Why It Matters\n\n" + ("Revenue teams need trustworthy data. " * 40),
        citations=[],
        word_count=240,
    )
    model = FakeModel({"SectionDraft": uncited})
    runtime, _ = _runtime(model)

    result = build_write_section_node(runtime)({"task": task})

    assert result["warnings"] == [WORKER_FAILED]
    assert result["worker_outputs"][0]["markdown"].lower().count("placeholder") == 1


def test_reduce_orders_sections_and_assembles_merged_draft() -> None:
    plan = _plan()
    drafts = [
        SectionDraft(
            section_id="playbook",
            heading="Practical Playbook",
            markdown="## Practical Playbook\n\nDo the work carefully with clear owners.",
            citations=[],
            word_count=10,
        ).model_dump(mode="json"),
        SectionDraft(
            section_id="introduction",
            heading="Introduction",
            markdown="## Introduction\n\nStart with the business problem clearly.",
            citations=[],
            word_count=8,
        ).model_dump(mode="json"),
        SectionDraft(
            section_id="why-it-matters",
            heading="Why It Matters",
            markdown="## Why It Matters\n\nIt matters because revenue depends on trust [s1].",
            citations=[{"source_id": "s1", "claim": "Trust matters."}],
            word_count=11,
        ).model_dump(mode="json"),
        SectionDraft(
            section_id="conclusion",
            heading="Conclusion",
            markdown="## Conclusion\n\nClose with a practical next step for the team.",
            citations=[],
            word_count=10,
        ).model_dump(mode="json"),
    ]
    runtime, sink = _runtime(FakeModel())

    result = build_reduce_node(runtime)(
        {"plan": plan.model_dump(mode="json"), "worker_outputs": drafts}
    )

    merged = result["merged"]
    assert merged["section_ids"] == ["introduction", "why-it-matters", "playbook", "conclusion"]
    assert merged["markdown"].index("## Introduction") < merged["markdown"].index(
        "## Why It Matters"
    )
    assert merged["markdown"].index("## Why It Matters") < merged["markdown"].index("## Conclusion")
    assert "warnings" not in result
    assert any("All 4 sections returned" in thought.message for thought in sink.thoughts)


def test_reduce_detects_missing_and_duplicate_sections() -> None:
    plan = _plan()
    drafts = [
        SectionDraft(
            section_id="introduction",
            heading="Introduction",
            markdown="## Introduction\n\nStart clearly and set the thesis.",
            citations=[],
            word_count=8,
        ).model_dump(mode="json"),
        SectionDraft(
            section_id="why-it-matters",
            heading="Why It Matters",
            markdown="## Why It Matters\n\nFirst copy of the section.",
            citations=[],
            word_count=6,
        ).model_dump(mode="json"),
        SectionDraft(
            section_id="why-it-matters",
            heading="Why It Matters",
            markdown="## Why It Matters\n\nSecond copy of the section.",
            citations=[],
            word_count=6,
        ).model_dump(mode="json"),
        # playbook and conclusion missing
    ]
    runtime, sink = _runtime(FakeModel())

    result = build_reduce_node(runtime)(
        {"plan": plan.model_dump(mode="json"), "worker_outputs": drafts}
    )

    assert result["merged"]["section_ids"] == [
        "introduction",
        "why-it-matters",
        "playbook",
        "conclusion",
    ]
    warnings = result["warnings"]
    assert f"{DUPLICATE_SECTION}:why-it-matters" in warnings
    assert f"{MISSING_SECTION}:playbook" in warnings
    assert f"{MISSING_SECTION}:conclusion" in warnings
    assert (
        "placeholder" in result["merged"]["markdown"].lower()
        or "missing" in result["merged"]["markdown"].lower()
    )
    assert any(thought.status == "warning" for thought in sink.thoughts)


def test_planner_worker_and_reduce_outputs_are_json_safe() -> None:
    plan = _plan()
    model = FakeModel({"BlogPlan": plan})
    runtime, _ = _runtime(model)

    planned = build_orchestrator_node(runtime)({"brief": _brief(), "mode": "direct"})
    assert json.loads(json.dumps(planned))["plan"]["slug"] == "data-quality-for-revenue-teams"

    worker_model = FakeModel(
        {
            "SectionDraft": SectionDraft(
                section_id="introduction",
                heading="Introduction",
                markdown="## Introduction\n\n" + ("Clear opening context. " * 12),
                citations=[],
                word_count=36,
            )
        }
    )
    worker_runtime, _ = _runtime(worker_model)
    reduced_input = [
        build_write_section_node(worker_runtime)({"task": planned["section_tasks"][0]})[
            "worker_outputs"
        ][0]
    ]
    # fill other sections minimally
    for section in plan.sections[1:]:
        reduced_input.append(
            SectionDraft(
                section_id=section.id,
                heading=section.heading,
                markdown=f"## {section.heading}\n\n" + ("Section content. " * 12),
                citations=[],
                word_count=24,
            ).model_dump(mode="json")
        )
    reduced = build_reduce_node(worker_runtime)(
        {"plan": planned["plan"], "worker_outputs": reduced_input}
    )
    assert json.loads(json.dumps(reduced))["merged"]["title"] == plan.title
