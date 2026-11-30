"""Tests for the blog image pipeline nodes.

Every model, provider, and storage call is faked, so these tests never touch
Euri, Tavily, or the network.
"""

from __future__ import annotations

import json
import threading
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from app.blog.cancellation import BlogCancelled
from app.blog.nodes import BlogRuntime, Thought
from app.blog.nodes.images import (
    DECIDER_UNAVAILABLE,
    IMAGE_COVER_FALLBACK,
    IMAGE_GENERATION_FAILED,
    IMAGE_PROVIDER_UNAVAILABLE,
    IMAGE_STORAGE_UNAVAILABLE,
    PROMPT_REFINEMENT_UNAVAILABLE,
    build_image_decider_node,
    build_image_generate_node,
    build_image_place_node,
    build_image_prompt_node,
    build_image_wait_node,
    place_images,
    select_cover_image,
)
from app.blog.schemas import GeneratedImage, ImagePlan, ImageSpec, MergedDraft
from app.blog.tools.images import ImageRender
from app.config.settings import Settings
from app.core.errors import StorageWriteError
from PIL import Image

_PNG: bytes | None = None


def _png() -> bytes:
    global _PNG
    if _PNG is None:
        import io

        buffer = io.BytesIO()
        Image.new("RGB", (256, 256), "navy").save(buffer, format="PNG")
        _PNG = buffer.getvalue()
    return _PNG


class FakeRunnable:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.calls: list[Any] = []

    def invoke(self, messages: Any) -> Any:
        self.calls.append(messages)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class FakeModel:
    model_name = "fake-images"

    def __init__(
        self, outcomes: dict[str, Any] | None = None, *, fail_names: set[str] | None = None
    ) -> None:
        self.outcomes = outcomes or {}
        self.fail_names = fail_names or set()
        self.calls: list[str] = []
        self._blocked = False

    def with_structured_output(
        self, schema: type[Any], *, method: str, include_raw: bool
    ) -> FakeRunnable:
        name = schema.__name__
        self.calls.append(name)
        if name in self.fail_names:
            self._blocked = True
            outcome: Any = RuntimeError("offline")
        else:
            outcome = self.outcomes.get(name, RuntimeError(f"no outcome for {name}"))
        return FakeRunnable(outcome)

    def invoke(self, messages: Any) -> Any:
        if self._blocked:
            raise RuntimeError("offline")
        return SimpleNamespace(content="{}", usage_metadata=None, response_metadata={})


class FakeImageProvider:
    def __init__(
        self,
        *,
        available: bool = True,
        fail_ids: set[str] | None = None,
    ) -> None:
        self.available = available
        self.fail_ids = fail_ids or set()
        self.calls: list[str] = []

    def generate(self, spec: ImageSpec, *, size: str | None = None) -> ImageRender:
        self.calls.append(spec.id)
        if spec.id in self.fail_ids:
            return ImageRender(
                image=GeneratedImage(
                    spec_id=spec.id,
                    role=spec.role,
                    status="failed",
                    error="IMAGE_FAILED",
                ),
                content=None,
            )
        return ImageRender(
            image=GeneratedImage(
                spec_id=spec.id,
                role=spec.role,
                section_id=spec.section_id,
                anchor=spec.anchor,
                alt_text=spec.alt_text,
                caption=spec.caption,
                provider="fake",
                model="fake-image",
                size=size or spec.size,
                status="ready",
            ),
            content=_png(),
        )


class FakeStorage:
    def __init__(self, *, fail_put: bool = False) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.fail_put = fail_put

    def put(self, key: str, content: bytes, content_type: str) -> None:
        if self.fail_put:
            raise StorageWriteError()
        self.objects[key] = (content, content_type)

    def get(self, key: str) -> bytes:
        return self.objects[key][0]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def exists(self, key: str) -> bool:
        return key in self.objects


class FailingStorage(FakeStorage):
    def put(self, key: str, content: bytes, content_type: str) -> None:
        raise StorageWriteError()


