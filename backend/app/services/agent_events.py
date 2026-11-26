"""Typed live event names and payloads shared by chat and blog agents.

Graph and pipeline nodes store compact metadata on ``agent_thoughts`` rows. The
SSE endpoints use these helpers to replay the same typed event a connected
browser saw live, so a reconnect never loses a query, page, or step narration.
"""

from __future__ import annotations

from typing import Any

from ..db.models import AgentTask, AgentThought

STEP_PHASE = "step"
SEARCH_QUERY_PHASE = "search_query"
SEARCH_RESULT_PHASE = "search_result"
SOURCE_FOUND_PHASE = "source_found"
ARTIFACT_PHASE = "artifact"

THOUGHT_EVENT_BY_PHASE: dict[str, str] = {
    STEP_PHASE: "step",
    SEARCH_QUERY_PHASE: "search_query",
    SEARCH_RESULT_PHASE: "search_result",
    SOURCE_FOUND_PHASE: "source",
    ARTIFACT_PHASE: "artifact",
}

TASK_EVENT = "task"
ETA_EVENT = "eta"


def thought_event_name(metadata: dict[str, Any] | None) -> str:
    """Return the SSE event name for one persisted thought."""

    phase = str((metadata or {}).get("phase") or "")
    return THOUGHT_EVENT_BY_PHASE.get(phase, "thought")


def thought_event_payload(thought: AgentThought) -> dict[str, Any]:
    """Build the durable SSE payload for a persisted thought."""

    metadata = dict(thought.metadata_json or {})
    payload: dict[str, Any] = {
        "type": thought_event_name(metadata),
        "id": str(thought.id),
        "task_id": str(thought.task_id),
        "thought_type": thought.thought_type,
        "content": thought.content,
        "metadata": metadata,
        "created_at": thought.created_at.isoformat(),
    }
    artifact = metadata.get("artifact")
    if isinstance(artifact, dict):
        payload["artifact"] = artifact
    return payload


def eta_payload(task: AgentTask) -> dict[str, Any]:
    """Build the bounded, deterministic ETA event payload."""

    from .task_estimates import task_estimate

    estimate = task_estimate(task)
    return {
        "type": ETA_EVENT,
        "task_id": str(task.id),
        "status": task.status,
        "progress_percent": task.progress_percent,
        "current_step": task.current_step,
        **estimate,
    }


__all__ = [
    "ARTIFACT_PHASE",
    "ETA_EVENT",
    "SEARCH_QUERY_PHASE",
    "SEARCH_RESULT_PHASE",
    "SOURCE_FOUND_PHASE",
    "STEP_PHASE",
    "TASK_EVENT",
    "THOUGHT_EVENT_BY_PHASE",
    "eta_payload",
    "thought_event_name",
    "thought_event_payload",
]
