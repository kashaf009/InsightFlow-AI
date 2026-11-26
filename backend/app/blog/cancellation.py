"""Thread-safe, in-process cancellation signals for running blog tasks.

The database task status remains the durable source of truth across workers.
This registry is the fast path that lets a stop request reach a worker already
inside a LangGraph node without polling the database.
"""

from __future__ import annotations

import threading
from uuid import UUID

_events: dict[str, threading.Event] = {}
_guard = threading.Lock()


class BlogCancelled(RuntimeError):
    """Raised inside a graph run when the user stops generation."""


def _key(task_id: UUID | str) -> str:
    return str(task_id)


def event_for(task_id: UUID | str) -> threading.Event:
    """Return the reusable cancel event for one task."""

    key = _key(task_id)
    with _guard:
        event = _events.get(key)
        if event is None:
            event = threading.Event()
            _events[key] = event
        return event


def request_cancel(task_id: UUID | str) -> bool:
    """Set a task's cancel event; false means no worker is registered yet."""

    key = _key(task_id)
    with _guard:
        event = _events.get(key)
    if event is None:
        return False
    event.set()
    return True


def request_pause(task_id: UUID | str) -> None:
    """Register and set the pause signal, even before a worker registers it."""

    event_for(task_id).set()


def is_cancel_requested(task_id: UUID | str) -> bool:
    key = _key(task_id)
    with _guard:
        event = _events.get(key)
    return event is not None and event.is_set()


def clear_cancel(task_id: UUID | str) -> None:
    key = _key(task_id)
    with _guard:
        event = _events.pop(key, None)
    if event is not None:
        event.clear()


__all__ = [
    "BlogCancelled",
    "clear_cancel",
    "event_for",
    "is_cancel_requested",
    "request_cancel",
    "request_pause",
]
