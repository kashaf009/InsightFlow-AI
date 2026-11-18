"""Dispatch node and Send edge for section fan-out.

The orchestrator produces an ordered plan and pre-built ``SectionTask`` records.
Dispatch makes that fan-out explicit: it records the number of workers in the
trace, stores the task list in state, and returns one LangGraph ``Send`` per
section so every worker runs with its own payload.
"""

from __future__ import annotations

from typing import Any

from langgraph.types import Send

from ..schemas import SectionTask
from ..state import BlogGraphState
from . import BlogNode, BlogRuntime, Thought

WORKER_NODE = "write_section"


def build_dispatch_node(runtime: BlogRuntime) -> BlogNode:
    """Return the dispatch node bound to one run's runtime."""

    def dispatch_node(state: BlogGraphState) -> dict[str, Any]:
        tasks = [SectionTask.model_validate(task) for task in (state.get("section_tasks") or [])]
        runtime.trace.emit(
            Thought(
                node="dispatch",
                status="completed",
                message=f"Dispatching {len(tasks)} section writers.",
                metadata={"sections": len(tasks)},
            )
        )
        return {"section_tasks": [task.model_dump(mode="json") for task in tasks]}

    return dispatch_node


def dispatch_sections(state: BlogGraphState) -> list[Send]:
    """Return one Send per planned section."""

    tasks = state.get("section_tasks") or []
    sends: list[Send] = []
    for raw in tasks:
        task = (
            raw
            if isinstance(raw, dict)
            else SectionTask.model_validate(raw).model_dump(mode="json")
        )
        sends.append(Send(WORKER_NODE, {"task": task}))
    return sends


__all__ = ["WORKER_NODE", "build_dispatch_node", "dispatch_sections"]
