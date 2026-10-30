"""Owner-scoped dataset version history and cleaning audit readback."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import DatasetNotFoundError, DatasetVersionNotFoundError
from ...core.ownership import owner_id_for
from ...db.repositories.cleaning import CleaningRepository
from ...db.repositories.datasets import DatasetRepository
from ...db.session import get_db_session
from ...schemas.versions import (
    CleaningAuditOperation,
    DatasetVersionAuditResponse,
    DatasetVersionItem,
    DatasetVersionListResponse,
)

router = APIRouter(prefix="/api/v1", tags=["versions"])


@router.get(
    "/datasets/{dataset_id}/versions",
    response_model=DatasetVersionListResponse,
)
def list_dataset_versions(
    dataset_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DatasetVersionListResponse:
    """List every immutable version without exposing private storage paths."""

    versions = DatasetRepository.list_versions_for_owner(
        session,
        dataset_id=dataset_id,
        owner_id=owner_id_for(user),
    )
    if versions is None:
        raise DatasetNotFoundError()
    latest = max((version.version for version in versions), default=0)
    return DatasetVersionListResponse(
        dataset_id=dataset_id,
        versions=[_version_item(version, latest) for version in versions],
    )


@router.get(
    "/datasets/{dataset_id}/versions/{version_id}/audit",
    response_model=DatasetVersionAuditResponse,
)
def get_version_audit(
    dataset_id: UUID,
    version_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DatasetVersionAuditResponse:
    """Return the exact approval, source version, and applied operations."""

    result = CleaningRepository.get_version_audit_for_owner(
        session,
        dataset_id=dataset_id,
        dataset_version_id=version_id,
        owner_id=owner_id_for(user),
    )
    if result is None:
        raise DatasetVersionNotFoundError()
    version, run, operations = result
    plan = run.plan_json if run is not None and isinstance(run.plan_json, dict) else {}
    latest = DatasetRepository.latest_version_number(session, dataset_id=dataset_id)
    return DatasetVersionAuditResponse(
        dataset_id=dataset_id,
        version=_version_item(version, latest),
        applied=version.kind == "cleaned",
        source_version_id=run.dataset_version_id if run is not None else None,
        preview_id=_optional_uuid(plan.get("preview_id")),
        approved=plan.get("approved") is True,
        approved_by=next(
            (
                operation.approved_by
                for operation in operations
                if operation.approved_by is not None
            ),
            None,
        ),
        run_id=run.id if run is not None else None,
        run_status=run.status if run is not None else None,
        started_at=run.started_at if run is not None else None,
        finished_at=run.finished_at if run is not None else None,
        operations=[_audit_operation(operation) for operation in operations],
    )


def _version_item(version, latest_version: int) -> DatasetVersionItem:
    return DatasetVersionItem(
        id=version.id,
        version=version.version,
        kind=version.kind,
        parent_version_id=version.parent_version_id,
        row_count=version.row_count,
        cleaning_run_id=version.cleaning_run_id,
        created_at=version.created_at,
        is_latest=version.version == latest_version,
        parquet_ready=version.parquet_storage_path is not None,
    )


def _audit_operation(operation) -> CleaningAuditOperation:
    return CleaningAuditOperation(
        id=operation.id,
        operation_type=operation.operation_type,
        parameters=operation.parameters_json,
        affected_rows=max(operation.affected_rows or 0, 0),
        affected_cells=max(operation.affected_cells or 0, 0),
        created_at=operation.created_at,
    )


def _optional_uuid(value: object) -> UUID | None:
    if value is None:
        return None
    try:
        return UUID(str(value))
    except (TypeError, ValueError):
        return None