class RecordingSink:
    def __init__(self) -> None:
        self.thoughts: list[Thought] = []

    def emit(self, thought: Thought) -> None:
        self.thoughts.append(thought)


def _settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **overrides)


def _runtime(
    model: Any | None = None,
    *,
    provider: Any | None = None,
    storage: Any | None = None,
    **overrides: Any,
) -> tuple[BlogRuntime, RecordingSink]:
    sink = RecordingSink()
    settings = overrides.pop("settings", _settings())
    runtime = BlogRuntime(
        settings=settings,
        model=model or FakeModel(),
        trace=sink,
        image_provider=provider,
        storage=storage,
        **overrides,
    )
    return runtime, sink


def _plan_dict(**overrides: Any) -> dict[str, Any]:
    from app.blog.schemas import BlogPlan

    values: dict[str, Any] = {
        "title": "Data Quality for Revenue Teams",
        "slug": "data-quality-for-revenue-teams",
        "audience": "revenue leaders",
        "tone": "analytical",
        "target_word_count": 600,
        "sections": [
            {
                "id": "introduction",
                "heading": "Introduction",
                "purpose": "Set context.",
                "target_words": 120,
                "key_points": ["Context"],
            },
            {
                "id": "why-it-matters",
                "heading": "Why It Matters",
                "purpose": "Explain impact.",
                "target_words": 200,
                "key_points": ["Impact"],
                "requires_image": True,
                "image_intent": "a diagram of data flow",
            },
            {
                "id": "references",
                "heading": "References",
                "purpose": "List sources.",
                "target_words": 80,
                "key_points": ["Sources"],
                "requires_image": True,
                "image_intent": "source list",
            },
            {
                "id": "conclusion",
                "heading": "Conclusion",
                "purpose": "Close.",
                "target_words": 200,
                "key_points": ["Takeaways"],
            },
        ],
        "image_required": True,
        "image_policy": "cover_and_inline",
    }
    values.update(overrides)
    return BlogPlan.model_validate(values).model_dump(mode="json")


def _brief(**overrides: Any) -> dict[str, Any]:
    values = {
        "topic": "Data quality for revenue teams",
        "audience": "revenue leaders",
        "tone": "analytical",
        "image_mode": "auto",
    }
    values.update(overrides)
    return values


_MARKDOWN = (
    "# Data Quality for Revenue Teams\n\n"
    "## Introduction\n\nRevenue teams rely on trustworthy information.\n\n"
    "## Why It Matters\n\nPoor records slow handoffs and reduce confidence.\n\n"
    "## References\n\nSource one and source two.\n\n"
    "## Conclusion\n\nClear ownership keeps improvements sustainable.\n"
)


def _merged(markdown: str = _MARKDOWN) -> dict[str, Any]:
    return MergedDraft(
        title="Data Quality for Revenue Teams",
        markdown=markdown,
        section_ids=["introduction", "why-it-matters", "references", "conclusion"],
    ).model_dump(mode="json")


def _spec(
    spec_id: str, role: str = "inline", section_id: str | None = "why-it-matters"
) -> dict[str, Any]:
    return ImageSpec(
        id=spec_id,
        role=role,  # type: ignore[arg-type]
        section_id=section_id,
        anchor="## Why It Matters" if role == "inline" else None,
        prompt="An abstract editorial illustration about revenue data flow",
        alt_text="Abstract data flow illustration",
        caption="Clean data supports confident decisions.",
    ).model_dump(mode="json")


def _state(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "brief": _brief(),
        "plan": _plan_dict(),
        "merged": _merged(),
        "image_plan": None,
        "images": [],
        "owner_id": "owner-1",
        "document_id": "doc-1",
        "task_id": "task-1",
        "warnings": [],
    }
    values.update(overrides)
    return values


