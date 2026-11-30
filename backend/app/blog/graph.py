"""LangGraph assembly for the blog generation run.

The graph wires the small, individually-tested nodes into one deterministic
pipeline. Every node is built from a single :class:`BlogRuntime`, so a full
fake run needs no network, no global clients, and no real database.

The only graph-specific logic lives here:

* routing after the router (research vs. direct),
* the ``Send`` fan-out from dispatch,
* the bounded quality repair loop (drop the stale drafts for failing sections
  with ``Overwrite``, then re-run only those workers),
* the parallel post-plan branches (section writers and image planning start
  together, then join through a short wait loop before image placement).
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Overwrite, Send

from .nodes import BlogNode, BlogRuntime, Thought, raise_if_cancelled
from .nodes.dispatch import WORKER_NODE, build_dispatch_node, dispatch_sections
from .nodes.finalize import build_finalize_node
from .nodes.images import (
    build_image_decider_node,
    build_image_generate_node,
    build_image_place_node,
    build_image_prompt_node,
    build_image_wait_node,
)
from .nodes.merge import build_merge_node
from .nodes.orchestrator import build_orchestrator_node
from .nodes.quality import build_quality_node, route_after_quality
from .nodes.reduce import build_reduce_node
from .nodes.research import build_research_node
from .nodes.router import build_router_node
from .nodes.seo import build_seo_node
from .nodes.workers import build_write_section_node
from .schemas import SectionTask
from .state import BlogGraphState

logger = logging.getLogger(__name__)

REPAIR_NODE = "repair_dispatch"


def _cancellable(runtime: BlogRuntime, build: Any) -> BlogNode:
    """Wrap a node so a stop request is checked before its work begins."""

    node = build(runtime)

    def guarded(state: BlogGraphState) -> dict[str, Any]:
        raise_if_cancelled(runtime)
        return node(state)

    return guarded


def route_after_router(state: BlogGraphState) -> str:
    """Send research briefs through Tavily; everything else goes straight to planning."""

    return "research" if state.get("mode") == "research" else "direct"


def fanout_after_plan(state: BlogGraphState) -> list[str]:
    """Start writing sections and planning images from the same outline.

    Image prompts come from ``SectionPlan.requires_image`` and ``image_intent``,
    so generation no longer waits for the finished draft. Both branches join at
    ``image_place``, which only inserts images the writer actually produced.
    """

    del state
    return ["dispatch", "image_decider"]


def fanout_after_quality(state: BlogGraphState) -> list[str]:
    """Repair first, otherwise finish the text-only editor branch.

    Images are already planned and generated in parallel with writing, so SEO
    is the only post-quality editor. Repair must stay exclusive: it regenerates
    sections and passes through merge again, which would make SEO stale.
    """

    return [REPAIR_NODE] if route_after_quality(state) == "repair" else ["seo"]


def route_after_image_wait(state: BlogGraphState) -> str:
    """Place images only after the parallel generation branch has finished."""

    return "place" if state.get("images_ready") is True else "wait"


def dispatch_repair_sections(state: BlogGraphState) -> list[Send]:
    """Return one ``Send`` per section the quality node asked to repair."""

    tasks = state.get("section_tasks") or []
    repair_ids = {
        section_id
        for section_id in (state.get("repair_sections") or [])
        if isinstance(section_id, str)
    }
    sends: list[Send] = []
    for raw in tasks:
        task = (
            raw
            if isinstance(raw, dict)
            else SectionTask.model_validate(raw).model_dump(mode="json")
        )
        section = task.get("section") or {}
        section_id = section.get("id") if isinstance(section, dict) else None
        if not repair_ids or section_id in repair_ids:
            sends.append(Send(WORKER_NODE, {"task": task}))
    return sends


def build_repair_dispatch_node(runtime: BlogRuntime) -> BlogNode:
    """Drop stale drafts for repaired sections before the workers run again."""

    def repair_dispatch_node(state: BlogGraphState) -> dict[str, Any]:
        repair_ids = {
            section_id
            for section_id in (state.get("repair_sections") or [])
            if isinstance(section_id, str)
        }
        stale = [
            item
            for item in (state.get("worker_outputs") or [])
            if isinstance(item, dict) and item.get("section_id") not in repair_ids
        ]
        runtime.trace.emit(
            Thought(
                node=REPAIR_NODE,
                status="running",
                message=f"Re-running {len(repair_ids)} section writer(s) for repair.",
                metadata={"sections": sorted(repair_ids)},
            )
        )
        # ``Overwrite`` bypasses the operator.add reducer so reduce() sees the
        # regenerated draft instead of the original one it would pick first.
        return {"worker_outputs": Overwrite(value=stale)}

    return repair_dispatch_node


def build_blog_graph(
    runtime: BlogRuntime,
    *,
    checkpointer: BaseCheckpointSaver | None = None,
    name: str = "blog",
) -> Any:
    """Compile the full blog graph bound to one run's runtime."""

    builder = StateGraph(BlogGraphState)

    builder.add_node("router", _cancellable(runtime, build_router_node))
    builder.add_node("research", _cancellable(runtime, build_research_node))
    builder.add_node("orchestrator", _cancellable(runtime, build_orchestrator_node))
    builder.add_node("dispatch", _cancellable(runtime, build_dispatch_node))
    builder.add_node(WORKER_NODE, _cancellable(runtime, build_write_section_node))
    builder.add_node("reduce", _cancellable(runtime, build_reduce_node))
    builder.add_node("merge", _cancellable(runtime, build_merge_node))
    builder.add_node("quality", _cancellable(runtime, build_quality_node))
    builder.add_node(REPAIR_NODE, _cancellable(runtime, build_repair_dispatch_node))
    builder.add_node("seo", _cancellable(runtime, build_seo_node))
    builder.add_node("image_decider", _cancellable(runtime, build_image_decider_node))
    builder.add_node("image_prompts", _cancellable(runtime, build_image_prompt_node))
    builder.add_node("image_generate", _cancellable(runtime, build_image_generate_node))
    builder.add_node("image_wait", _cancellable(runtime, build_image_wait_node))
    builder.add_node("image_place", _cancellable(runtime, build_image_place_node))
    builder.add_node("finalize", _cancellable(runtime, build_finalize_node))

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        route_after_router,
        {"research": "research", "direct": "orchestrator"},
    )
    builder.add_edge("research", "orchestrator")
    builder.add_conditional_edges("orchestrator", fanout_after_plan, ["dispatch", "image_decider"])
    builder.add_conditional_edges("dispatch", dispatch_sections, [WORKER_NODE])
    builder.add_edge(WORKER_NODE, "reduce")
    builder.add_edge("reduce", "merge")
    builder.add_edge("merge", "quality")
    builder.add_conditional_edges("quality", fanout_after_quality, [REPAIR_NODE, "seo"])
    builder.add_conditional_edges(REPAIR_NODE, dispatch_repair_sections, [WORKER_NODE])
    builder.add_edge("image_decider", "image_prompts")
    builder.add_edge("image_prompts", "image_generate")
    builder.add_edge("image_generate", END)
    builder.add_edge("seo", "image_wait")
    builder.add_conditional_edges(
        "image_wait", route_after_image_wait, {"wait": "image_wait", "place": "image_place"}
    )
    builder.add_edge("image_place", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer, name=name)


__all__ = [
    "REPAIR_NODE",
    "build_blog_graph",
    "build_repair_dispatch_node",
    "dispatch_repair_sections",
    "fanout_after_plan",
    "fanout_after_quality",
    "route_after_image_wait",
    "route_after_router",
]
