"""Owner-scoped dataset and raw-version persistence."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Dataset, DatasetVersion, Project, Run, RunType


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
    def create_raw_with_ingestion(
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
    ) -> tuple[Dataset, DatasetVersion, Run]:
        """Persist raw metadata and its queued ingestion run atomically."""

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
        run = Run(
            project_id=project_id,
            dataset_id=dataset_id,
            dataset_version_id=version_id,
            run_type=RunType.INGESTION.value,
            status="queued",
            request_text="materialize raw upload",
        )
        session.add_all([dataset, version, run])
        session.commit()
        session.refresh(dataset)
        session.refresh(version)
        session.refresh(run)
        return dataset, version, run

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

    @staticmethod
    def get_version_for_owner(
        session: Session,
        *,
        dataset_version_id: UUID,
        owner_id: UUID,
    ) -> tuple[Dataset, DatasetVersion] | None:
        """Fetch one exact dataset version through its project owner."""

        statement = (
            select(Dataset, DatasetVersion)
            .join(Project, Project.id == Dataset.project_id)
            .join(DatasetVersion, DatasetVersion.dataset_id == Dataset.id)
            .where(
                DatasetVersion.id == dataset_version_id,
                Project.owner_id == owner_id,
            )
        )
        row = session.execute(statement).first()
        return (row[0], row[1]) if row else None

    @staticmethod
    def get_latest_version_for_owner(
        session: Session,
        *,
        dataset_id: UUID,
        owner_id: UUID,
    ) -> tuple[Dataset, DatasetVersion] | None:
        """Fetch the latest immutable version through the project owner."""

        statement = (
            select(Dataset, DatasetVersion)
            .join(Project, Project.id == Dataset.project_id)
            .join(DatasetVersion, DatasetVersion.dataset_id == Dataset.id)
            .where(
                Dataset.id == dataset_id,
                Project.owner_id == owner_id,
            )
            .order_by(DatasetVersion.version.desc())
        )
        row = session.execute(statement).first()
        return (row[0], row[1]) if row else None

    @staticmethod
    def list_versions_for_owner(
        session: Session,
        *,
        dataset_id: UUID,
        owner_id: UUID,
    ) -> list[DatasetVersion] | None:
        """Return every immutable version in order, or ``None`` when unowned."""

        owned_dataset_id = session.scalar(
            select(Dataset.id)
            .join(Project, Project.id == Dataset.project_id)
            .where(
                Dataset.id == dataset_id,
                Project.owner_id == owner_id,
            )
        )
        if owned_dataset_id is None:
            return None
        return list(
            session.scalars(
                select(DatasetVersion)
                .where(DatasetVersion.dataset_id == dataset_id)
                .order_by(DatasetVersion.version.asc())
            )
        )

    @staticmethod
    def get_dataset_version_for_owner(
        session: Session,
        *,
        dataset_id: UUID,
        dataset_version_id: UUID,
        owner_id: UUID,
    ) -> tuple[Dataset, DatasetVersion] | None:
        """Fetch one exact version only when it belongs to this dataset and owner."""

        statement = (
            select(Dataset, DatasetVersion)
            .join(Project, Project.id == Dataset.project_id)
            .join(DatasetVersion, DatasetVersion.dataset_id == Dataset.id)
            .where(
                Dataset.id == dataset_id,
                DatasetVersion.id == dataset_version_id,
                Project.owner_id == owner_id,
            )
        )
        row = session.execute(statement).first()
        return (row[0], row[1]) if row else None

    @staticmethod
    def list_for_project_owner(
        session: Session,
        *,
        project_id: UUID,
        owner_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[Dataset, DatasetVersion]], int]:
        """List raw datasets for one owned project, newest first and bounded."""

        ownership = (
            Dataset.project_id == project_id,
            Project.owner_id == owner_id,
            DatasetVersion.version == 1,
        )
        total = session.scalar(
            select(func.count())
            .select_from(Dataset)
            .join(Project, Project.id == Dataset.project_id)
            .join(DatasetVersion, DatasetVersion.dataset_id == Dataset.id)
            .where(*ownership)
        )
        rows = session.execute(
            select(Dataset, DatasetVersion)
            .join(Project, Project.id == Dataset.project_id)
            .join(DatasetVersion, DatasetVersion.dataset_id == Dataset.id)
            .where(*ownership)
            .order_by(Dataset.created_at.desc(), Dataset.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return [(row[0], row[1]) for row in rows], int(total or 0)

    @staticmethod
    def latest_version_number(session: Session, *, dataset_id: UUID) -> int:
        """Return the highest version number for an already-scoped dataset."""

        latest = session.scalar(
            select(func.max(DatasetVersion.version)).where(
                DatasetVersion.dataset_id == dataset_id,
            )
        )
        return int(latest or 0)

    @staticmethod
    def set_parquet_storage_path(
        session: Session,
        *,
        dataset_version_id: UUID,
        owner_id: UUID,
        parquet_storage_path: str,
    ) -> DatasetVersion | None:
        """Record a derived artifact only through the owning project boundary."""

        statement = (
            select(DatasetVersion)
            .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
            .join(Project, Project.id == Dataset.project_id)
            .where(
                DatasetVersion.id == dataset_version_id,
                Project.owner_id == owner_id,
            )
        )
        version = session.scalar(statement)
        if version is None:
            return None
        version.parquet_storage_path = parquet_storage_path
        session.commit()
        session.refresh(version)
        return version

    @staticmethod
    def set_column_mapping(
        session: Session,
        *,
        dataset_id: UUID,
        owner_id: UUID,
        column_mapping: dict,
    ) -> Dataset | None:
        """Persist mapping metadata only through the owning project boundary."""

        statement = (
            select(Dataset)
            .join(Project, Project.id == Dataset.project_id)
            .where(Dataset.id == dataset_id, Project.owner_id == owner_id)
        )
        dataset = session.scalar(statement)
        if dataset is None:
            return None
        dataset.column_mapping = column_mapping
        session.commit()
        session.refresh(dataset)
        return dataset
