"""Owner-scoped dataset profile and row-preview endpoints."""

from __future__ import annotations

import math
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID

import pyarrow as pa
import pyarrow.parquet as pq
from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    DatasetNotFoundError,
    DatasetNotReadyError,
    ProfileUnavailableError,
)
from ...core.ownership import owner_id_for
from ...db.repositories.datasets import DatasetRepository
from ...db.repositories.profiles import ProfileRepository
from ...db.repositories.runs import RunRepository, sanitize_error_code, sanitize_summary
from ...db.session import get_db_session
from ...schemas.profiles import (
    DatasetProfile,
    PreviewColumn,
    PreviewResponse,
    ProfileResponse,
    ProfileStatus,
)
from ...schemas.runs import RunResponse
from ...services.run_tasks import process_profile_run
from ...services.storage import StorageAdapter, get_cleaned_storage

router = APIRouter(prefix="/api/v1/datasets", tags=["profiles"])


@router.get("/{dataset_id}/profile", response_model=ProfileResponse)
def get_profile(
    dataset_id: UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> ProfileResponse:
    """Return the latest profile or start one when the artifact is ready."""

    owner_id = owner_id_for(user)
    dataset_result = DatasetRepository.get_for_owner(session, dataset_id, owner_id)
    if dataset_result is None:
        raise DatasetNotFoundError()
    dataset, version = dataset_result

    run = ProfileRepository.get_latest_run(session, dataset_id, owner_id)
    if run is None:
        if not version.parquet_storage_path:
            return ProfileResponse(dataset_id=dataset_id, status="not_ready")
        run = _queue_profile_run(session, dataset, version, owner_id)
        background_tasks.add_task(
            process_profile_run,
            run.id,
            owner_id,
            settings,
            cleaned_storage,
        )
        return _profile_response(dataset_id, run)

    return _profile_response(dataset_id, run, session=session, owner_id=owner_id)


@router.post("/{dataset_id}/profile/retry", response_model=ProfileResponse)
def retry_profile(
    dataset_id: UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> ProfileResponse:
    """Queue a new profile run after a failed or interrupted attempt."""

    owner_id = owner_id_for(user)
    dataset_result = DatasetRepository.get_for_owner(session, dataset_id, owner_id)
    if dataset_result is None:
        raise DatasetNotFoundError()
    dataset, version = dataset_result
    if not version.parquet_storage_path:
        return ProfileResponse(dataset_id=dataset_id, status="not_ready")

    existing = ProfileRepository.get_latest_run(session, dataset_id, owner_id)
    if existing is not None and existing.status in {"queued", "running"}:
        return _profile_response(dataset_id, existing)

    run = _queue_profile_run(session, dataset, version, owner_id)
    background_tasks.add_task(
        process_profile_run,
        run.id,
        owner_id,
        settings,
        cleaned_storage,
    )
    return _profile_response(dataset_id, run)


@router.get("/{dataset_id}/preview", response_model=PreviewResponse)
def get_preview(
    dataset_id: UUID,
    page: int = Query(default=1, ge=1, le=1_000_000),
    page_size: int = Query(default=10, ge=1, le=100),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> PreviewResponse:
    """Return a bounded page of rows from the private Parquet artifact."""

    owner_id = owner_id_for(user)
    dataset_result = DatasetRepository.get_for_owner(session, dataset_id, owner_id)
    if dataset_result is None:
        raise DatasetNotFoundError()
    _dataset, version = dataset_result
    if not version.parquet_storage_path:
        raise DatasetNotReadyError()

    try:
        table = pq.read_table(BytesIO(cleaned_storage.get(version.parquet_storage_path)))
    except Exception as exc:
        raise ProfileUnavailableError() from exc

    total_rows = table.num_rows
    total_pages = math.ceil(total_rows / page_size) if total_rows else 0
    offset = (page - 1) * page_size
    rows = table.slice(offset, page_size).to_pylist()
    columns = [
        PreviewColumn(name=name, inferred_type=_arrow_type_name(table.schema.field(name).type))
        for name in table.column_names
    ]
    return PreviewResponse(
        dataset_id=dataset_id,
        version=version.version,
        page=page,
        page_size=page_size,
        total_rows=total_rows,
        total_pages=total_pages,
        columns=columns,
        rows=[_json_safe(row) for row in rows],
    )


def _queue_profile_run(session: Session, dataset, version, owner_id: UUID):
    run = RunRepository.create_queued(
        session,
        dataset.project_id,
        owner_id,
        run_type="profiling",
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        request_text="profile dataset quality",
    )
    if run is None:
        raise DatasetNotFoundError()
    return run


def _profile_response(
    dataset_id: UUID,
    run,
    *,
    session: Session | None = None,
    owner_id: UUID | None = None,
) -> ProfileResponse:
    status: ProfileStatus = _profile_status(run.status)
    profile: DatasetProfile | None = None
    if status == "succeeded" and session is not None and owner_id is not None:
        result = ProfileRepository.get_result_for_run(
            session,
            dataset_id=dataset_id,
            run_id=run.id,
            owner_id=owner_id,
        )
        if result is None:
            return ProfileResponse(
                dataset_id=dataset_id,
                status="failed",
                run=_run_response(run),
                error_code="PROFILE_RESULT_UNAVAILABLE",
            )
        try:
            profile = DatasetProfile.model_validate(result.payload_json)
        except ValidationError as exc:
            raise ProfileUnavailableError() from exc

    return ProfileResponse(
        dataset_id=dataset_id,
        status=status,
        run=_run_response(run),
        profile=profile,
        error_code=sanitize_error_code(run.error_code),
    )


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


def _profile_status(value: str) -> ProfileStatus:
    if value in {"queued", "running", "succeeded", "failed", "interrupted"}:
        return value  # type: ignore[return-value]
    return "failed"


def _arrow_type_name(data_type: pa.DataType) -> str:
    if pa.types.is_boolean(data_type):
        return "boolean"
    if pa.types.is_integer(data_type):
        return "integer"
    if pa.types.is_floating(data_type) or pa.types.is_decimal(data_type):
        return "number"
    if pa.types.is_date(data_type) or pa.types.is_timestamp(data_type):
        return "date"
    return "string"


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)
