"""Owner-scoped persistence for analysis runs and their safe answer envelope."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Project, Run, RunStatus, RunType
from .runs import RunRepository


class AnalysesRepository:
    """Keep analysis runs behind the owning project boundary."""

    @staticmethod
    def create_queued(
        session: Session,
        *,
        project_id: UUID,
        owner_id: UUID,
        dataset_id: UUID,
        dataset_version_id: UUID,
        request_text: str,
    ) -> Run | None:
        return RunRepository.create_queued(
            session,
            project_id,
            owner_id,
            run_type=RunType.ANALYSIS,
            dataset_id=dataset_id,
            dataset_version_id=dataset_version_id,
            request_text=request_text,
        )

    @staticmethod
    def get_for_owner(session: Session, analysis_id: UUID, owner_id: UUID) -> Run | None:
        statement = (
            select(Run)
            .join(Project, Project.id == Run.project_id)
            .where(
                Run.id == analysis_id,
                Run.run_type == RunType.ANALYSIS.value,
                Project.owner_id == owner_id,
            )
        )
        return session.scalar(statement)

    @staticmethod
    def get_latest_succeeded_for_dataset(
        session: Session,
        *,
        dataset_id: UUID,
        owner_id: UUID,
    ) -> Run | None:
        """Return the newest completed analysis for one owned dataset."""

        statement = (
            select(Run)
            .join(Project, Project.id == Run.project_id)
            .where(
                Run.dataset_id == dataset_id,
                Run.run_type == RunType.ANALYSIS.value,
                Run.status == RunStatus.SUCCEEDED.value,
                Project.owner_id == owner_id,
            )
            .order_by(Run.created_at.desc())
            .limit(1)
        )
        return session.scalar(statement)

    @staticmethod
    def record_outcome(
        session: Session,
        *,
        run_id: UUID,
        owner_id: UUID,
        status: str | RunStatus,
        envelope: dict[str, Any],
        plan_json: dict[str, Any] | None = None,
        error_code: str | None = None,
    ) -> Run | None:
        """Apply the terminal transition, then store the bounded answer envelope.

        ``RunRepository.transition`` deliberately sanitizes polling metadata for
        ingestion runs, so the analysis envelope is written afterwards from an
        already validated, payload-free schema.
        """

        target = status.value if isinstance(status, RunStatus) else status
        if target == RunStatus.NEEDS_INPUT.value:
            run = RunRepository.mark_needs_input(session, run_id, owner_id)
        elif target == RunStatus.SUCCEEDED.value:
            run = RunRepository.mark_succeeded(session, run_id, owner_id)
        elif target == RunStatus.FAILED.value:
            run = RunRepository.mark_failed(session, run_id, owner_id, error_code or "AGENT_FAILED")
        else:
            raise ValueError(f"Unsupported analysis outcome: {target}")
        if run is None:
            return None
        if plan_json is not None:
            run.plan_json = plan_json
        run.summary_json = envelope
        session.commit()
        session.refresh(run)
        return run


__all__ = ["AnalysesRepository"]
