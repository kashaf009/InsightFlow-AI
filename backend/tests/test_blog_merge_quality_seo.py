"""Tests for merge, quality, and SEO nodes."""

from __future__ import annotations

import json
from typing import Any

from app.blog.nodes import BlogRuntime, Thought
from app.blog.nodes.merge import (
    MERGE_UNAVAILABLE,
    MERGE_VALIDATION_FAILED,
    build_merge_node,
    deterministic_merge,
)
from app.blog.nodes.quality import (
    QUALITY_REPAIR_EXHAUSTED,
    QUALITY_REVIEW_UNAVAILABLE,
    build_quality_node,
    route_after_quality,
)
from app.blog.nodes.seo import SEO_UNAVAILABLE, build_seo_node, deterministic_seo
from app.blog.schemas import BlogPlan, MergedDraft
from app.config.settings import Settings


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
    model_name = "fake-merge-quality-seo"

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

    def invoke(self, messages: Any) -> Any:
        # text fallback path in llm helpers
        if "invoke_text" in self.fail_names:
            raise RuntimeError("offline")
        outcome = self.outcomes.get("__text__", "ok")
        if isinstance(outcome, Exception):
            raise outcome
        return type(
            "Msg", (), {"content": outcome, "usage_metadata": None, "response_metadata": {}}
        )()


class RecordingSink:
    def __init__(self) -> None:
        self.thoughts: list[Thought] = []

    def emit(self, thought: Thought) -> None:
        self.thoughts.append(thought)


def _settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **overrides)


def _runtime(model: Any, **overrides: Any) -> tuple[BlogRuntime, RecordingSink]:
    sink = RecordingSink()
    settings = overrides.pop("settings", _settings())
    runtime = BlogRuntime(settings=settings, model=model, trace=sink, **overrides)
    return runtime, sink


