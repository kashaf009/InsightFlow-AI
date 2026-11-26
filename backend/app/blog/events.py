"""Backward-compatible exports for the shared typed event protocol."""

from __future__ import annotations

from ..services.agent_events import (
    ARTIFACT_PHASE,
    SEARCH_QUERY_PHASE,
    SEARCH_RESULT_PHASE,
    SOURCE_FOUND_PHASE,
    STEP_PHASE,
    THOUGHT_EVENT_BY_PHASE,
    thought_event_name,
)

__all__ = [
    "ARTIFACT_PHASE",
    "SEARCH_QUERY_PHASE",
    "SEARCH_RESULT_PHASE",
    "SOURCE_FOUND_PHASE",
    "STEP_PHASE",
    "THOUGHT_EVENT_BY_PHASE",
    "thought_event_name",
]
