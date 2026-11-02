"""Owner-scoped persistence and lifecycle transitions for background runs."""

import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Dataset, DatasetVersion, Project, Run, RunStatus, RunType

_RUN_TYPES = frozenset(run_type.value for run_type in RunType)
_TERMINAL_STATUSES = frozenset(
    {
        RunStatus.SUCCEEDED.value,
        RunStatus.NEEDS_INPUT.value,
        RunStatus.FAILED.value,
        RunStatus.INTERRUPTED.value,
    }
)
_TRANSITIONS = {
    RunStatus.QUEUED.value: frozenset({RunStatus.RUNNING.value}),
    RunStatus.RUNNING.value: frozenset(_TERMINAL_STATUSES),
}
_ERROR_CODE_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
_SAFE_SUMMARY_KEYS = frozenset(
    {
        "row_count",
        "column_count",
        "artifact_size_bytes",
        "version",
        "format",
        "encoding",
        "worksheet",
        "kind",
        "artifact_type",
    }
)
_INTEGER_SUMMARY_KEYS = frozenset({"row_count", "column_count", "artifact_size_bytes", "version"})
_SAFE_SUMMARY_TEXT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_. -]{0,99}$")


def sanitize_summary(summary: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Keep only bounded metadata fields that are safe for a polling response.

    Run workers must not put storage keys, parser traces, raw records, or
    exception text in ``summary_json``. This boundary also protects the API if
    a caller accidentally supplies a larger internal mapping.
    """

    if summary is None or not isinstance(summary, Mapping):
        return None

    safe: dict[str, Any] = {}
    for key, value in summary.items():
        if key not in _SAFE_SUMMARY_KEYS:
            continue
        if key in _INTEGER_SUMMARY_KEYS:
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                safe[key] = value
            continue
        if isinstance(value, str):
            candidate = value.strip()
            if _SAFE_SUMMARY_TEXT.fullmatch(candidate):
                safe[key] = candidate
    return safe or None


def sanitize_error_code(error_code: str | None, fallback: str = "RUN_FAILED") -> str | None:
    """Return a stable machine code without allowing arbitrary error text."""

    if error_code is None:
        return None
    if _ERROR_CODE_PATTERN.fullmatch(error_code):
        return error_code
    return fallback


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _run_status_value(status: str | RunStatus) -> str:
    return status.value if isinstance(status, RunStatus) else status


class RunRepository:
    """Persist runs only after checking the owning project boundary."""

    @staticmethod
    def _project_is_owned(session: Session, project_id: UUID, owner_id: UUID) -> bool:
        statement = select(Project.id).where(
            Project.id == project_id,
            Project.owner_id == owner_id,
        )
        return session.scalar(statement) is not None

    @staticmethod
    def _dataset_is_owned(
        session: Session,
        *,
        project_id: UUID,
        dataset_id: UUID,
        owner_id: UUID,
    ) -> bool:
        statement = (
            select(Dataset.id)
            .join(Project, Project.id == Dataset.project_id)
            .where(
                Dataset.id == dataset_id,
                Dataset.project_id == project_id,
                Project.owner_id == owner_id,
            )
        )
        return session.scalar(statement) is not None

    @staticmethod
    def _version_is_owned(
        session: Session,
        *,
        project_id: UUID,
        dataset_id: UUID | None,
        dataset_version_id: UUID,
        owner_id: UUID,
    ) -> bool:
        statement = (
            select(DatasetVersion.id)
            .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
            .join(Project, Project.id == Dataset.project_id)
            .where(
                DatasetVersion.id == dataset_version_id,
                Dataset.project_id == project_id,
                Project.owner_id == owner_id,
            )
        )
        if dataset_id is not None:
            statement = statement.where(DatasetVersion.dataset_id == dataset_id)
        return session.scalar(statement) is not None

    @staticmethod
    def create_queued(
        session: Session,
        project_id: UUID,
        owner_id: UUID,
        *,
        run_type: str | RunType = RunType.INGESTION,
        dataset_id: UUID | None = None,
        dataset_version_id: UUID | None = None,
        request_text: str | None = None,
        plan_json: dict[str, Any] | None = None,
    ) -> Run | None:
        """Create a queued run only for an owned, internally consistent resource."""

        run_type_value = run_type.value if isinstance(run_type, RunType) else run_type
        if run_type_value not in _RUN_TYPES:
            raise ValueError(f"Unsupported run type: {run_type_value}")
        if not RunRepository._project_is_owned(session, project_id, owner_id):
            return None
        if dataset_id is not None and not RunRepository._dataset_is_owned(
            session,
            project_id=project_id,
            dataset_id=dataset_id,
            owner_id=owner_id,
        ):
            return None
        if dataset_version_id is not None and not RunRepository._version_is_owned(
            session,
            project_id=project_id,
            dataset_id=dataset_id,
            dataset_version_id=dataset_version_id,
            owner_id=owner_id,
        ):
            return None

        run = Run(
            project_id=project_id,
            dataset_id=dataset_id,
            dataset_version_id=dataset_version_id,
            run_type=run_type_value,
            status=RunStatus.QUEUED.value,
            request_text=request_text,
            plan_json=plan_json,
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run

    @staticmethod
    def get_for_owner(session: Session, run_id: UUID, owner_id: UUID) -> Run | None:
        """Fetch a run only through the project ownership join."""

        statement = (
            select(Run)
            .join(Project, Project.id == Run.project_id)
            .where(
                Run.id == run_id,
                Project.owner_id == owner_id,
            )
        )
        return session.scalar(statement)

    @staticmethod
    def get_ingestion_for_dataset(session: Session, dataset_id: UUID, owner_id: UUID) -> Run | None:
        """Return the latest ingestion run for an owned dataset."""

        statement = (
            select(Run)
            .join(Project, Project.id == Run.project_id)
            .where(
                Run.dataset_id == dataset_id,
                Run.run_type == RunType.INGESTION.value,
                Project.owner_id == owner_id,
            )
            .order_by(Run.created_at.desc(), Run.id.desc())
        )
        return session.scalars(statement).first()

    @staticmethod
    def transition(
        session: Session,
        run_id: UUID,
        owner_id: UUID,
        status: str | RunStatus,
        *,
        summary: Mapping[str, Any] | None = None,
        summary_json: Mapping[str, Any] | None = None,
        error_code: str | None = None,
        at: datetime | None = None,
    ) -> Run | None:
        """Apply one safe lifecycle transition for an owned run."""

        target = _run_status_value(status)
        valid_targets = {run_status.value for run_status in RunStatus}
        if target not in valid_targets:
            raise ValueError(f"Unsupported run status: {target}")
        if summary is not None and summary_json is not None:
            raise ValueError("Pass either summary or summary_json, not both")

        run = RunRepository.get_for_owner(session, run_id, owner_id)
        if run is None:
            return None
        current = run.status
        if current == target:
            return run
        if target not in _TRANSITIONS.get(current, frozenset()):
            raise ValueError(f"Cannot transition run from {current} to {target}")

        transition_time = at or _utc_now()
        if target == RunStatus.RUNNING.value:
            run.started_at = run.started_at or transition_time
        elif target in _TERMINAL_STATUSES:
            run.started_at = run.started_at or transition_time
            run.finished_at = transition_time
            supplied_summary = summary if summary is not None else summary_json
            run.summary_json = sanitize_summary(supplied_summary)
            run.error_code = (
                sanitize_error_code(error_code or "RUN_FAILED")
                if target == RunStatus.FAILED.value
                else sanitize_error_code(
                    error_code or "RUN_INTERRUPTED", fallback="RUN_INTERRUPTED"
                )
            )
            if target in {RunStatus.SUCCEEDED.value, RunStatus.NEEDS_INPUT.value}:
                run.error_code = None
            if target == RunStatus.INTERRUPTED.value and error_code is None:
                run.error_code = "RUN_INTERRUPTED"
        run.status = target
        session.commit()
        session.refresh(run)
        return run

    @staticmethod
    def mark_running(
        session: Session, run_id: UUID, owner_id: UUID, *, at: datetime | None = None
    ) -> Run | None:
        return RunRepository.transition(session, run_id, owner_id, RunStatus.RUNNING, at=at)

    @staticmethod
    def mark_succeeded(
        session: Session,
        run_id: UUID,
        owner_id: UUID,
        summary: Mapping[str, Any] | None = None,
        *,
        summary_json: Mapping[str, Any] | None = None,
        at: datetime | None = None,
    ) -> Run | None:
        return RunRepository.transition(
            session,
            run_id,
            owner_id,
            RunStatus.SUCCEEDED,
            summary=summary,
            summary_json=summary_json,
            at=at,
        )

    @staticmethod
    def mark_needs_input(
        session: Session,
        run_id: UUID,
        owner_id: UUID,
        *,
        summary: Mapping[str, Any] | None = None,
        summary_json: Mapping[str, Any] | None = None,
        at: datetime | None = None,
    ) -> Run | None:
        return RunRepository.transition(
            session,
            run_id,
            owner_id,
            RunStatus.NEEDS_INPUT,
            summary=summary,
            summary_json=summary_json,
            at=at,
        )

    @staticmethod
    def mark_failed(
        session: Session,
        run_id: UUID,
        owner_id: UUID,
        error_code: str,
        summary: Mapping[str, Any] | None = None,
        *,
        summary_json: Mapping[str, Any] | None = None,
        at: datetime | None = None,
    ) -> Run | None:
        return RunRepository.transition(
            session,
            run_id,
            owner_id,
            RunStatus.FAILED,
            summary=summary,
            summary_json=summary_json,
            error_code=error_code,
            at=at,
        )

    @staticmethod
    def mark_interrupted(
        session: Session,
        run_id: UUID,
        owner_id: UUID,
        *,
        error_code: str | None = None,
        summary: Mapping[str, Any] | None = None,
        at: datetime | None = None,
    ) -> Run | None:
        return RunRepository.transition(
            session,
            run_id,
            owner_id,
            RunStatus.INTERRUPTED,
            summary=summary,
            error_code=error_code,
            at=at,
        )

    @staticmethod
    def recover_stale(
        session: Session,
        *,
        stale_before: datetime | None = None,
        max_age: timedelta = timedelta(hours=1),
        now: datetime | None = None,
    ) -> int:
        """Mark stale ingestion and profiling work interrupted.

        This helper deliberately has no owner argument: startup recovery runs
        before a request user exists and operates only on the finite, safe
        ``running``/background-work subset.
        """

        recovery_time = now or _utc_now()
        cutoff = stale_before or recovery_time - max_age
        statement = select(Run).where(
            Run.run_type.in_(
                {RunType.INGESTION.value, RunType.PROFILING.value, RunType.CLEANING.value}
            ),
            Run.status == RunStatus.RUNNING.value,
            Run.started_at.is_not(None),
            Run.started_at < cutoff,
        )
        stale_runs = list(session.scalars(statement))
        for run in stale_runs:
            run.status = RunStatus.INTERRUPTED.value
            run.finished_at = recovery_time
            run.error_code = "STALE_RUN_INTERRUPTED"
            run.summary_json = {"kind": "startup_recovery"}
        if stale_runs:
            session.commit()
        return len(stale_runs)

    @staticmethod
    def recover_stale_runs(
        session: Session,
        *,
        stale_before: datetime | None = None,
        max_age: timedelta = timedelta(hours=1),
        now: datetime | None = None,
    ) -> int:
        """Compatibility name for startup callers describing the operation."""

        return RunRepository.recover_stale(
            session,
            stale_before=stale_before,
            max_age=max_age,
            now=now,
        )
