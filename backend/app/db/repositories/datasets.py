"""Owner-scoped dataset and raw-version persistence."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Dataset, DatasetVersion, Project


class DatasetRepository:
    """Keep dataset reads scoped through the owning project."""

    @staticmethod
    def create_raw(
        session: Session,
        *,
        dataset_id: UUID,
        version_id: UUID,
        project_id: UUID,
        name: str,
        source_filename: str,
        storage_path: str,
        row_count: int,
        column_count: int,
        schema_json: dict,
    ) -> tuple[Dataset, DatasetVersion]:
        dataset = Dataset(
            id=dataset_id,
            project_id=project_id,
            name=name,
            source_filename=source_filename,
            original_storage_path=storage_path,
            row_count=row_count,
            column_count=column_count,
            schema_json=schema_json,
        )
        version = DatasetVersion(
            id=version_id,
            dataset_id=dataset_id,
            version=1,
            kind="raw",
            storage_path=storage_path,
            row_count=row_count,
        )
        session.add_all([dataset, version])
        session.commit()
        session.refresh(dataset)
        session.refresh(version)
        return dataset, version

    @staticmethod
    def get_for_owner(
        session: Session,
        dataset_id: UUID,
        owner_id: UUID,
    ) -> tuple[Dataset, DatasetVersion] | None:
        statement = (
            select(Dataset, DatasetVersion)
            .join(Project, Project.id == Dataset.project_id)
            .join(DatasetVersion, DatasetVersion.dataset_id == Dataset.id)
            .where(
                Dataset.id == dataset_id,
                Project.owner_id == owner_id,
                DatasetVersion.version == 1,
            )
        )
        row = session.execute(statement).first()
        return (row[0], row[1]) if row else None
