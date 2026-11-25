"""Shared runtime contract for blog graph nodes.

Nodes receive their dependencies through :class:`BlogRuntime` instead of
reaching for global settings, models, or clients. That keeps every node
testable with fakes and makes the Phase 4 orchestration the only place that
decides which real adapters are used.

``BlogRuntime`` is built once per run and shared by parallel workers, so the
trace sink must be thread-safe.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from sqlalchemy.orm import Session

from ...config.settings import Settings
from ...services.storage import StorageAdapter
from ..cache import BlogCache
from ..cancellation import BlogCancelled
from ..state import BlogGraphState
from ..tools.images import ImageProvider
from ..tools.tavily import TavilySearchClient

TraceStatus = Literal["running", "completed", "failed", "warning"]
BlogNode = Callable[[BlogGraphState], dict[str, Any]]


@dataclass(frozen=True, slots=True)
class Thought:
    """One user-visible trace line emitted by a node.

    Phase 4 persists these as ``agent_thoughts`` rows and broadcasts them over
    SSE, so the payload must stay JSON-safe.
    """

    node: str
    status: TraceStatus
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "node": self.node,
            "status": self.status,
            "message": self.message,
            "metadata": dict(self.metadata),
        }


class TraceSink(Protocol):
    """Where nodes send their activity trace."""

    def emit(self, thought: Thought) -> None:
        """Record one trace line. Implementations must never raise."""


class NullTraceSink:
    """Discards trace lines; used by tests and direct graph invocation."""

    def emit(self, thought: Thought) -> None:
        return None


def raise_if_cancelled(runtime: BlogRuntime) -> None:
    """Stop a node promptly when the user has requested a stop."""

    event: threading.Event | None = runtime.cancel_event
    if event is not None and event.is_set():
        raise BlogCancelled("Stopped by you.")


@dataclass(frozen=True, slots=True)
class BlogRuntime:
    """Everything a node may need for one run."""

    settings: Settings
    model: Any
    trace: TraceSink = field(default_factory=NullTraceSink)
    tavily: TavilySearchClient | None = None
    image_provider: ImageProvider | None = None
    cache: BlogCache | None = None
    storage: StorageAdapter | None = None
    session: Session | None = None
    cancel_event: threading.Event | None = None


__all__ = [
    "BlogNode",
    "BlogRuntime",
    "NullTraceSink",
    "raise_if_cancelled",
    "Thought",
    "TraceSink",
    "TraceStatus",
]
