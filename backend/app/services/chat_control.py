"""Thread-safe pause/stop signals for running chat tasks.

Chat tasks run in a worker thread, so the fast path uses ``threading.Event``.
The durable ``AgentTask.status`` remains the source of truth across workers and
restarts; these signals only let an active worker observe a request before its
next stage boundary.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from uuid import UUID


@dataclass
class ChatControlEvents:
    pause: threading.Event = field(default_factory=threading.Event)
    stop: threading.Event = field(default_factory=threading.Event)


_events: dict[str, ChatControlEvents] = {}
_guard = threading.Lock()


class ChatPaused(RuntimeError):
    """Raised inside a chat worker when the user pauses a task."""


class ChatStopped(RuntimeError):
    """Raised inside a chat worker when the user stops a task."""


def _key(task_id: UUID | str) -> str:
    return str(task_id)


def register(task_id: UUID | str) -> ChatControlEvents:
    """Return the reusable control events for one task."""

    key = _key(task_id)
    with _guard:
        events = _events.get(key)
        if events is None:
            events = ChatControlEvents()
            _events[key] = events
        return events


def request_pause(task_id: UUID | str) -> None:
    """Signal a worker to pause at its next safe checkpoint."""

    register(task_id).pause.set()


def request_stop(task_id: UUID | str) -> None:
    """Signal a worker to stop at its next safe checkpoint."""

    register(task_id).stop.set()


def is_pause_requested(task_id: UUID | str) -> bool:
    key = _key(task_id)
    with _guard:
        events = _events.get(key)
    return events is not None and events.pause.is_set()


def is_stop_requested(task_id: UUID | str) -> bool:
    key = _key(task_id)
    with _guard:
        events = _events.get(key)
    return events is not None and events.stop.is_set()


def raise_if_requested(task_id: UUID | str) -> None:
    """Raise the control exception with the highest priority."""

    if is_stop_requested(task_id):
        raise ChatStopped()
    if is_pause_requested(task_id):
        raise ChatPaused()


def clear(task_id: UUID | str) -> None:
    key = _key(task_id)
    with _guard:
        events = _events.pop(key, None)
    if events is not None:
        events.pause.clear()
        events.stop.clear()


__all__ = [
    "ChatControlEvents",
    "ChatPaused",
    "ChatStopped",
    "clear",
    "is_pause_requested",
    "is_stop_requested",
    "raise_if_requested",
    "register",
    "request_pause",
    "request_stop",
]
