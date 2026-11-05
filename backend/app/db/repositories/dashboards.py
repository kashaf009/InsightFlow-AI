"""Owner-scoped dashboard persistence and result access."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AnalysisResult, Dashboard, Dataset, Project


class DashboardRepository:
    """Keep dashboard reads and writes behind project-owner joins."""

    @staticmethod
    def get_metrics_results_for_owner(
        session: Session,
        *,
        result_ids: Iterable[UUID],
        owner_id: UUID,
    ) -> dict[UUID, AnalysisResult]:
        """Return owned ``metrics_query`` rows keyed by ID.

        Results are intentionally not filtered by dataset here so the validator
        can distinguish a cross-dataset reference from a missing foreign one.
        """

        ids = list(result_ids)
        if not ids:
            return {}
        rows = session.scalars(
            select(AnalysisResult)
            .join(Dataset, Dataset.id == AnalysisResult.dataset_id)
            .join(Project, Project.id == Dataset.project_id)
            .where(
                AnalysisResult.id.in_(ids),
                AnalysisResult.result_type == "metrics_query",
                Project.owner_id == owner_id,
            )
        ).all()
        return {row.id: row for row in rows}

    @staticmethod
    def get_owned_dataset(
        session: Session,
        *,
        project_id: UUID,
        dataset_id: UUID,
        owner_id: UUID,
    ) -> Dataset | None:
        statement = (
            select(Dataset)
            .join(Project, Project.id == Dataset.project_id)
            .where(
                Dataset.id == dataset_id,
                Dataset.project_id == project_id,
                Project.owner_id == owner_id,
            )
        )
        return session.scalar(statement)

    @staticmethod
    def create(
        session: Session,
        *,
        project_id: UUID,
        dataset_id: UUID,
        title: str,
        spec_json: dict[str, Any],
        conversation_id: UUID | None = None,
        analysis_run_id: UUID | None = None,
        commit: bool = True,
    ) -> Dashboard:
        dashboard = Dashboard(
            project_id=project_id,
            dataset_id=dataset_id,
            title=title,
            spec_json=spec_json,
            conversation_id=conversation_id,
            analysis_run_id=analysis_run_id,
        )
        session.add(dashboard)
        if commit:
            session.commit()
            session.refresh(dashboard)
        else:
            session.flush()
        return dashboard

    @staticmethod
    def get_for_owner(
        session: Session,
        *,
        dashboard_id: UUID,
        owner_id: UUID,
    ) -> tuple[Dashboard, Dataset] | None:
        statement = (
            select(Dashboard, Dataset)
            .join(Dataset, Dataset.id == Dashboard.dataset_id)
            .join(Project, Project.id == Dashboard.project_id)
            .where(
                Dashboard.id == dashboard_id,
                Project.owner_id == owner_id,
            )
        )
        row = session.execute(statement).first()
        return (row[0], row[1]) if row else None

    @staticmethod
    def list_for_owner(
        session: Session,
        *,
        project_id: UUID,
        owner_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[Dashboard, Dataset]], int]:
        ownership = (
            Dashboard.project_id == project_id,
            Project.owner_id == owner_id,
        )
        total = session.scalar(
            select(func.count())
            .select_from(Dashboard)
            .join(Dataset, Dataset.id == Dashboard.dataset_id)
            .join(Project, Project.id == Dashboard.project_id)
            .where(*ownership)
        )
        rows = session.execute(
            select(Dashboard, Dataset)
            .join(Dataset, Dataset.id == Dashboard.dataset_id)
            .join(Project, Project.id == Dashboard.project_id)
            .where(*ownership)
            .order_by(
                Dashboard.updated_at.desc(),
                Dashboard.created_at.desc(),
                Dashboard.id,
            )
            .limit(limit)
            .offset(offset)
        ).all()
        return [(row[0], row[1]) for row in rows], int(total or 0)

    @staticmethod
    def update(
        session: Session,
        *,
        dashboard: Dashboard,
        title: str | None,
        spec_json: dict[str, Any] | None,
    ) -> Dashboard:
        if title is not None:
            dashboard.title = title
        if spec_json is not None:
            dashboard.spec_json = spec_json
        dashboard.updated_at = datetime.now(UTC)
        session.commit()
        session.refresh(dashboard)
        return dashboard

    @staticmethod
    def delete(session: Session, dashboard: Dashboard) -> None:
        session.delete(dashboard)
        session.commit()
