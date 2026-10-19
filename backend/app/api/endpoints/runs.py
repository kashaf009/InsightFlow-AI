"""Owner-scoped run status polling endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import AppError
from ...core.ownership import owner_id_for
from ...db.repositories.runs import RunRepository, sanitize_error_code, sanitize_summary
from ...db.session import get_db_session
from ...schemas.runs import RunResponse


class RunNotFoundError(AppError):
    """A run is absent or belongs to a different user's project."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "RUN_NOT_FOUND",
            "Run not found.",
            "Check the run ID and try again.",
        )


router = APIRouter(prefix="/api/v1/runs", tags=["runs"])


@router.get("/{run_id}", response_model=RunResponse)
def get_run(
    run_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> RunResponse:
    """Return only safe lifecycle metadata for an owned run."""

    run = RunRepository.get_for_owner(session, run_id, owner_id_for(user))
    if run is None:
        raise RunNotFoundError()

    return RunResponse(
        id=run.id,
        project_id=run.project_id,
        dataset_id=run.dataset_id,
        dataset_version_id=run.dataset_version_id,
        run_type=run.run_type,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
        summary_json=sanitize_summary(run.summary_json),
        error_code=sanitize_error_code(run.error_code),
    )