def _plan(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "title": "Data Quality for Revenue Teams",
        "slug": "data-quality-for-revenue-teams",
        "angle": "Practical",
        "thesis": "Quality data drives revenue.",
        "audience": "revenue leaders",
        "tone": "analytical",
        "language": "en",
        "target_word_count": 500,
        "sections": [
            {
                "id": "introduction",
                "heading": "Introduction",
                "purpose": "Set context.",
                "target_words": 120,
                "key_points": ["Context"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
            {
                "id": "why-it-matters",
                "heading": "Why It Matters",
                "purpose": "Explain impact.",
                "target_words": 200,
                "key_points": ["Impact"],
                "must_cite": True,
                "requires_image": False,
                "image_intent": None,
            },
            {
                "id": "conclusion",
                "heading": "Conclusion",
                "purpose": "Close.",
                "target_words": 180,
                "key_points": ["Takeaways"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
        ],
        "seo_keywords": ["data quality", "revenue"],
        "meta_description": "A guide to data quality for revenue teams.",
        "image_required": False,
        "image_policy": "none",
    }
    values.update(overrides)
    return BlogPlan.model_validate(values).model_dump(mode="json")


def _brief(**overrides: Any) -> dict[str, Any]:
    values = {
        "topic": "Data quality for revenue teams",
        "audience": "revenue leaders",
        "tone": "analytical",
        "target_word_count": 500,
        "language": "en",
        "keywords": ["data quality", "revenue ops"],
        "research_mode": "auto",
        "image_mode": "auto",
    }
    values.update(overrides)
    return values


def _research() -> dict[str, Any]:
    return {
        "queries": ["data quality revenue"],
        "summary": "Bad data slows teams.",
        "key_facts": [],
        "sources": [
            {
                "id": "s1",
                "url": "https://example.com/data-quality",
                "title": "Data Quality Guide",
                "domain": "example.com",
                "snippet": "Clean data improves trust.",
                "score": 0.9,
                "credibility": "high",
            },
            {
                "id": "s2",
                "url": "https://example.org/revops",
                "title": "RevOps Research",
                "domain": "example.org",
                "snippet": "Revenue operations depend on accurate records.",
                "score": 0.8,
                "credibility": "medium",
            },
        ],
        "gaps": [],
    }


def _merged_draft(
    markdown: str | None = None, section_ids: list[str] | None = None
) -> dict[str, Any]:
    if markdown is None:
        intro = (
            "Revenue teams rely on trustworthy information to prioritize work "
            "and coordinate action. "
            "Clean processes help leaders align around shared definitions, "
            "consistent ownership, and clear goals. "
            "When data is reliable, teams spend less time debating numbers "
            "and more time serving customers. "
            "A shared understanding of pipeline health also makes planning "
            "and coaching more effective. "
        ) * 3
        why = (
            "Poor records slow handoffs and reduce forecast confidence [s1]. "
            "When systems disagree, teams spend time reconciling instead "
            "of selling and supporting buyers. "
            "Reliable data improves trust across the pipeline [s2]. "
            "Accurate records also help leaders spot risks early and focus "
            "effort where it matters most. "
        ) * 4
        conclusion = (
            "A practical focus on data quality helps revenue leaders act "
            "with confidence and clarity. "
            "Clear ownership and routine checks keep improvements sustainable over time. "
            "By treating data as an operational asset, teams can improve "
            "execution without adding noise. "
            "Small, consistent improvements create durable gains in trust, speed, and outcomes. "
        ) * 3
        markdown = (
            "# Data Quality for Revenue Teams\n\n"
            f"## Introduction\n\n{intro.strip()}\n\n"
            f"## Why It Matters\n\n{why.strip()}\n\n"
            f"## Conclusion\n\n{conclusion.strip()}\n"
        )
    if section_ids is None:
        section_ids = ["introduction", "why-it-matters", "conclusion"]
    return MergedDraft(
        title="Data Quality for Revenue Teams",
        markdown=markdown,
        section_ids=section_ids,
        transition_notes=[],
    ).model_dump(mode="json")


def _worker_outputs() -> list[dict[str, Any]]:
    return [
        {
            "section_id": "introduction",
            "heading": "Introduction",
            "markdown": "## Introduction\n\nRevenue teams rely on trustworthy information.",
            "citations": [],
            "word_count": 8,
            "image_anchor": None,
        },
        {
            "section_id": "why-it-matters",
            "heading": "Why It Matters",
            "markdown": "## Why It Matters\n\nPoor records slow handoffs [s1] and trust [s2].",
            "citations": [
                {"source_id": "s1", "claim": "slow handoffs"},
                {"source_id": "s2", "claim": "trust"},
            ],
            "word_count": 10,
            "image_anchor": None,
        },
        {
            "section_id": "conclusion",
            "heading": "Conclusion",
            "markdown": "## Conclusion\n\nClear ownership keeps improvements sustainable.",
            "citations": [],
            "word_count": 7,
            "image_anchor": None,
        },
    ]


def _state(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "brief": _brief(),
        "plan": _plan(),
        "merged": _merged_draft(),
        "research": _research(),
        "mode": "research",
        "worker_outputs": [],
        "repair_count": 0,
        "repair_sections": [],
    }
    values.update(overrides)
    return values


def test_merge_uses_llm_result_when_integrity_checks_pass() -> None:
    model = FakeModel(
        {
            "MergeResult": {
                "markdown": _merged_draft()["markdown"],
                "transition_notes": ["Linked impact to conclusion."],
            }
        }
    )
    runtime, sink = _runtime(model)

    result = build_merge_node(runtime)(_state())

    assert result["warnings"] == []
    assert result["merged"]["transition_notes"] == ["Linked impact to conclusion."]
    assert result["merged"]["markdown"].startswith("# Data Quality for Revenue Teams")
    assert "[s1]" in result["merged"]["markdown"]
    assert any(
        thought.node == "merge" and thought.status == "completed" for thought in sink.thoughts
    )


def test_merge_falls_back_when_model_drops_the_body() -> None:
    model = FakeModel(
        {
            "MergeResult": {
                "markdown": (
                    "# Data Quality for Revenue Teams\n\n"
                    "## Introduction\n\n"
                    "## Why It Matters\n\n"
                    "## Conclusion\n"
                ),
                "transition_notes": ["Lost the body."],
            }
        }
    )
    runtime, sink = _runtime(model)

    result = build_merge_node(runtime)(_state(worker_outputs=_worker_outputs()))

    assert result["warnings"] == [MERGE_VALIDATION_FAILED]
    assert result["merged"]["transition_notes"] == []
    assert "Revenue teams rely on trustworthy information" in result["merged"]["markdown"]
    assert "[s1]" in result["merged"]["markdown"]
    assert any(thought.status == "warning" for thought in sink.thoughts)


def test_merge_falls_back_when_headings_are_reordered() -> None:
    markdown = (
        _merged_draft()["markdown"]
        .replace("## Introduction", "## TEMPORARY")
        .replace("## Why It Matters", "## Introduction")
        .replace("## TEMPORARY", "## Why It Matters")
    )
    model = FakeModel({"MergeResult": {"markdown": markdown, "transition_notes": []}})
    runtime, _sink = _runtime(model)

    result = build_merge_node(runtime)(_state(worker_outputs=_worker_outputs()))

    assert result["warnings"] == [MERGE_VALIDATION_FAILED]
    body = result["merged"]["markdown"]
    assert body.index("## Introduction") < body.index("## Why It Matters")
    assert "<" not in body  # no XML wrappers were introduced by the fallback


def test_merge_falls_back_when_citations_are_dropped() -> None:
    markdown = _merged_draft()["markdown"].replace("[s1]", "")
    model = FakeModel({"MergeResult": {"markdown": markdown, "transition_notes": []}})
    runtime, _sink = _runtime(model)

    result = build_merge_node(runtime)(_state(worker_outputs=_worker_outputs()))

    assert result["warnings"] == [MERGE_VALIDATION_FAILED]
    assert result["merged"]["markdown"].count("[s1]") >= 1


def test_merge_falls_back_when_h1_is_missing() -> None:
    markdown = _merged_draft()["markdown"].removeprefix("# Data Quality for Revenue Teams\n\n")
    model = FakeModel({"MergeResult": {"markdown": markdown, "transition_notes": []}})
    runtime, _sink = _runtime(model)

    result = build_merge_node(runtime)(_state(worker_outputs=_worker_outputs()))

    assert result["warnings"] == [MERGE_VALIDATION_FAILED]
    assert result["merged"]["markdown"].startswith("# Data Quality for Revenue Teams")


def test_merge_falls_back_to_deterministic_join_on_llm_failure() -> None:
    model = FakeModel(fail_names={"MergeResult"})
    runtime, sink = _runtime(model)
    worker_outputs = [
        {
            "section_id": "introduction",
            "heading": "Introduction",
            "markdown": "## Introduction\n\nRevenue teams rely on trustworthy information.",
            "citations": [],
            "word_count": 8,
            "image_anchor": None,
        },
        {
            "section_id": "why-it-matters",
            "heading": "Why It Matters",
            "markdown": "## Why It Matters\n\nPoor records slow handoffs [s1].",
            "citations": [{"source_id": "s1", "claim": "slow handoffs"}],
            "word_count": 7,
            "image_anchor": None,
        },
        {
            "section_id": "conclusion",
            "heading": "Conclusion",
            "markdown": "## Conclusion\n\nClear ownership keeps improvements sustainable.",
            "citations": [],
            "word_count": 6,
            "image_anchor": None,
        },
    ]

    result = build_merge_node(runtime)(_state(worker_outputs=worker_outputs))

    assert result["warnings"] == [MERGE_UNAVAILABLE]
    assert result["merged"]["section_ids"] == ["introduction", "why-it-matters", "conclusion"]
    assert result["merged"]["markdown"].startswith("# Data Quality for Revenue Teams")
    assert "[s1]" in result["merged"]["markdown"]
    assert any(thought.status == "warning" for thought in sink.thoughts)


def test_deterministic_merge_recovers_body_from_checkpointed_worker_outputs() -> None:
    plan = BlogPlan.model_validate(_plan())
    empty = MergedDraft(
        title=plan.title,
        markdown=f"# {plan.title}\n\n<!-- checkpoint body unavailable -->\n",
        section_ids=[section.id for section in plan.sections],
    )
    checkpointed_state = {"plan": _plan(), "worker_outputs": _worker_outputs()}

    result = deterministic_merge(checkpointed_state, empty, plan)

    assert result.markdown.startswith(f"# {plan.title}")
    for section in plan.sections:
        assert f"## {section.heading}" in result.markdown
    assert "Revenue teams rely on trustworthy information" in result.markdown
    assert "Poor records slow handoffs [s1]" in result.markdown
    assert "_Section unavailable._" not in result.markdown


def test_deterministic_merge_dedupes_repeated_paragraphs() -> None:
    repeated = (
        "Revenue teams need a shared definition of quality to avoid confusion. "
        "Clear ownership and routine checks make handoffs reliable across systems. "
        "Without alignment, teams waste time reconciling conflicting records and reports."
    )
    merged = MergedDraft(
        title="Data Quality for Revenue Teams",
        markdown=f"# Data Quality for Revenue Teams\n\n{repeated}\n",
        section_ids=["introduction", "why-it-matters", "conclusion"],
    )
    plan = BlogPlan.model_validate(_plan())
    worker_outputs = [
        {
            "section_id": "introduction",
            "heading": "Introduction",
            "markdown": f"## Introduction\n\n{repeated}",
            "citations": [],
            "word_count": len(repeated.split()),
            "image_anchor": None,
        },
        {
            "section_id": "why-it-matters",
            "heading": "Why It Matters",
            "markdown": f"## Why It Matters\n\n{repeated}",
            "citations": [],
            "word_count": len(repeated.split()),
            "image_anchor": None,
        },
        {
            "section_id": "conclusion",
            "heading": "Conclusion",
            "markdown": (
                "## Conclusion\n\n"
                "A focused program keeps improvements sustainable over time for every team."
            ),
            "citations": [],
            "word_count": 11,
            "image_anchor": None,
        },
    ]

    result = deterministic_merge({"worker_outputs": worker_outputs}, merged, plan)

    assert result.markdown.lower().count("shared definition of quality") == 1


def test_quality_passes_when_checks_and_review_are_clean() -> None:
    model = FakeModel(
        {
            "QualityReview": {
                "passed": True,
                "score": 0.92,
                "issues": [],
                "required_revisions": [],
            }
        }
    )
    runtime, sink = _runtime(model)

    result = build_quality_node(runtime)(_state())

    assert result["quality"]["passed"] is True
    assert result["repair_sections"] == []
    assert result["repair_count"] == 0
    assert result["warnings"] == []
    assert route_after_quality(result) == "seo"
    assert any(thought.status == "completed" for thought in sink.thoughts)


def test_quality_requests_repair_for_blocking_section_issue() -> None:
    body = (
        "Revenue teams rely on trustworthy information to prioritize work and coordinate action. "
        "Clear ownership and shared definitions help people move faster with confidence. "
        "Consistent routines reduce confusion and keep decisions grounded in evidence. "
    )
    bad_merged = _merged_draft(
        markdown=(
            "# Data Quality for Revenue Teams\n\n"
            f"## Introduction\n\n{(body * 3).strip()}\n\n"
            "## Why It Matters\n\n"
            f"{(body * 4).strip()}\n\n"
            f"## Conclusion\n\n{(body * 3).strip()}\n"
        )
    )
    model = FakeModel(
        {
            "QualityReview": {
                "passed": False,
                "score": 0.4,
                "issues": [
                    {
                        "code": "missing_citation",
                        "severity": "blocking",
                        "message": "Why It Matters needs a citation.",
                        "section_id": "why-it-matters",
                    }
                ],
                "required_revisions": ["Add source citations in Why It Matters."],
            }
        }
    )
    runtime, _ = _runtime(model)

    result = build_quality_node(runtime)(_state(merged=bad_merged, repair_count=0))

    assert result["quality"]["passed"] is False
    assert result["repair_sections"] == ["why-it-matters"]
    assert result["repair_count"] == 1
    assert route_after_quality(result) == "repair"


def test_quality_exhausts_repair_budget_and_warns() -> None:
    body = (
        "Revenue teams rely on trustworthy information to prioritize work and coordinate action. "
        "Clear ownership and shared definitions help people move faster with confidence. "
        "Consistent routines reduce confusion and keep decisions grounded in evidence. "
    )
    bad_merged = _merged_draft(
        markdown=(
            "# Data Quality for Revenue Teams\n\n"
            f"## Introduction\n\n{(body * 3).strip()}\n\n"
            "## Why It Matters\n\n"
            "This section is a placeholder because the writer could not "
            "produce a reliable draft.\n\n"
            f"## Conclusion\n\n{(body * 3).strip()}\n"
        )
    )
    model = FakeModel(fail_names={"QualityReview"})
    runtime, sink = _runtime(model, settings=_settings(blog_max_repair_cycles=1))

    result = build_quality_node(runtime)(_state(merged=bad_merged, repair_count=1))

    assert result["repair_sections"] == []
    assert QUALITY_REPAIR_EXHAUSTED in result["warnings"]
    assert QUALITY_REVIEW_UNAVAILABLE in result["warnings"]
    assert route_after_quality(result) == "seo"
    assert any("after the repair budget" in thought.message.lower() for thought in sink.thoughts)


def test_quality_flags_direct_mode_statistics_as_blocking() -> None:
    body = (
        "Revenue teams rely on trustworthy information to prioritize work and coordinate action. "
        "Clear ownership and shared definitions help people move faster with confidence. "
        "Consistent routines reduce confusion and keep decisions grounded in evidence. "
    )
    direct_merged = _merged_draft(
        markdown=(
            "# Data Quality for Revenue Teams\n\n"
            f"## Introduction\n\n{(body * 3).strip()}\n\n"
            "## Why It Matters\n\n"
            "According to a study, 75% of teams improve conversion when data is clean. "
            f"{(body * 2).strip()}\n\n"
            f"## Conclusion\n\n{(body * 3).strip()}\n"
        )
    )
    # plan must_cite false in direct mode check context
    plan = _plan(
        sections=[
            {
                "id": "introduction",
                "heading": "Introduction",
                "purpose": "Set context.",
                "target_words": 120,
                "key_points": ["Context"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
            {
                "id": "why-it-matters",
                "heading": "Why It Matters",
                "purpose": "Explain impact.",
                "target_words": 200,
                "key_points": ["Impact"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
            {
                "id": "conclusion",
                "heading": "Conclusion",
                "purpose": "Close.",
                "target_words": 180,
                "key_points": ["Takeaways"],
                "must_cite": False,
                "requires_image": False,
                "image_intent": None,
            },
        ]
    )
    model = FakeModel(fail_names={"QualityReview"})
    runtime, _ = _runtime(model, settings=_settings(blog_max_repair_cycles=0))

    result = build_quality_node(runtime)(
        _state(merged=direct_merged, plan=plan, research=None, mode="direct", repair_count=0)
    )

    codes = {issue["code"] for issue in result["quality"]["issues"]}
    assert "unsupported_claim" in codes
    assert result["repair_sections"] == []


def test_seo_uses_model_and_sanitizes_unknown_urls() -> None:
    model = FakeModel(
        {
            "SeoMetadata": {
                "slug": "data-quality-revenue",
                "meta_title": "Data Quality for Revenue Teams",
                "meta_description": "A practical guide to data quality for revenue teams.",
                "keywords": ["data quality", "revenue"],
                "headings": ["Data Quality for Revenue Teams", "Introduction", "Why It Matters"],
                "outbound_links": [
                    {
                        "label": "Good",
                        "url": "https://example.com/data-quality",
                        "reason": "Cited source",
                    },
                    {
                        "label": "Bad",
                        "url": "https://evil.example/invented",
                        "reason": "Should be removed",
                    },
                ],
                "internal_links": [
                    {
                        "label": "Dash",
                        "url": "https://internal.example/dashboard",
                        "reason": "no",
                    }
                ],
            }
        }
    )
    runtime, sink = _runtime(model)

    result = build_seo_node(runtime)(_state())

    seo = result["seo"]
    assert result["warnings"] == []
    assert seo["slug"] == "data-quality-revenue"
    assert [link["url"] for link in seo["outbound_links"]] == ["https://example.com/data-quality"]
    assert seo["internal_links"] == []
    assert any(thought.node == "seo" and thought.status == "completed" for thought in sink.thoughts)


def test_seo_falls_back_to_plan_level_defaults_on_failure() -> None:
    model = FakeModel(fail_names={"SeoMetadata"})
    runtime, sink = _runtime(model)

    result = build_seo_node(runtime)(_state())

    seo = result["seo"]
    assert result["warnings"] == [SEO_UNAVAILABLE]
    assert seo["slug"] == "data-quality-for-revenue-teams"
    assert seo["meta_description"] == "A guide to data quality for revenue teams."
    assert "data quality" in [k.lower() for k in seo["keywords"]]
    assert {link["url"] for link in seo["outbound_links"]} == {
        "https://example.com/data-quality",
        "https://example.org/revops",
    }
    assert any(thought.status == "warning" for thought in sink.thoughts)


def test_deterministic_seo_extracts_headings_and_sources() -> None:
    seo = deterministic_seo(
        MergedDraft.model_validate(_merged_draft()),
        BlogPlan.model_validate(_plan()),
        None,
        None,
    )
    # research None means no outbound links; headings still extracted
    assert seo.headings[0] == "Data Quality for Revenue Teams"
    assert "Introduction" in seo.headings


def test_nodes_return_json_safe_payloads() -> None:
    merge_model = FakeModel(
        {"MergeResult": {"markdown": _merged_draft()["markdown"], "transition_notes": []}}
    )
    merge_result = build_merge_node(_runtime(merge_model)[0])(_state())
    assert json.loads(json.dumps(merge_result))["merged"]["title"]

    quality_model = FakeModel(
        {"QualityReview": {"passed": True, "score": 0.9, "issues": [], "required_revisions": []}}
    )
    quality_result = build_quality_node(_runtime(quality_model)[0])(_state())
    assert json.loads(json.dumps(quality_result))["quality"]["score"] == 0.9

    seo_model = FakeModel(
        {
            "SeoMetadata": {
                "slug": "data-quality-for-revenue-teams",
                "meta_title": "Data Quality for Revenue Teams",
                "meta_description": "A guide to data quality for revenue teams.",
                "keywords": ["data quality"],
                "headings": ["Introduction"],
                "outbound_links": [],
                "internal_links": [],
            }
        }
    )
    seo_result = build_seo_node(_runtime(seo_model)[0])(_state())
    assert json.loads(json.dumps(seo_result))["seo"]["slug"] == "data-quality-for-revenue-teams"
