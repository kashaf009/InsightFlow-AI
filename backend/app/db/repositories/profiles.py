"""Owner-scoped persistence helpers for dataset profiles."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AnalysisResult, Dataset, Project, Run, RunType


class ProfileRepository:
    """Keep profile runs and results behind the dataset ownership boundary."""

    @staticmethod
    def get_latest_run(session: Session, dataset_id: UUID, owner_id: UUID) -> Run | None:
        statement = (
            select(Run)
            .join(Project, Project.id == Run.project_id)
            .where(
                Run.dataset_id == dataset_id,
                Run.run_type == RunType.PROFILING.value,
                Project.owner_id == owner_id,
            )
            .order_by(Run.created_at.desc(), Run.id.desc())
        )
        return session.scalars(statement).first()

    @staticmethod
    def get_result_for_run(
        session: Session,
        *,
        dataset_id: UUID,
        run_id: UUID,
        owner_id: UUID,
    ) -> AnalysisResult | None:
        statement = (
            select(AnalysisResult)
            .join(Dataset, Dataset.id == AnalysisResult.dataset_id)
            .join(Project, Project.id == Dataset.project_id)
            .where(
                AnalysisResult.id.is_not(None),
                AnalysisResult.dataset_id == dataset_id,
                AnalysisResult.run_id == run_id,
                AnalysisResult.result_type == "profile",
                Project.owner_id == owner_id,
            )
            .order_by(AnalysisResult.created_at.desc(), AnalysisResult.id.desc())
        )
        return session.scalars(statement).first()

    @staticmethod
    def add_result(
        session: Session,
        *,
        dataset_id: UUID,
        run_id: UUID,
        payload: dict[str, Any],
    ) -> AnalysisResult:
        result = AnalysisResult(
            dataset_id=dataset_id,
            run_id=run_id,
            result_type="profile",
            payload_json=payload,
        )
        session.add(result)
        return result
