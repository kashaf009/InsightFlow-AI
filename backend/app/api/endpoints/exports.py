"""Owner-scoped export creation and short-lived private downloads."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    AppError,
    DashboardNotFoundError,
    DatasetNotFoundError,
    DatasetNotReadyError,
    DatasetVersionNotFoundError,
    ExportInvalidRequestError,
    ExportLinkInvalidError,
    ExportNotFoundError,
    ExportPersistenceError,
    ExportStorageError,
    ExportUnavailableError,
    ProjectNotFoundError,
    StorageWriteError,
)
from ...core.limiter import limiter
from ...core.ownership import owner_id_for
from ...db.models import Dataset, DatasetVersion, Export
from ...db.repositories.dashboards import DashboardRepository
from ...db.repositories.datasets import DatasetRepository
from ...db.repositories.exports import ExportRepository
from ...db.repositories.projects import ProjectRepository
from ...db.session import get_db_session
from ...schemas.exports import ExportCreate, ExportDetail, ExportKind
from ...schemas.reports import Report
from ...services.exports import (
    build_csv_export,
    build_html_export,
    csv_export_filename,
    export_content_type,
    export_kind_for_filename,
    report_export_filename,
)
from ...services.reports import build_owned_report
from ...services.storage import (
    SignedUrl,
    StorageAdapter,
    get_cleaned_storage,
    get_exports_storage,
    signed_download_url,
    verify_local_signed_url,
)

router = APIRouter(tags=["exports"])


def _base_url(request: Request, settings: Settings) -> str:
    return (settings.public_api_base_url or str(request.base_url)).strip().rstrip("/")


def _delete_quietly(storage: StorageAdapter, key: str) -> None:
    try:
        storage.delete(key)
    except Exception:
        pass


def _detail(
    *,
    export: Export,
    kind: ExportKind,
    filename: str,
    content_type: str,
    signed: SignedUrl,
    settings: Settings,
) -> ExportDetail:
    return ExportDetail(
        id=export.id,
        project_id=export.project_id,
        kind=kind,
        filename=filename,
        content_type=content_type,
        created_at=export.created_at,
        expires_at=signed.expires_at,
        expires_in_seconds=settings.signed_url_ttl_seconds,
        download_url=signed.url,
    )


def _owned_csv_source(
    session: Session,
    *,
    project_id: UUID,
    owner_id: UUID,
    payload: ExportCreate,
) -> tuple[Dataset, DatasetVersion]:
    if payload.dataset_id is None or payload.dashboard_id is not None:
        raise ExportInvalidRequestError()
    if payload.dataset_version_id is not None:
        row = DatasetRepository.get_dataset_version_for_owner(
            session,
            dataset_id=payload.dataset_id,
            dataset_version_id=payload.dataset_version_id,
            owner_id=owner_id,
        )
        if row is None:
            raise DatasetVersionNotFoundError()
    else:
        row = DatasetRepository.get_latest_version_for_owner(
            session,
            dataset_id=payload.dataset_id,
            owner_id=owner_id,
        )
        if row is None:
            raise DatasetNotFoundError()
    dataset, version = row
    if dataset.project_id != project_id:
        raise DatasetNotFoundError()
    return dataset, version


def _owned_report_source(
    session: Session,
    *,
    project_id: UUID,
    owner_id: UUID,
    payload: ExportCreate,
) -> Report:
    if (
        payload.dashboard_id is None
        or payload.dataset_id is not None
        or payload.dataset_version_id is not None
    ):
        raise ExportInvalidRequestError()
    row = DashboardRepository.get_for_owner(
        session,
        dashboard_id=payload.dashboard_id,
        owner_id=owner_id,
    )
    if row is None:
        raise DashboardNotFoundError()
    dashboard, _dataset = row
    if dashboard.project_id != project_id:
        raise DashboardNotFoundError()
    return build_owned_report(
        session,
        dashboard_id=payload.dashboard_id,
        owner_id=owner_id,
        generated_at=datetime.now(UTC),
    )


@router.post(
    "/api/v1/projects/{project_id}/exports",
    response_model=ExportDetail,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("20/hour")
def create_export(
    project_id: UUID,
    payload: ExportCreate,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    exports_storage: StorageAdapter = Depends(get_exports_storage),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> ExportDetail:
    """Create one private export only for the project owner."""

    owner_id = owner_id_for(user)
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()

    if payload.kind == "csv":
        dataset, version = _owned_csv_source(
            session,
            project_id=project_id,
            owner_id=owner_id,
            payload=payload,
        )
        if not version.parquet_storage_path:
            raise DatasetNotReadyError()
        try:
            parquet_bytes = cleaned_storage.get(version.parquet_storage_path)
        except StorageWriteError:
            raise ExportUnavailableError() from None
        content = build_csv_export(parquet_bytes, settings)
        filename = csv_export_filename(dataset.name, version.version)
        kind: ExportKind = "csv"
    else:
        report = _owned_report_source(
            session,
            project_id=project_id,
            owner_id=owner_id,
            payload=payload,
        )
        content = build_html_export(report, settings)
        filename = report_export_filename(report.dashboard_title)
        kind = "report"

    content_type = export_content_type(filename)
    export_id = uuid4()
    storage_path = f"projects/{project_id}/exports/{export_id}/{filename}"
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.signed_url_ttl_seconds)

    try:
        exports_storage.put(storage_path, content, content_type)
    except StorageWriteError:
        raise ExportStorageError() from None

    try:
        export = ExportRepository.create(
            session,
            export_id=export_id,
            project_id=project_id,
            storage_path=storage_path,
            expires_at=expires_at,
        )
    except SQLAlchemyError:
        session.rollback()
        _delete_quietly(exports_storage, storage_path)
        raise ExportPersistenceError() from None

    try:
        signed = signed_download_url(
            settings,
            exports_storage,
            key=storage_path,
            resource_id=str(export_id),
            base_url=_base_url(request, settings),
        )
    except AppError:
        try:
            ExportRepository.delete(session, export)
        except SQLAlchemyError:
            session.rollback()
        _delete_quietly(exports_storage, storage_path)
        raise

    try:
        ExportRepository.update_expiry(
            session,
            export=export,
            expires_at=signed.expires_at,
        )
    except SQLAlchemyError:
        session.rollback()

    return _detail(
        export=export,
        kind=kind,
        filename=filename,
        content_type=content_type,
        signed=signed,
        settings=settings,
    )


@router.get("/api/v1/exports/{export_id}", response_model=ExportDetail)
def get_export(
    export_id: UUID,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    exports_storage: StorageAdapter = Depends(get_exports_storage),
) -> ExportDetail:
    """Return a fresh short-lived URL for one owned export."""

    export = ExportRepository.get_for_owner(
        session,
        export_id=export_id,
        owner_id=owner_id_for(user),
    )
    if export is None:
        raise ExportNotFoundError()

    filename = Path(export.storage_path).name
    kind = export_kind_for_filename(filename)
    if kind is None or not exports_storage.exists(export.storage_path):
        raise ExportNotFoundError()

    signed = signed_download_url(
        settings,
        exports_storage,
        key=export.storage_path,
        resource_id=str(export.id),
        base_url=_base_url(request, settings),
    )
    try:
        ExportRepository.update_expiry(
            session,
            export=export,
            expires_at=signed.expires_at,
        )
    except SQLAlchemyError:
        session.rollback()

    return _detail(
        export=export,
        kind=kind,
        filename=filename,
        content_type=export_content_type(filename),
        signed=signed,
        settings=settings,
    )


@router.get(
    "/api/v1/exports/{export_id}/download",
    include_in_schema=False,
)
def download_export(
    export_id: UUID,
    expires: int = Query(..., ge=0),
    signature: str = Query(..., min_length=1, max_length=128),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_db_session),
    exports_storage: StorageAdapter = Depends(get_exports_storage),
) -> Response:
    """Stream a local export only after validating its capability token."""

    if settings.storage_backend.strip().lower() != "local":
        raise ExportLinkInvalidError()

    export = ExportRepository.get_by_id(session, export_id)
    if export is None or expires <= int(time.time()):
        raise ExportLinkInvalidError()
    if not verify_local_signed_url(
        settings.export_signing_secret,
        key=export.storage_path,
        resource_id=str(export_id),
        expires=expires,
        signature=signature,
    ):
        raise ExportLinkInvalidError()

    try:
        content = exports_storage.get(export.storage_path)
    except StorageWriteError:
        raise ExportNotFoundError() from None

    filename = Path(export.storage_path).name
    return Response(
        content=content,
        media_type=export_content_type(filename),
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
