"""Owner-scoped access to persisted dashboard result inputs."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AnalysisResult, Dataset, Project


class DashboardRepository:
    """Read only the analysis results a dashboard spec may reference."""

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
