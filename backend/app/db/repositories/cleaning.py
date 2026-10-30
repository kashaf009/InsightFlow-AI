"""Owner-scoped persistence helpers for cleaning previews and audit records."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    AnalysisResult,
    CleaningOperation,
    Dataset,
    DatasetVersion,
    Project,
    Run,
)


class CleaningRepository:
    """Keep previews, applied versions, and operation logs behind ownership joins."""

    @staticmethod
    def add_preview(
        session: Session,
        *,
        dataset_id: UUID,
        run_id: UUID,
        payload: dict[str, Any],
    ) -> AnalysisResult:
        result = AnalysisResult(
            dataset_id=dataset_id,
            run_id=run_id,
            result_type="cleaning_preview",
            payload_json=payload,
        )
        session.add(result)
        session.flush()
        return result

    @staticmethod
    def get_preview_for_owner(
        session: Session,
        *,
        preview_id: UUID,
        owner_id: UUID,
    ) -> tuple[AnalysisResult, Run, Dataset, DatasetVersion] | None:
        statement = (
            select(AnalysisResult, Run, Dataset, DatasetVersion)
            .join(Run, Run.id == AnalysisResult.run_id)
            .join(Dataset, Dataset.id == AnalysisResult.dataset_id)
            .join(Project, Project.id == Dataset.project_id)
            .join(DatasetVersion, DatasetVersion.id == Run.dataset_version_id)
            .where(
                AnalysisResult.id == preview_id,
                AnalysisResult.result_type == "cleaning_preview",
                Run.status == "succeeded",
                Project.owner_id == owner_id,
            )
        )
        row = session.execute(statement).first()
        return (row[0], row[1], row[2], row[3]) if row else None

    @staticmethod
    def get_version_audit_for_owner(
        session: Session,
        *,
        dataset_id: UUID,
        dataset_version_id: UUID,
        owner_id: UUID,
    ) -> tuple[DatasetVersion, Run | None, list[CleaningOperation]] | None:
        """Return one version and its applied-operation audit behind ownership joins."""

        version = session.scalar(
            select(DatasetVersion)
            .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
            .join(Project, Project.id == Dataset.project_id)
            .where(
                DatasetVersion.id == dataset_version_id,
                DatasetVersion.dataset_id == dataset_id,
                Project.owner_id == owner_id,
            )
        )
        if version is None:
            return None
        if version.cleaning_run_id is None:
            return version, None, []
        run = session.scalar(
            select(Run).where(
                Run.id == version.cleaning_run_id,
                Run.dataset_id == dataset_id,
            )
        )
        if run is None:
            return version, None, []
        operations = list(
            session.scalars(
                select(CleaningOperation)
                .where(CleaningOperation.run_id == run.id)
                .order_by(
                    CleaningOperation.created_at.asc(),
                    CleaningOperation.id.asc(),
                )
            )
        )
        return version, run, operations

    @staticmethod
    def persist_cleaned_version(
        session: Session,
        *,
        dataset: Dataset,
        source_version: DatasetVersion,
        run_id: UUID,
        storage_path: str,
        row_count: int,
        operations: Iterable[dict[str, Any]],
        approved_by: UUID,
    ) -> DatasetVersion:
        latest_version = session.scalar(
            select(func.max(DatasetVersion.version)).where(
                DatasetVersion.dataset_id == dataset.id,
            )
        )
        next_version = int(latest_version or 0) + 1
        version = DatasetVersion(
            dataset_id=dataset.id,
            version=next_version,
            kind="cleaned",
            storage_path=storage_path,
            parquet_storage_path=storage_path,
            parent_version_id=source_version.id,
            cleaning_run_id=run_id,
            row_count=row_count,
        )
        session.add(version)
        recorded_at = datetime.now(UTC)
        for index, operation in enumerate(operations):
            session.add(
                CleaningOperation(
                    run_id=run_id,
                    operation_type=str(operation["operation"]),
                    parameters_json=dict(operation.get("parameters", {})),
                    affected_rows=int(operation.get("affected_rows", 0)),
                    affected_cells=int(operation.get("affected_cells", 0)),
                    approved_by=approved_by,
                    # Operations apply in plan order, so audit timestamps are
                    # staggered by one microsecond to keep readback deterministic
                    # when the database clock would otherwise tie them.
                    created_at=recorded_at + timedelta(microseconds=index),
                )
            )
        session.commit()
        session.refresh(version)
        return version
