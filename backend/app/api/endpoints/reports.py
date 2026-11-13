"""Owner-scoped report endpoints for persisted analytical reports."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    DashboardSpecInvalidError,
    ProjectNotFoundError,
    ReportContentInvalidError,
    ReportNotFoundError,
)
from ...core.ownership import owner_id_for
from ...db.models import Report as ReportModel
from ...db.models import Run
from ...db.repositories.dashboards import DashboardRepository
from ...db.repositories.profiles import ProfileRepository
from ...db.repositories.projects import ProjectRepository
from ...db.repositories.reports import ReportRepository
from ...db.session import get_db_session
from ...schemas.dashboards import DashboardSpec
from ...schemas.report_content import ReportContent
from ...schemas.reports import (
    Report,
    ReportDetail,
    ReportListResponse,
    ReportSummary,
)
from ...services.dashboards import resolve_dashboard_widgets
from ...services.pdf import build_report_pdf
from ...services.report_content import build_report_content
from ...services.reports import build_owned_report
from ...services.xlsx_report import build_legacy_report_xlsx, build_report_xlsx

router = APIRouter(tags=["reports"])


def _content(report: ReportModel) -> ReportContent:
    try:
        return ReportContent.model_validate(report.content_json)
    except ValidationError:
        raise ReportContentInvalidError() from None


def _summary(report: ReportModel) -> ReportSummary:
    content = report.content_json if isinstance(report.content_json, dict) else {}
    return ReportSummary(
        id=report.id,
        project_id=report.project_id,
        dataset_id=report.dataset_id,
        dataset_name=content.get("dataset_name"),
        conversation_id=report.conversation_id,
        analysis_run_id=report.analysis_run_id,
        dashboard_id=report.dashboard_id,
        title=report.title,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _detail(report: ReportModel) -> ReportDetail:
    return ReportDetail(
        id=report.id,
        project_id=report.project_id,
        dataset_id=report.dataset_id,
        conversation_id=report.conversation_id,
        analysis_run_id=report.analysis_run_id,
        dashboard_id=report.dashboard_id,
        title=report.title,
        content=_content(report),
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _owned_report(session: Session, report_id: UUID, owner_id: UUID) -> ReportModel:
    report = ReportRepository.get_for_owner(session, report_id, owner_id)
    if report is None:
        raise ReportNotFoundError()
    return report


def _latest_profile(
    session: Session, dataset_id: UUID, owner_id: UUID
) -> tuple[dict[str, Any] | None, UUID | None]:
    run = ProfileRepository.get_latest_run(session, dataset_id=dataset_id, owner_id=owner_id)
    if run is None:
        return None, None
    result = ProfileRepository.get_result_for_run(
        session, dataset_id=dataset_id, run_id=run.id, owner_id=owner_id
    )
    if result is None or not isinstance(result.payload_json, dict):
        return None, None
    return result.payload_json, result.id


def _analysis_summary(
    session: Session, report: ReportModel, existing: ReportContent
) -> dict[str, Any]:
    if report.analysis_run_id is not None:
        run = session.get(Run, report.analysis_run_id)
        if (
            run is not None
            and run.dataset_id == report.dataset_id
            and isinstance(run.summary_json, dict)
        ):
            return run.summary_json
    metadata = existing.metadata if isinstance(existing.metadata, dict) else {}
    return {
        "kind": metadata.get("kind") or "tabular",
        "row_count": metadata.get("row_count"),
        "column_count": metadata.get("column_count"),
        "observations": existing.observations,
        "kpis": [kpi.model_dump(mode="json") for kpi in existing.kpis],
        "headline": existing.executive_summary,
    }


def _dashboard_spec(
    session: Session, report: ReportModel, owner_id: UUID
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    if report.dashboard_id is None:
        return None, []
    row = DashboardRepository.get_for_owner(
        session, dashboard_id=report.dashboard_id, owner_id=owner_id
    )
    if row is None:
        return None, []
    dashboard, _dataset = row
    try:
        spec = DashboardSpec.model_validate(dashboard.spec_json)
    except ValidationError:
        raise DashboardSpecInvalidError() from None
    widget_views: list[dict[str, Any]] = []
    try:
        _validation, widgets = resolve_dashboard_widgets(
            session,
            dataset_id=dashboard.dataset_id,
            owner_id=owner_id,
            spec=spec,
        )
        widget_views = [widget.model_dump(mode="json") for widget in widgets]
    except Exception:
        widget_views = []
    return spec.model_dump(mode="json"), widget_views


def _rebuild(session: Session, report: ReportModel, owner_id: UUID) -> ReportContent:
    existing = _content(report)
    dataset = DashboardRepository.get_owned_dataset(
        session,
        project_id=report.project_id,
        dataset_id=report.dataset_id,
        owner_id=owner_id,
    )
    if dataset is None:
        raise ReportContentInvalidError()
    metadata = existing.metadata if isinstance(existing.metadata, dict) else {}
    spec_json, widget_views = _dashboard_spec(session, report, owner_id)
    profile, profile_result_id = _latest_profile(session, report.dataset_id, owner_id)
    return build_report_content(
        project_id=report.project_id,
        dataset_id=report.dataset_id,
        dataset_name=existing.dataset_name or dataset.name,
        conversation_id=report.conversation_id,
        analysis_run_id=report.analysis_run_id,
        dashboard_id=report.dashboard_id,
        analysis_summary=_analysis_summary(session, report, existing),
        profile=profile,
        cleaning=metadata.get("cleaning"),
        dashboard_spec=spec_json,
        widget_views=widget_views,
        generated_at=datetime.now(UTC),
        profile_result_id=profile_result_id,
        mapping=dataset.column_mapping,
    )


@router.get(
    "/api/v1/projects/{project_id}/reports",
    response_model=ReportListResponse,
)
def list_reports(
    project_id: UUID,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10_000),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ReportListResponse:
    """List only the owner's persisted reports, newest first and bounded."""

    owner_id = owner_id_for(user)
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()
    rows, total = ReportRepository.list_for_project(
        session, project_id=project_id, owner_id=owner_id, limit=limit, offset=offset
    )
    return ReportListResponse(
        items=[_summary(report) for report in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/api/v1/reports/{report_id}", response_model=ReportDetail)
def get_report(
    report_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ReportDetail:
    """Reload one persisted report and its structured sections."""

    return _detail(_owned_report(session, report_id, owner_id_for(user)))


@router.post("/api/v1/reports/{report_id}/regenerate", response_model=ReportDetail)
def regenerate_report(
    report_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ReportDetail:
    """Rebuild a report from the current persisted analysis and profile."""

    owner_id = owner_id_for(user)
    report = _owned_report(session, report_id, owner_id)
    content = _rebuild(session, report, owner_id)
    report = ReportRepository.update_content(
        session,
        report,
        title=content.title,
        content_json=content.model_dump(mode="json"),
    )
    return _detail(report)


def _safe_filename(title: str) -> str:
    return (
        "".join(
            character if character.isalnum() or character in {"-", "_"} else "-"
            for character in title.lower()
        ).strip("-")
        or "report"
    )


@router.get("/api/v1/reports/{report_id}/pdf")
def export_report_pdf(
    report_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Response:
    """Render the persisted report as a deterministic PDF download."""

    report = _owned_report(session, report_id, owner_id_for(user))
    payload = build_report_pdf(_content(report))
    safe_name = _safe_filename(report.title)
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.pdf"'},
    )


@router.get("/api/v1/reports/{report_id}/xlsx")
def export_report_xlsx(
    report_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Response:
    """Render the persisted report as a styled Excel workbook."""

    report = _owned_report(session, report_id, owner_id_for(user))
    content = _content(report)
    payload = (
        build_report_xlsx(content.document)
        if content.document is not None
        else build_legacy_report_xlsx(content)
    )
    safe_name = _safe_filename(report.title)
    return Response(
        content=payload,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.xlsx"'},
    )


@router.get("/api/v1/dashboards/{dashboard_id}/report", response_model=Report)
def get_dashboard_report(
    dashboard_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Report:
    """Compose a persisted-data-only report for one owned saved dashboard."""

    return build_owned_report(
        session,
        dashboard_id=dashboard_id,
        owner_id=owner_id_for(user),
        generated_at=datetime.now(UTC),
    )
