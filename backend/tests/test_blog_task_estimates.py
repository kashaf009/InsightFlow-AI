"""Tests for bounded, network-free blog task ETA snapshots."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.blog.task_estimates import task_estimate, task_snapshot


def _task(**overrides: object) -> SimpleNamespace:
    values: dict[str, object] = {
        "id": "11111111-1111-1111-1111-111111111111",
        "status": "running",
        "progress_percent": 0,
        "current_step": "Queued",
        "completed_steps": [],
        "step_index": 0,
        "error_json": None,
        "started_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_pending_task_uses_a_bounded_baseline_estimate() -> None:
    estimate = task_estimate(_task(status="pending"))

    assert estimate["estimated_total_seconds"] == 90
    assert estimate["estimated_remaining_seconds"] == 90
    assert estimate["estimate_range_label"].startswith("About")


def test_running_task_blends_observed_rate_with_baseline() -> None:
    started = datetime.now(UTC) - timedelta(seconds=45)
    estimate = task_estimate(_task(progress_percent=50, started_at=started))

    assert 40 <= estimate["estimated_remaining_seconds"] <= 50
    assert estimate["estimate_range_label"].startswith("About")


def test_naive_start_time_is_normalized() -> None:
    started = datetime.now() - timedelta(seconds=20)

    estimate = task_estimate(_task(progress_percent=25, started_at=started))

    assert estimate["estimated_remaining_seconds"] >= 0


def test_terminal_task_has_no_remaining_time() -> None:
    estimate = task_estimate(_task(status="completed", progress_percent=100))

    assert estimate == {
        "estimated_remaining_seconds": 0,
        "estimated_total_seconds": 0,
        "estimate_range_label": "Done",
    }


def test_task_snapshot_includes_progress_and_eta() -> None:
    snapshot = task_snapshot(_task())

    assert snapshot["current_step"] == "Queued"
    assert snapshot["progress_percent"] == 0
    assert "estimate_range_label" in snapshot
    assert "started_at" in snapshot
