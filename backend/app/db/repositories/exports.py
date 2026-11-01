"""Owner-scoped persistence for private export objects."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Export, Project


class ExportRepository:
    """Keep export reads and writes behind the owning project boundary."""

    @staticmethod
    def create(
        session: Session,
        *,
        export_id: UUID,
        project_id: UUID,
        storage_path: str,
        expires_at: datetime,
    ) -> Export:
        export = Export(
            id=export_id,
            project_id=project_id,
            storage_path=storage_path,
            expires_at=expires_at,
        )
        session.add(export)
        session.commit()
        session.refresh(export)
        return export

    @staticmethod
    def get_for_owner(
        session: Session,
        *,
        export_id: UUID,
        owner_id: UUID,
    ) -> Export | None:
        statement = (
            select(Export)
            .join(Project, Project.id == Export.project_id)
            .where(
                Export.id == export_id,
                Project.owner_id == owner_id,
            )
        )
        return session.scalar(statement)

    @staticmethod
    def get_by_id(session: Session, export_id: UUID) -> Export | None:
        """Load one export for the signed local capability route only."""

        return session.get(Export, export_id)

    @staticmethod
    def update_expiry(
        session: Session,
        *,
        export: Export,
        expires_at: datetime,
    ) -> Export:
        export.expires_at = expires_at
        session.commit()
        session.refresh(export)
        return export

    @staticmethod
    def delete(session: Session, export: Export) -> None:
        session.delete(export)
        session.commit()
