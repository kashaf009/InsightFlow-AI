"""Background tasks for tracked upload ingestion runs.

The task is deliberately independent from a request-scoped SQLAlchemy session.
It opens a fresh session, reads the immutable raw object, writes a separate
private Parquet object, and records only safe metadata in the run.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..config.settings import Settings
from ..core.errors import UploadValidationError
from ..db.models import RunStatus, RunType
from ..db.repositories.datasets import DatasetRepository
from ..db.repositories.profiles import ProfileRepository
from ..db.repositories.runs import RunRepository
from ..db.session import get_engine
from ..services.file_validation import UploadCandidate
from ..services.parquet import materialize_to_parquet
from ..services.profile import profile_parquet
from ..services.storage import StorageAdapter


def _content_type_for(schema: dict, filename: str) -> str:
    content_type = schema.get("content_type")
    if isinstance(content_type, str) and content_type:
        return content_type
    if filename.lower().endswith(".xlsx"):
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return "text/csv"


def _safe_failure_code(exc: Exception) -> str:
    if isinstance(exc, UploadValidationError):
        return exc.code
    return "MATERIALIZATION_FAILED"


def process_ingestion_run(
    run_id: UUID,
    owner_id: UUID,
    settings: Settings,
    raw_storage: StorageAdapter,
    cleaned_storage: StorageAdapter,
) -> None:
    """Materialize one queued ingestion run using a fresh database session."""

    database_url = settings.resolved_database_url
    if not database_url:
        return

    artifact_key: str | None = None
    with Session(get_engine(database_url)) as session:
        run = RunRepository.get_for_owner(session, run_id, owner_id)
        if run is None or run.status != RunStatus.QUEUED.value:
            return

        RunRepository.mark_running(session, run_id, owner_id)
        try:
            if run.dataset_id is None or run.dataset_version_id is None:
                raise ValueError("ingestion run is missing its dataset reference")

            dataset_result = DatasetRepository.get_for_owner(session, run.dataset_id, owner_id)
            if dataset_result is None:
                raise ValueError("ingestion dataset is unavailable")
            dataset, version = dataset_result
            if version.id != run.dataset_version_id:
                raise ValueError("ingestion version does not match the run")

            raw_bytes = raw_storage.get(version.storage_path)
            schema = dataset.schema_json if isinstance(dataset.schema_json, dict) else {}
            worksheet = schema.get("worksheet")
            candidate = UploadCandidate(
                filename=dataset.source_filename,
                content_type=_content_type_for(schema, dataset.source_filename),
                content=raw_bytes,
                worksheet=worksheet if isinstance(worksheet, str) else None,
            )
            parquet_bytes = materialize_to_parquet(candidate, settings)
            artifact_key = (
                f"projects/{dataset.project_id}/datasets/{dataset.id}/derived/v1/data.parquet"
            )
            cleaned_storage.put(
                artifact_key,
                parquet_bytes,
                "application/vnd.apache.parquet",
            )
            if (
                DatasetRepository.set_parquet_storage_path(
                    session,
                    dataset_version_id=version.id,
                    owner_id=owner_id,
                    parquet_storage_path=artifact_key,
                )
                is None
            ):
                raise ValueError("ingestion version is unavailable")

            RunRepository.mark_succeeded(
                session,
                run_id,
                owner_id,
                summary={
                    "row_count": version.row_count or 0,
                    "column_count": dataset.column_count or 0,
                    "format": "parquet",
                    "artifact_type": "derived_dataset",
                    "artifact_size_bytes": len(parquet_bytes),
                    "version": version.version,
                },
            )
            try:
                profile_run = RunRepository.create_queued(
                    session,
                    dataset.project_id,
                    owner_id,
                    run_type=RunType.PROFILING,
                    dataset_id=dataset.id,
                    dataset_version_id=version.id,
                    request_text="profile dataset quality",
                )
                if profile_run is not None:
                    process_profile_run(profile_run.id, owner_id, settings, cleaned_storage)
            except Exception as exc:
                del exc
                session.rollback()
        except Exception as exc:
            session.rollback()
            if artifact_key is not None:
                try:
                    cleaned_storage.delete(artifact_key)
                except Exception:
                    pass
            try:
                RunRepository.mark_failed(
                    session,
                    run_id,
                    owner_id,
                    _safe_failure_code(exc),
                )
            except (SQLAlchemyError, ValueError):
                session.rollback()


def process_profile_run(
    run_id: UUID,
    owner_id: UUID,
    settings: Settings,
    cleaned_storage: StorageAdapter,
) -> None:
    """Persist one deterministic profile without changing ingestion state."""

    database_url = settings.resolved_database_url
    if not database_url:
        return

    with Session(get_engine(database_url)) as session:
        run = RunRepository.get_for_owner(session, run_id, owner_id)
        if run is None or run.status != RunStatus.QUEUED.value:
            return

        RunRepository.mark_running(session, run_id, owner_id)
        try:
            if run.dataset_id is None or run.dataset_version_id is None:
                raise ValueError("profiling run is missing its dataset reference")

            dataset_result = DatasetRepository.get_for_owner(session, run.dataset_id, owner_id)
            if dataset_result is None:
                raise ValueError("profiling dataset is unavailable")
            dataset, version = dataset_result
            if version.id != run.dataset_version_id or not version.parquet_storage_path:
                raise ValueError("profiling artifact is unavailable")

            profile = profile_parquet(cleaned_storage.get(version.parquet_storage_path))
            ProfileRepository.add_result(
                session,
                dataset_id=dataset.id,
                run_id=run.id,
                payload=profile.model_dump(mode="json", by_alias=True),
            )
            RunRepository.mark_succeeded(
                session,
                run_id,
                owner_id,
                summary={
                    "row_count": profile.row_count,
                    "column_count": profile.column_count,
                    "format": "profile",
                    "kind": "quality_profile",
                    "version": version.version,
                },
            )
        except Exception as exc:
            del exc
            session.rollback()
            try:
                RunRepository.mark_failed(
                    session,
                    run_id,
                    owner_id,
                    "PROFILE_FAILED",
                )
            except (SQLAlchemyError, ValueError):
                session.rollback()


def recover_stale_ingestion_runs(settings: Settings) -> int:
    """Recover stale ingestion and profiling runs without blocking startup."""

    database_url = settings.resolved_database_url
    if not database_url:
        return 0
    try:
        with Session(get_engine(database_url)) as session:
            return RunRepository.recover_stale(session)
    except Exception:
        return 0
