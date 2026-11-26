"""Stable artifact descriptors shared by chat SSE, replay, and task state."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC
from typing import Any
from uuid import UUID

from ..schemas.report_content import ReportContent


def report_etag(report_id: UUID | str, content: ReportContent) -> str:
    """Return a stable, content-aware ETag for a report artifact."""

    fingerprint = json.dumps(
        {
            "report_id": str(report_id),
            "version": content.content_version,
            "generated_at": content.generated_at.isoformat(),
            "content": content.model_dump(mode="json"),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:24]
    return f'"{digest}"'


def build_report_artifact(report_id: UUID | str, content: ReportContent) -> dict[str, Any]:
    """Build the durable chat artifact payload for a saved report."""

    generated_at = content.generated_at
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=UTC)
    identifier = str(report_id)
    preview_url = f"/reports/{identifier}"
    return {
        "type": "report",
        "id": identifier,
        "report_id": identifier,
        "version": content.content_version,
        "title": content.title,
        "preview_url": preview_url,
        "url": preview_url,
        "pdf_url": f"/api/v1/reports/{identifier}/pdf",
        "generated_at": generated_at.isoformat(),
        "etag": report_etag(report_id, content),
    }


__all__ = ["build_report_artifact", "report_etag"]
