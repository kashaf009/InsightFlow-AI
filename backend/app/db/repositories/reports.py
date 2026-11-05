"""Owner-scoped persistence for generated reports."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Report


class ReportRepository:
    """Keep report reads and writes behind the owning project boundary."""

    @staticmethod
    def create(
        session: Session,
        *,
        owner_id: UUID,
        project_id: UUID,
        dataset_id: UUID,
        conversation_id: UUID | None,
        analysis_run_id: UUID | None,
        dashboard_id: UUID | None,
        title: str,
        content_json: dict[str, Any],
        commit: bool = True,
    ) -> Report:
        report = Report(
            owner_id=owner_id,
            project_id=project_id,
            dataset_id=dataset_id,
            conversation_id=conversation_id,
            analysis_run_id=analysis_run_id,
            dashboard_id=dashboard_id,
            title=title,
            content_json=content_json,
        )
        session.add(report)
        if commit:
            session.commit()
            session.refresh(report)
        else:
            session.flush()
        return report

    @staticmethod
    def get_for_owner(session: Session, report_id: UUID, owner_id: UUID) -> Report | None:
        return session.scalar(
            select(Report).where(Report.id == report_id, Report.owner_id == owner_id)
        )

    @staticmethod
    def list_for_project(
        session: Session,
        *,
        project_id: UUID,
        owner_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[Report], int]:
        ownership = (Report.project_id == project_id, Report.owner_id == owner_id)
        total = session.scalar(select(func.count()).select_from(Report).where(*ownership))
        rows = list(
            session.scalars(
                select(Report)
                .where(*ownership)
                .order_by(Report.updated_at.desc(), Report.created_at.desc(), Report.id)
                .limit(limit)
                .offset(offset)
            )
        )
        return rows, int(total or 0)

    @staticmethod
    def list_for_owner(
        session: Session,
        *,
        owner_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[Report], int]:
        total = session.scalar(
            select(func.count()).select_from(Report).where(Report.owner_id == owner_id)
        )
        rows = list(
            session.scalars(
                select(Report)
                .where(Report.owner_id == owner_id)
                .order_by(Report.updated_at.desc(), Report.created_at.desc(), Report.id)
                .limit(limit)
                .offset(offset)
            )
        )
        return rows, int(total or 0)

    @staticmethod
    def update_content(
        session: Session,
        report: Report,
        *,
        title: str | None = None,
        content_json: dict[str, Any] | None = None,
        export_storage_path: str | None = None,
    ) -> Report:
        if title is not None:
            report.title = title
        if content_json is not None:
            report.content_json = content_json
        if export_storage_path is not None:
            report.export_storage_path = export_storage_path
        session.add(report)
        session.commit()
        session.refresh(report)
        return report
