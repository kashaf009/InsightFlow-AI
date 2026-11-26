"""Deterministic progress estimates for live agent task snapshots."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..db.models import AgentTask

BASELINE_TOTAL_SECONDS = 90
MIN_TOTAL_SECONDS = 30
MAX_TOTAL_SECONDS = 600
TERMINAL_STATUSES = {"completed", "failed", "cancelled"}
PAUSED_STATUSES = {"paused", "stopped"}


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def task_started_at(task: AgentTask) -> datetime | None:
    """Return a timezone-aware start time suitable for API responses."""

    return _aware(task.started_at)


def task_estimate(task: AgentTask, *, now: datetime | None = None) -> dict[str, Any]:
    """Return a bounded ETA without making a provider call."""

    if task.status in TERMINAL_STATUSES:
        return {
            "estimated_remaining_seconds": 0,
            "estimated_total_seconds": 0,
            "estimate_range_label": "Done",
        }
    if task.status in PAUSED_STATUSES:
        return {
            "estimated_remaining_seconds": 0,
            "estimated_total_seconds": 0,
            "estimate_range_label": task.status.capitalize(),
        }

    current = _aware(now) or datetime.now(UTC)
    started = _aware(task.started_at)
    progress = max(0, min(100, int(task.progress_percent or 0)))
    elapsed = max(0.0, (current - started).total_seconds()) if started else 0.0

    if progress > 0 and elapsed > 0:
        observed_total = elapsed / (progress / 100)
        total = round(
            min(
                MAX_TOTAL_SECONDS,
                max(MIN_TOTAL_SECONDS, 0.6 * BASELINE_TOTAL_SECONDS + 0.4 * observed_total),
            )
        )
    else:
        total = BASELINE_TOTAL_SECONDS

    remaining = max(0, total - round(elapsed))
    if remaining <= 5:
        label = "Almost done"
    else:
        low = max(1, round(remaining * 0.75))
        high = max(low + 4, round(remaining * 1.25))
        label = f"About {low}–{high}s left"

    return {
        "estimated_remaining_seconds": remaining,
        "estimated_total_seconds": total,
        "estimate_range_label": label,
    }


def task_snapshot(task: AgentTask, *, now: datetime | None = None) -> dict[str, Any]:
    """Return the compact task shape used by SSE and the chat timeline."""

    started = task_started_at(task)
    return {
        "id": str(task.id),
        "status": task.status,
        "progress_percent": task.progress_percent,
        "current_step": task.current_step,
        "completed_steps": list(task.completed_steps or []),
        "step_index": task.step_index,
        "error": task.error_json,
        "started_at": started.isoformat() if started else None,
        **task_estimate(task, now=now),
    }


__all__ = ["task_estimate", "task_snapshot", "task_started_at"]
