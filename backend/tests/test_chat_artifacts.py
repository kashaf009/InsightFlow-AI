"""Tests for durable chat artifact descriptors and ETags."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from app.schemas.report_content import ReportContent, ReportSection
from app.services.chat_artifacts import build_report_artifact, report_etag

REPORT_ID = UUID("55555555-5555-4555-8555-555555555555")


def content(*, version: str = "1.0", title: str = "Sales analysis report") -> ReportContent:
    return ReportContent(
        content_version=version,
        title=title,
        generated_at=datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
        project_id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
        dataset_id=UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"),
        dataset_name="Sales",
        executive_summary="Revenue grew.",
        sections=[ReportSection(key="summary", title="Summary", paragraphs=["Revenue grew."])],
    )


def test_report_artifact_contains_stable_delivery_metadata() -> None:
    artifact = build_report_artifact(REPORT_ID, content())

    assert artifact == {
        "type": "report",
        "id": str(REPORT_ID),
        "report_id": str(REPORT_ID),
        "version": "1.0",
        "title": "Sales analysis report",
        "preview_url": f"/reports/{REPORT_ID}",
        "url": f"/reports/{REPORT_ID}",
        "pdf_url": f"/api/v1/reports/{REPORT_ID}/pdf",
        "generated_at": "2026-01-02T03:04:00+00:00",
        "etag": report_etag(REPORT_ID, content()),
    }
    assert artifact["etag"].startswith('"')
    assert artifact["etag"].endswith('"')


def test_report_etag_changes_with_version_and_content() -> None:
    original = content()
    same = content()
    new_version = content(version="2.0")
    new_title = content(title="Updated report")

    assert report_etag(REPORT_ID, original) == report_etag(REPORT_ID, same)
    assert report_etag(REPORT_ID, original) != report_etag(REPORT_ID, new_version)
    assert report_etag(REPORT_ID, original) != report_etag(REPORT_ID, new_title)
