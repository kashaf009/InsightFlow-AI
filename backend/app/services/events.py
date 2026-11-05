"""Thread-safe in-process fan-out for live agent activity.

Execution events are always persisted first, so a reconnecting client can replay
them from PostgreSQL. This bus only removes the polling delay for clients that
are connected to the same worker. Cross-worker delivery still works because the
SSE endpoint tails persisted events when the queue is quiet.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any
from uuid import UUID

_MAX_QUEUE = 256


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self, conversation_id: UUID | str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=_MAX_QUEUE)
        with self._lock:
            self._subscribers.setdefault(str(conversation_id), set()).add(queue)
        return queue

    def unsubscribe(
        self, conversation_id: UUID | str, queue: asyncio.Queue[dict[str, Any]]
    ) -> None:
        with self._lock:
            queues = self._subscribers.get(str(conversation_id))
            if queues is None:
                return
            queues.discard(queue)
            if not queues:
                self._subscribers.pop(str(conversation_id), None)

    def publish(self, conversation_id: UUID | str, event: dict[str, Any]) -> None:
        with self._lock:
            queues = list(self._subscribers.get(str(conversation_id), ()))
        loop = self._loop
        for queue in queues:
            if loop is not None and loop.is_running():
                try:
                    loop.call_soon_threadsafe(self._put, queue, event)
                except RuntimeError:
                    pass
            else:
                self._put(queue, event)

    @staticmethod
    def _put(queue: asyncio.Queue[dict[str, Any]], event: dict[str, Any]) -> None:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass


event_bus = EventBus()
