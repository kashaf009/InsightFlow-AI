"""Owner-scoped persistence for redacted analysis step events."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AgentEvent, Project, Run

_EVENT_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_SAFE_TEXT_PATTERN = re.compile(r"^[^\x00-\x08\x0b\x0c\x0e-\x1f\x7f]{0,600}$")
_UNSAFE_VALUE_PATTERN = re.compile(
    r"(?:^/|[A-Za-z]:\\\\|projects/|\.parquet\b|\.csv\b|\.xlsx\b|"
    r"Bearer\s|sk-[A-Za-z0-9]|secret|password)",
    re.IGNORECASE,
)
_UNSAFE_KEYS = frozenset(
    {
        "api_key",
        "content",
        "data",
        "error_detail",
        "event_json",
        "payload",
        "payload_json",
        "raw_rows",
        "rows",
        "stack",
        "storage_path",
        "trace",
        "traceback",
    }
)
_MAX_EVENT_DEPTH = 3
_MAX_EVENT_ITEMS = 20


def sanitize_event_json(value: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Keep only bounded primitives so no row, path, token, or trace is stored."""

    if value is None:
        return None
    sanitized = _sanitize(value, depth=0)
    return sanitized if isinstance(sanitized, dict) else None


def _sanitize(value: Any, *, depth: int) -> Any:
    if depth > _MAX_EVENT_DEPTH:
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        if _UNSAFE_VALUE_PATTERN.search(value):
            return None
        return value if _SAFE_TEXT_PATTERN.fullmatch(value) else None
    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for key, item in list(value.items())[:_MAX_EVENT_ITEMS]:
            if not isinstance(key, str) or not _EVENT_KEY_PATTERN.fullmatch(key):
                continue
            if key in _UNSAFE_KEYS:
                continue
            safe = _sanitize(item, depth=depth + 1)
            if safe is not None and safe != {} and safe != []:
                cleaned[key] = safe
        return cleaned
    if isinstance(value, (list, tuple)):
        items = []
        for item in list(value)[:_MAX_EVENT_ITEMS]:
            safe = _sanitize(item, depth=depth + 1)
            if safe is not None:
                items.append(safe)
        return items
    return None


class AgentEventRepository:
    """Append-only events behind the owning project boundary."""

    @staticmethod
    def add(
        session: Session,
        *,
        run_id: UUID,
        request_id: str | None,
        step_name: str,
        status: str,
        event_json: Mapping[str, Any] | None = None,
    ) -> AgentEvent:
        event = AgentEvent(
            run_id=run_id,
            request_id=(request_id or "")[:100] or None,
            step_name=step_name[:80],
            status=status[:40],
            event_json=sanitize_event_json(event_json),
            created_at=datetime.now(UTC),
        )
        session.add(event)
        session.commit()
        session.refresh(event)
        return event

    @staticmethod
    def list_for_run(
        session: Session,
        *,
        run_id: UUID,
        owner_id: UUID,
    ) -> list[AgentEvent]:
        """Return events only when the run belongs to the caller."""

        run = (
            select(Run.id)
            .join(Project, Project.id == Run.project_id)
            .where(Run.id == run_id, Project.owner_id == owner_id)
        )
        if session.scalar(run) is None:
            return []
        statement = (
            select(AgentEvent)
            .where(AgentEvent.run_id == run_id)
            .order_by(AgentEvent.created_at, AgentEvent.id)
        )
        return list(session.scalars(statement))


__all__ = ["AgentEventRepository", "sanitize_event_json"]
