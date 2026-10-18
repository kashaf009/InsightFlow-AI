"""Persistence operations for user-owned projects."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import Project


class ProjectRepository:
    """Keep project queries explicit and scoped by owner ID."""

    @staticmethod
    def create(session: Session, owner_id: UUID, name: str) -> Project:
        project = Project(owner_id=owner_id, name=name)
        session.add(project)
        session.commit()
        session.refresh(project)
        return project

    @staticmethod
    def list_for_owner(session: Session, owner_id: UUID) -> list[Project]:
        statement = (
            select(Project)
            .where(Project.owner_id == owner_id)
            .order_by(Project.created_at.desc(), Project.id)
        )
        return list(session.scalars(statement))

    @staticmethod
    def get_for_owner(session: Session, project_id: UUID, owner_id: UUID) -> Project | None:
        statement = select(Project).where(
            Project.id == project_id,
            Project.owner_id == owner_id,
        )
        return session.scalar(statement)

    @staticmethod
    def delete_for_owner(session: Session, project_id: UUID, owner_id: UUID) -> bool:
        statement = delete(Project).where(
            Project.id == project_id,
            Project.owner_id == owner_id,
        )
        result = session.execute(statement)
        session.commit()
        return result.rowcount == 1
