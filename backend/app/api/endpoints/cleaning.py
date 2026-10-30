"""Owner-scoped cleaning preview and approval endpoints."""

from __future__ import annotations

from io import BytesIO
from uuid import UUID

import pyarrow.parquet as pq
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    CleaningApprovalRequiredError,
    CleaningPreviewNotFoundError,
    CleaningPreviewUnavailableError,
    DatasetNotFoundError,
    DatasetNotReadyError,
    InvalidCleaningPlanError,
)
from ...core.ownership import owner_id_for
from ...db.repositories.cleaning import CleaningRepository
from ...db.repositories.datasets import DatasetRepository
from ...db.repositories.runs import RunRepository, sanitize_error_code, sanitize_summary
from ...db.session import get_db_session
from ...schemas.cleaning import (
    CleaningApplyRequest,
    CleaningApplyResponse,
    CleaningPlan,
    CleaningPreviewRequest,
    CleaningPreviewResponse,
    CleaningPreviewSummary,
)
from ...schemas.runs import RunResponse
from ...services.cleaning import CleaningRuleError, clean_table
from ...services.run_tasks import process_cleaning_run
from ...services.storage import StorageAdapter, get_cleaned_storage

router = APIRouter(prefix="/api/v1", tags=["cleaning"])


@router.post(
    "/datasets/{dataset_id}/cleaning-previews",
    response_model=CleaningPreviewResponse,
)
def create_cleaning_preview(
    dataset_id: UUID,
    request: CleaningPreviewRequest,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> CleaningPreviewResponse:
    """Calculate and persist a deterministic preview without writing a dataset."""

    owner_id = owner_id_for(user)
    if request.source_version_id is not None:
        resolved = DatasetRepository.get_dataset_version_for_owner(
            session,
            dataset_id=dataset_id,
            dataset_version_id=request.source_version_id,
            owner_id=owner_id,
        )
        if resolved is None:
            raise DatasetNotFoundError()
        dataset, version = resolved
    else:
        dataset_result = DatasetRepository.get_latest_version_for_owner(
            session,
            dataset_id=dataset_id,
            owner_id=owner_id,
        )
        if dataset_result is None:
            raise DatasetNotFoundError()
        dataset, version = dataset_result
    if not version.parquet_storage_path:
        raise DatasetNotReadyError()

    table = _read_parquet(cleaned_storage, version.parquet_storage_path)
    try:
        result = clean_table(table, request.plan, allow_key_column_fill=True)
    except CleaningRuleError as exc:
        raise InvalidCleaningPlanError(exc.code, exc.details) from exc

    run = RunRepository.create_queued(
        session,
        dataset.project_id,
        owner_id,
        run_type="cleaning",
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        request_text="preview cleaning plan",
        plan_json={
            "plan": request.plan.model_dump(mode="json"),
            "source_version_id": str(version.id),
        },
    )
    if run is None:
        raise DatasetNotFoundError()
    RunRepository.mark_running(session, run.id, owner_id)
    summary = result.summary.model_dump(mode="json")
    preview_result = CleaningRepository.add_preview(
        session,
        dataset_id=dataset.id,
        run_id=run.id,
        payload={
            "summary": summary,
            "requires_approval": result.requires_approval,
        },
    )
    RunRepository.mark_succeeded(
        session,
        run.id,
        owner_id,
        summary={
            "row_count": result.summary.row_count_after,
            "column_count": len(result.summary.column_names_after),
            "format": "cleaning_preview",
            "kind": "cleaning_preview",
        },
    )
    return _preview_response(preview_result.id, dataset.id, version, run, result.summary)


@router.get(
    "/cleaning-previews/{preview_id}",
    response_model=CleaningPreviewResponse,
)
def get_cleaning_preview(
    preview_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> CleaningPreviewResponse:
    """Read one persisted preview through the owner boundary."""

    preview = CleaningRepository.get_preview_for_owner(
        session,
        preview_id=preview_id,
        owner_id=owner_id_for(user),
    )
    if preview is None:
        raise CleaningPreviewNotFoundError()
    result, run, dataset, version = preview
    return _preview_from_result(result.id, dataset.id, version, run, result.payload_json)


@router.post(
    "/cleaning-previews/{preview_id}/apply",
    response_model=CleaningApplyResponse,
)
def apply_cleaning_preview(
    preview_id: UUID,
    request: CleaningApplyRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> CleaningApplyResponse:
    """Queue an approved preview for immutable cleaned-version creation."""

    owner_id = owner_id_for(user)
    preview = CleaningRepository.get_preview_for_owner(
        session,
        preview_id=preview_id,
        owner_id=owner_id,
    )
    if preview is None:
        raise CleaningPreviewNotFoundError()
    result, preview_run, dataset, source_version = preview
    try:
        payload = result.payload_json
        summary = CleaningPreviewSummary.model_validate(payload.get("summary"))
        requires_approval = bool(payload.get("requires_approval"))
        if not isinstance(preview_run.plan_json, dict):
            raise TypeError("preview plan is unavailable")
        plan = CleaningPlan.model_validate(preview_run.plan_json.get("plan"))
    except (AttributeError, TypeError, ValidationError) as exc:
        raise CleaningPreviewUnavailableError() from exc

    if requires_approval and not request.approved:
        raise CleaningApprovalRequiredError(
            {
                "operations": [
                    operation.operation
                    for operation in summary.operations
                    if operation.requires_approval
                ]
            }
        )
    if not source_version.parquet_storage_path:
        raise CleaningPreviewUnavailableError()

    run = RunRepository.create_queued(
        session,
        dataset.project_id,
        owner_id,
        run_type="cleaning",
        dataset_id=dataset.id,
        dataset_version_id=source_version.id,
        request_text="apply cleaning preview",
        plan_json={
            "plan": plan.model_dump(mode="json"),
            "preview_id": str(preview_id),
            "source_version_id": str(source_version.id),
            "approved": request.approved,
        },
    )
    if run is None:
        raise DatasetNotFoundError()
    background_tasks.add_task(
        process_cleaning_run,
        run.id,
        owner_id,
        settings,
        cleaned_storage,
    )
    return CleaningApplyResponse(
        preview_id=preview_id,
        approved=request.approved,
        run=_run_response(run),
    )


def _read_parquet(storage: StorageAdapter, storage_path: str):
    try:
        return pq.read_table(BytesIO(storage.get(storage_path)))
    except Exception as exc:
        raise CleaningPreviewUnavailableError() from exc


def _preview_response(preview_id, dataset_id, version, run, summary) -> CleaningPreviewResponse:
    return CleaningPreviewResponse(
        id=preview_id,
        dataset_id=dataset_id,
        source_version_id=version.id,
        source_version=version.version,
        run_id=run.id,
        status="succeeded",
        requires_approval=summary_requires_approval(summary),
        summary=summary,
        created_at=run.created_at,
    )


def _preview_from_result(preview_id, dataset_id, version, run, payload) -> CleaningPreviewResponse:
    try:
        summary = CleaningPreviewSummary.model_validate(payload["summary"])
        requires_approval = bool(payload["requires_approval"])
    except (KeyError, TypeError, ValidationError) as exc:
        raise CleaningPreviewUnavailableError() from exc
    return CleaningPreviewResponse(
        id=preview_id,
        dataset_id=dataset_id,
        source_version_id=version.id,
        source_version=version.version,
        run_id=run.id,
        status="succeeded",
        requires_approval=requires_approval,
        summary=summary,
        created_at=run.created_at,
    )


def summary_requires_approval(summary: CleaningPreviewSummary) -> bool:
    return any(operation.requires_approval for operation in summary.operations)


def _run_response(run) -> RunResponse:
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
