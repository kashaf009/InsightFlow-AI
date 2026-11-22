"""LangGraph assembly for the blog generation run.

The graph wires the small, individually-tested nodes into one deterministic
pipeline. Every node is built from a single :class:`BlogRuntime`, so a full
fake run needs no network, no global clients, and no real database.

The only graph-specific logic lives here:

* routing after the router (research vs. direct),
* the ``Send`` fan-out from dispatch,
* the bounded quality repair loop (drop the stale drafts for failing sections
  with ``Overwrite``, then re-run only those workers),
* the parallel post-quality editors (SEO and image planning read the same
  settled draft, so they run in one superstep and join before prompt writing).
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Overwrite, Send

from .nodes import BlogNode, BlogRuntime, Thought
from .nodes.dispatch import WORKER_NODE, build_dispatch_node, dispatch_sections
from .nodes.finalize import build_finalize_node
from .nodes.images import (
    build_image_decider_node,
    build_image_generate_node,
    build_image_place_node,
    build_image_prompt_node,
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


def route_after_router(state: BlogGraphState) -> str:
    """Send research briefs through Tavily; everything else goes straight to planning."""

    return "research" if state.get("mode") == "research" else "direct"


def fanout_after_quality(state: BlogGraphState) -> list[str]:
    """Repair first, otherwise run the independent editors in parallel.

    SEO metadata and the image plan both read the final merged draft and do not
    depend on each other, so they can share a superstep. Repair must stay
    exclusive: it regenerates sections and passes through merge again, which
    would make any editor output stale.
    """

    return [REPAIR_NODE] if route_after_quality(state) == "repair" else ["seo", "image_decider"]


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

    builder.add_node("router", build_router_node(runtime))
    builder.add_node("research", build_research_node(runtime))
    builder.add_node("orchestrator", build_orchestrator_node(runtime))
    builder.add_node("dispatch", build_dispatch_node(runtime))
    builder.add_node(WORKER_NODE, build_write_section_node(runtime))
    builder.add_node("reduce", build_reduce_node(runtime))
    builder.add_node("merge", build_merge_node(runtime))
    builder.add_node("quality", build_quality_node(runtime))
    builder.add_node(REPAIR_NODE, build_repair_dispatch_node(runtime))
    builder.add_node("seo", build_seo_node(runtime))
    builder.add_node("image_decider", build_image_decider_node(runtime))
    builder.add_node("image_prompts", build_image_prompt_node(runtime))
    builder.add_node("image_generate", build_image_generate_node(runtime))
    builder.add_node("image_place", build_image_place_node(runtime))
    builder.add_node("finalize", build_finalize_node(runtime))

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        route_after_router,
        {"research": "research", "direct": "orchestrator"},
    )
    builder.add_edge("research", "orchestrator")
    builder.add_edge("orchestrator", "dispatch")
    builder.add_conditional_edges("dispatch", dispatch_sections, [WORKER_NODE])
    builder.add_edge(WORKER_NODE, "reduce")
    builder.add_edge("reduce", "merge")
    builder.add_edge("merge", "quality")
    builder.add_conditional_edges(
        "quality",
        fanout_after_quality,
        [REPAIR_NODE, "seo", "image_decider"],
    )
    builder.add_conditional_edges(REPAIR_NODE, dispatch_repair_sections, [WORKER_NODE])
    builder.add_edge("seo", "image_prompts")
    builder.add_edge("image_decider", "image_prompts")
    builder.add_edge("image_prompts", "image_generate")
    builder.add_edge("image_generate", "image_place")
    builder.add_edge("image_place", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer, name=name)


__all__ = [
    "REPAIR_NODE",
    "build_blog_graph",
    "build_repair_dispatch_node",
    "dispatch_repair_sections",
    "fanout_after_quality",
    "route_after_router",
]
