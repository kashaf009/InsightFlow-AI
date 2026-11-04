"""Owner-scoped raw dataset upload and metadata endpoints."""

from pathlib import PurePath
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    DatasetNotFoundError,
    DatasetPersistenceError,
    ProjectNotFoundError,
)
from ...core.limiter import limiter
from ...core.ownership import owner_id_for
from ...db.readiness import assert_upload_schema
from ...db.repositories.datasets import DatasetRepository
from ...db.repositories.projects import ProjectRepository
from ...db.repositories.runs import RunRepository
from ...db.session import get_db_session
from ...schemas.datasets import (
    DatasetListResponse,
    DatasetResponse,
    DatasetSummary,
    DatasetVersionResponse,
)
from ...schemas.runs import RunResponse
from ...services.file_validation import UploadCandidate, validate_upload
from ...services.run_tasks import process_ingestion_run
from ...services.storage import StorageAdapter, get_cleaned_storage, get_storage

router = APIRouter(tags=["datasets"])


def _dataset_response(dataset, version, run=None) -> DatasetResponse:
    return DatasetResponse(
        id=dataset.id,
        project_id=dataset.project_id,
        name=dataset.name,
        source_filename=dataset.source_filename,
        row_count=dataset.row_count,
        column_count=dataset.column_count,
        schema_json=dataset.schema_json,
        created_at=dataset.created_at,
        raw_version=DatasetVersionResponse(
            id=version.id,
            version=version.version,
            kind=version.kind,
            row_count=version.row_count,
            created_at=version.created_at,
            parquet_ready=version.parquet_storage_path is not None,
        ),
        ingestion_run=RunResponse.model_validate(run) if run is not None else None,
    )


def _schema_for(result) -> dict:
    return {
        "columns": [
            {"name": column, "position": position}
            for position, column in enumerate(result.columns, start=1)
        ],
        "format": result.format.value,
        "content_type": result.content_type,
        "encoding": result.encoding,
        "delimiter": result.delimiter,
        "worksheet": result.worksheet,
        "available_worksheets": list(result.available_worksheets),
    }


@router.post(
    "/api/v1/projects/{project_id}/datasets/upload",
    response_model=DatasetResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("10/hour")
async def upload_dataset(
    request: Request,
    project_id: UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    worksheet: str | None = Form(default=None),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageAdapter = Depends(get_storage),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> DatasetResponse:
    """Validate, privately store, and persist one immutable raw upload."""

    owner_id = owner_id_for(user)
    project = ProjectRepository.get_for_owner(session, project_id, owner_id)
    if project is None:
        raise ProjectNotFoundError()

    content = await file.read(settings.max_upload_bytes + 1)
    result = validate_upload(
        UploadCandidate(
            filename=file.filename or "",
            content_type=file.content_type,
            content=content,
            worksheet=worksheet,
        ),
        settings,
    )
    assert_upload_schema(session)

    dataset_id = uuid4()
    version_id = uuid4()
    storage_key = f"projects/{project_id}/datasets/{dataset_id}/raw/v1/{result.filename}"
    storage.put(storage_key, content, file.content_type or "application/octet-stream")

    try:
        dataset, version, run = DatasetRepository.create_raw_with_ingestion(
            session,
            dataset_id=dataset_id,
            version_id=version_id,
            project_id=project_id,
            name=PurePath(result.filename).stem or "Uploaded dataset",
            source_filename=result.filename,
            storage_path=storage_key,
            row_count=result.row_count,
            column_count=result.column_count,
            schema_json=_schema_for(result),
        )
    except SQLAlchemyError as exc:
        session.rollback()
        try:
            storage.delete(storage_key)
        except Exception:
            pass
        raise DatasetPersistenceError() from exc

    if settings.resolved_database_url:
        background_tasks.add_task(
            process_ingestion_run,
            run.id,
            owner_id,
            settings,
            storage,
            cleaned_storage,
        )

    return _dataset_response(dataset, version, run)


@router.get(
    "/api/v1/projects/{project_id}/datasets",
    response_model=DatasetListResponse,
)
def list_datasets(
    project_id: UUID,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10_000),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DatasetListResponse:
    """List only the owner's project datasets, newest first and bounded."""

    owner_id = owner_id_for(user)
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()
    rows, total = DatasetRepository.list_for_project_owner(
        session,
        project_id=project_id,
        owner_id=owner_id,
        limit=limit,
        offset=offset,
    )
    return DatasetListResponse(
        items=[
            DatasetSummary(
                id=dataset.id,
                project_id=dataset.project_id,
                name=dataset.name,
                source_filename=dataset.source_filename,
                row_count=dataset.row_count,
                column_count=dataset.column_count,
                created_at=dataset.created_at,
                raw_version=DatasetVersionResponse(
                    id=version.id,
                    version=version.version,
                    kind=version.kind,
                    row_count=version.row_count,
                    created_at=version.created_at,
                    parquet_ready=version.parquet_storage_path is not None,
                ),
            )
            for dataset, version in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/api/v1/datasets/{dataset_id}", response_model=DatasetResponse)
def get_dataset(
    dataset_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DatasetResponse:
    """Return dataset metadata only when its project belongs to the user."""

    result = DatasetRepository.get_for_owner(session, dataset_id, owner_id_for(user))
    if result is None:
        raise DatasetNotFoundError()
    dataset, version = result
    run = RunRepository.get_ingestion_for_dataset(session, dataset.id, owner_id_for(user))
    return _dataset_response(dataset, version, run)
