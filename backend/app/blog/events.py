"""Shared names for the blog agent's live event protocol.

Graph nodes store compact metadata on ``agent_thoughts`` rows. The SSE endpoint
uses these names to replay the same typed events a connected browser saw live,
so a reconnect never loses search or step narration.
"""

from __future__ import annotations

from typing import Any

SEARCH_QUERY_PHASE = "search_query"
SEARCH_RESULT_PHASE = "search_result"
SOURCE_FOUND_PHASE = "source_found"
STEP_PHASE = "step"

THOUGHT_EVENT_BY_PHASE: dict[str, str] = {
    SEARCH_QUERY_PHASE: "search_query",
    SEARCH_RESULT_PHASE: "search_result",
    SOURCE_FOUND_PHASE: "source",
    STEP_PHASE: "step",
}


def thought_event_name(metadata: dict[str, Any] | None) -> str:
    """Return the SSE event name for one persisted thought."""

    phase = str((metadata or {}).get("phase") or "")
    return THOUGHT_EVENT_BY_PHASE.get(phase, "thought")


__all__ = [
    "SEARCH_QUERY_PHASE",
    "SEARCH_RESULT_PHASE",
    "SOURCE_FOUND_PHASE",
    "STEP_PHASE",
    "thought_event_name",
]