def _image_plan(specs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    specs = specs if specs is not None else [_spec("img-1"), _spec("img-cover", "cover", None)]
    return ImagePlan(required=True, rationale="Two images add value.", images=[]).model_dump(
        mode="json"
    ) | {"images": specs}


def test_decider_enforces_cap_policy_and_one_inline_per_section() -> None:
    outcomes = {
        "ImagePlan": {
            "required": True,
            "rationale": "Images help explain the topic.",
            "images": [
                _spec("cover-1", "cover", None),
                _spec("inline-1", "inline", "why-it-matters"),
                _spec("inline-2", "inline", "why-it-matters"),
                _spec("inline-3", "inline", "references"),
            ],
        }
    }
    runtime, sink = _runtime(
        FakeModel(outcomes),
        provider=FakeImageProvider(),
        settings=_settings(blog_image_max_per_blog=2),
    )

    result = build_image_decider_node(runtime)(_state())

    plan = ImagePlan.model_validate(result["image_plan"])
    assert result["warnings"] == []
    assert plan.required is True
    assert [spec.id for spec in plan.images] == ["cover-1", "inline-1"]
    assert [spec.role for spec in plan.images] == ["cover", "inline"]
    assert plan.images[1].anchor == "## Why It Matters"
    assert all(spec.section_id != "references" for spec in plan.images)
    assert any(
        thought.node == "image_decider" and thought.status == "completed"
        for thought in sink.thoughts
    )


def test_decider_drops_inline_images_without_a_real_planned_section() -> None:
    outcomes = {
        "ImagePlan": {
            "required": True,
            "rationale": "Images help explain the topic.",
            "images": [
                _spec("cover-1", "cover", None),
                _spec("inline-missing", "inline", "not-in-plan"),
                _spec("inline-no-section", "inline", None),
            ],
        }
    }
    runtime, _ = _runtime(
        FakeModel(outcomes),
        provider=FakeImageProvider(),
        settings=_settings(blog_image_max_per_blog=3),
    )

    result = build_image_decider_node(runtime)(_state())

    plan = ImagePlan.model_validate(result["image_plan"])
    assert [spec.id for spec in plan.images] == ["cover-1"]
    assert all(spec.role == "cover" for spec in plan.images)


def test_decider_falls_back_deterministically_on_model_failure() -> None:
    runtime, _ = _runtime(
        FakeModel(fail_names={"ImagePlan"}),
        provider=FakeImageProvider(),
    )

    result = build_image_decider_node(runtime)(_state())

    plan = ImagePlan.model_validate(result["image_plan"])
    assert result["warnings"] == [DECIDER_UNAVAILABLE]
    assert plan.required is True
    assert plan.images[0].role == "cover"
    assert {spec.section_id for spec in plan.images if spec.role == "inline"} == {"why-it-matters"}


def test_decider_uses_the_plan_without_a_finished_draft() -> None:
    runtime, _ = _runtime(FakeModel(fail_names={"ImagePlan"}), provider=FakeImageProvider())

    result = build_image_decider_node(runtime)(_state(merged=None))

    plan = ImagePlan.model_validate(result["image_plan"])
    assert plan.required is True
    assert {spec.section_id for spec in plan.images if spec.role == "inline"} == {"why-it-matters"}
    assert all(
        "a diagram of data flow" in spec.prompt for spec in plan.images if spec.role == "inline"
    )


def test_decider_skips_model_when_images_are_disabled() -> None:
    no_provider_model = FakeModel()
    no_provider, _ = _runtime(no_provider_model, provider=None)
    result = build_image_decider_node(no_provider)(_state())
    assert result["warnings"] == [IMAGE_PROVIDER_UNAVAILABLE]
    assert ImagePlan.model_validate(result["image_plan"]).required is False
    assert no_provider_model.calls == []

    text_only_model = FakeModel()
    text_only, _ = _runtime(text_only_model, provider=FakeImageProvider())
    result = build_image_decider_node(text_only)(_state(brief=_brief(image_mode="never")))
    assert result["warnings"] == []
    assert ImagePlan.model_validate(result["image_plan"]).required is False
    assert text_only_model.calls == []


def test_prompt_node_refines_text_and_injects_safety_negative() -> None:
    model = FakeModel(
        {
            "RefinedImageSet": {
                "images": [
                    {
                        "id": "img-1",
                        "prompt": "A refined abstract illustration of data flow",
                        "alt_text": "Flowing records",
                        "caption": "Reliable records speed decisions.",
                    }
                ]
            }
        }
    )
    runtime, sink = _runtime(model)

    result = build_image_prompt_node(runtime)(_state(image_plan=_image_plan([_spec("img-1")])))

    plan = ImagePlan.model_validate(result["image_plan"])
    assert result["warnings"] == []
    assert plan.images[0].prompt == "A refined abstract illustration of data flow"
    assert "real people" in (plan.images[0].negative_prompt or "").lower()
    assert "logos" in (plan.images[0].negative_prompt or "").lower()
    assert plan.images[0].alt_text == "Flowing records"
    assert any(thought.node == "image_prompts" for thought in sink.thoughts)


def test_prompt_node_falls_back_and_warns_on_model_failure() -> None:
    runtime, _ = _runtime(FakeModel(fail_names={"RefinedImageSet"}))
    image_plan = _image_plan([_spec("img-1")])

    result = build_image_prompt_node(runtime)(_state(image_plan=image_plan))

    assert result["warnings"] == [PROMPT_REFINEMENT_UNAVAILABLE]
    assert result["image_plan"] == image_plan


def test_generate_stores_ready_images_with_deterministic_order() -> None:
    provider = FakeImageProvider()
    storage = FakeStorage()
    specs = [_spec("img-cover", "cover", None), _spec("img-1")]
    runtime, sink = _runtime(provider=provider, storage=storage)

    result = build_image_generate_node(runtime)(_state(image_plan=_image_plan(specs)))

    images = [GeneratedImage.model_validate(item) for item in result["images"]]
    assert result["warnings"] == []
    assert [image.spec_id for image in images] == ["img-cover", "img-1"]
    assert all(image.status == "ready" and image.image_id for image in images)
    assert all(image.storage_path and image.storage_path in storage.objects for image in images)
    assert provider.calls == ["img-cover", "img-1"]
    assert sum(1 for thought in sink.thoughts if thought.node == "image_generate") >= 3


def test_generate_marks_the_image_branch_complete_on_every_path() -> None:
    runtime, _ = _runtime()
    result = build_image_generate_node(runtime)(_state(image_plan=ImagePlan(required=False)))
    assert result["images_ready"] is True


def test_wait_polls_until_the_generation_branch_is_complete() -> None:
    runtime, sink = _runtime()

    waiting = build_image_wait_node(runtime)(_state())
    ready = build_image_wait_node(runtime)(
        _state(images_ready=True, image_wait_ticks=waiting["image_wait_ticks"])
    )

    assert waiting == {"image_wait_ticks": 1}
    assert ready == {}
    assert any(
        thought.node == "image_wait" and thought.status == "running" for thought in sink.thoughts
    )
    assert any(
        thought.node == "image_wait" and thought.status == "completed" for thought in sink.thoughts
    )


def test_generate_reuses_images_already_saved_in_the_checkpoint() -> None:
    provider = FakeImageProvider()
    storage = FakeStorage()
    specs = [_spec("img-cover", "cover", None), _spec("img-1")]
    image_plan = _image_plan(specs)
    runtime, sink = _runtime(provider=provider, storage=storage)

    first = build_image_generate_node(runtime)(_state(image_plan=image_plan))
    calls_after_first = list(provider.calls)
    second = build_image_generate_node(runtime)(
        _state(image_plan=image_plan, images=first["images"])
    )

    assert "images" not in second
    assert provider.calls == calls_after_first
    assert any(
        thought.node == "image_generate" and thought.metadata.get("reused") is True
        for thought in sink.thoughts
    )


def test_pause_during_image_pool_stops_before_narrating_results() -> None:
    pause = threading.Event()

    class PausingProvider(FakeImageProvider):
        def generate(self, spec: ImageSpec, *, size: str | None = None) -> ImageRender:
            render = super().generate(spec, size=size)
            pause.set()
            return render

    provider = PausingProvider()
    runtime, sink = _runtime(provider=provider, storage=FakeStorage(), cancel_event=pause)

    with pytest.raises(BlogCancelled):
        build_image_generate_node(runtime)(_state(image_plan=_image_plan([_spec("img-1")])))

    assert provider.calls == ["img-1"]
    assert not any(
        thought.node == "image_generate" and thought.status == "completed"
        for thought in sink.thoughts
    )


def test_generate_records_provider_and_storage_failures() -> None:
    provider = FakeImageProvider(fail_ids={"img-fail"})
    storage = FakeStorage()
    specs = [_spec("img-fail"), _spec("img-ok")]
    runtime, _ = _runtime(provider=provider, storage=storage)

    result = build_image_generate_node(runtime)(_state(image_plan=_image_plan(specs)))

    images = {item["spec_id"]: GeneratedImage.model_validate(item) for item in result["images"]}
    assert images["img-fail"].status == "failed"
    assert images["img-ok"].status == "ready"
    assert IMAGE_GENERATION_FAILED in result["warnings"]


def test_generate_surfaces_a_stable_invalid_size_warning() -> None:
    class InvalidSizeProvider(FakeImageProvider):
        def generate(self, spec: ImageSpec, *, size: str | None = None) -> ImageRender:
            self.calls.append(spec.id)
            return ImageRender(
                image=GeneratedImage(
                    spec_id=spec.id,
                    role=spec.role,
                    status="failed",
                    error="IMAGE_INVALID_SIZE",
                ),
                content=None,
            )

    runtime, _ = _runtime(provider=InvalidSizeProvider(), storage=FakeStorage())

    result = build_image_generate_node(runtime)(_state(image_plan=_image_plan([_spec("img-1")])))

    assert result["warnings"] == ["IMAGE_INVALID_SIZE"]


def test_generate_warns_when_storage_is_unavailable() -> None:
    runtime, _ = _runtime(provider=FakeImageProvider(), storage=None)

    result = build_image_generate_node(runtime)(_state(image_plan=_image_plan([_spec("img-1")])))

    image = GeneratedImage.model_validate(result["images"][0])
    assert result["warnings"] == [IMAGE_STORAGE_UNAVAILABLE]
    assert image.status == "failed"
    assert image.storage_path is None


def test_generate_warns_when_storage_write_fails() -> None:
    runtime, _ = _runtime(provider=FakeImageProvider(), storage=FailingStorage())

    result = build_image_generate_node(runtime)(_state(image_plan=_image_plan([_spec("img-1")])))

    image = GeneratedImage.model_validate(result["images"][0])
    assert result["warnings"] == [IMAGE_STORAGE_UNAVAILABLE]
    assert image.status == "failed"
    assert image.storage_path is None
    assert image.image_id is None


def test_generate_passes_through_when_not_required() -> None:
    provider = FakeImageProvider()
    runtime, _ = _runtime(provider=provider)
    state = _state(image_plan=ImagePlan(required=False).model_dump(mode="json"))

    result = build_image_generate_node(runtime)(state)

    assert result == {"images_ready": True}
    assert provider.calls == []


def test_place_images_inserts_blocks_once_at_anchors() -> None:
    cover_id, inline_id, failed_id = str(uuid4()), str(uuid4()), str(uuid4())
    images = [
        GeneratedImage(
            spec_id="cover",
            role="cover",
            status="ready",
            image_id=cover_id,
            caption="A cover caption",
        ),
        GeneratedImage(
            spec_id="inline",
            role="inline",
            section_id="why-it-matters",
            anchor="## Why It Matters",
            status="ready",
            image_id=inline_id,
            alt_text="Data flow",
            caption="Flow caption",
        ),
        GeneratedImage(spec_id="failed", role="inline", status="failed", image_id=failed_id),
    ]

    markdown, placed = place_images(_MARKDOWN, images)

    assert placed == [cover_id, inline_id]
    assert markdown.count(f"blog-media://{cover_id}") == 1
    assert markdown.count(f"blog-media://{inline_id}") == 1
    assert f"blog-media://{failed_id}" not in markdown
    assert "*Flow caption*" in markdown
    again, placed_again = place_images(markdown, images)
    assert again == markdown
    assert placed_again == []


def test_place_images_skips_generated_navigation_and_source_sections() -> None:
    toc_id, ref_id = str(uuid4()), str(uuid4())
    images = [
        GeneratedImage(
            spec_id="inline-toc",
            role="inline",
            section_id="toc",
            anchor="## Table of Contents",
            status="ready",
            image_id=toc_id,
        ),
        GeneratedImage(
            spec_id="inline-refs",
            role="inline",
            section_id="references",
            anchor="## References",
            status="ready",
            image_id=ref_id,
        ),
    ]

    markdown, placed = place_images(_MARKDOWN, images)

    assert placed == []
    assert f"blog-media://{toc_id}" not in markdown
    assert f"blog-media://{ref_id}" not in markdown


def test_place_node_updates_merged_and_flags_cover_fallback() -> None:
    inline_id = str(uuid4())
    images = [
        GeneratedImage(
            spec_id="img-1",
            role="inline",
            section_id="why-it-matters",
            anchor="## Why It Matters",
            status="ready",
            image_id=inline_id,
        )
    ]
    image_plan = _image_plan([_spec("img-cover", "cover", None)])
    runtime, sink = _runtime()

    result = build_image_place_node(runtime)(
        _state(image_plan=image_plan, images=[item.model_dump(mode="json") for item in images])
    )

    assert result["warnings"] == [IMAGE_COVER_FALLBACK]
    assert f"blog-media://{inline_id}" in result["merged"]["markdown"]
    assert any(thought.node == "image_place" for thought in sink.thoughts)


def test_select_cover_image_prefers_cover_then_falls_back() -> None:
    inline = GeneratedImage(spec_id="i", role="inline", status="ready", image_id="i-1")
    cover = GeneratedImage(spec_id="c", role="cover", status="ready", image_id="c-1")
    failed = GeneratedImage(spec_id="f", role="cover", status="failed")

    assert select_cover_image([inline, cover]) == cover
    assert select_cover_image([failed, inline]) == inline
    assert select_cover_image([failed]) is None


def test_full_image_pipeline_with_fakes_produces_json_safe_state() -> None:
    model = FakeModel(
        {
            "ImagePlan": {
                "required": True,
                "rationale": "A cover and one inline image help readers.",
                "images": [
                    _spec("img-cover", "cover", None),
                    _spec("img-1", "inline", "why-it-matters"),
                ],
            },
            "RefinedImageSet": {
                "images": [
                    {
                        "id": "img-cover",
                        "prompt": "A refined abstract cover illustration",
                        "alt_text": "Cover art",
                        "caption": "Overview",
                    },
                    {
                        "id": "img-1",
                        "prompt": "A refined abstract data flow illustration",
                        "alt_text": "Flow art",
                        "caption": "Why data matters",
                    },
                ]
            },
        }
    )
    provider = FakeImageProvider()
    storage = FakeStorage()
    runtime, sink = _runtime(model, provider=provider, storage=storage)
    state = _state()

    state.update(build_image_decider_node(runtime)(state))
    state.update(build_image_prompt_node(runtime)(state))
    state.update(build_image_generate_node(runtime)(state))
    state.update(build_image_place_node(runtime)(state))

    assert state["warnings"] == []
    assert len(state["images"]) == 2
    assert all(item["status"] == "ready" for item in state["images"])
    assert "blog-media://" in state["merged"]["markdown"]
    assert {thought.node for thought in sink.thoughts} == {
        "image_decider",
        "image_prompts",
        "image_generate",
        "image_place",
    }
    assert json.loads(json.dumps(state))["merged"]["title"]
