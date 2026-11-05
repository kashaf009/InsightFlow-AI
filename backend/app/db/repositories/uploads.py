"""Owner-scoped persistence for uploaded files."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Upload


class UploadRepository:
    """Keep upload metadata behind the owning project boundary."""

    @staticmethod
    def create(
        session: Session,
        *,
        owner_id: UUID,
        project_id: UUID,
        conversation_id: UUID | None,
        message_id: UUID | None,
        original_filename: str,
        content_type: str | None,
        size_bytes: int,
        storage_path: str | None,
        metadata_json: dict[str, Any] | None = None,
    ) -> Upload:
        upload = Upload(
            owner_id=owner_id,
            project_id=project_id,
            conversation_id=conversation_id,
            message_id=message_id,
            original_filename=original_filename,
            content_type=content_type,
            size_bytes=size_bytes,
            storage_path=storage_path,
            status="stored",
            metadata_json=metadata_json or {},
        )
        session.add(upload)
        session.commit()
        session.refresh(upload)
        return upload

    @staticmethod
    def get_for_owner(session: Session, upload_id: UUID, owner_id: UUID) -> Upload | None:
        return session.scalar(
            select(Upload).where(Upload.id == upload_id, Upload.owner_id == owner_id)
        )

    @staticmethod
    def list_for_conversation(
        session: Session, conversation_id: UUID, owner_id: UUID
    ) -> list[Upload]:
        statement = (
            select(Upload)
            .where(Upload.conversation_id == conversation_id, Upload.owner_id == owner_id)
            .order_by(Upload.created_at, Upload.id)
        )
        return list(session.scalars(statement))

    @staticmethod
    def list_for_project(session: Session, project_id: UUID, owner_id: UUID) -> list[Upload]:
        statement = (
            select(Upload)
            .where(Upload.project_id == project_id, Upload.owner_id == owner_id)
            .order_by(Upload.created_at.desc(), Upload.id)
        )
        return list(session.scalars(statement))

    @staticmethod
    def set_status(
        session: Session,
        upload: Upload,
        status: str,
        *,
        error_code: str | None = None,
        dataset_id: UUID | None = None,
        metadata_json: dict[str, Any] | None = None,
        commit: bool = True,
    ) -> Upload:
        upload.status = status
        upload.error_code = error_code
        if dataset_id is not None:
            upload.dataset_id = dataset_id
        if metadata_json is not None:
            upload.metadata_json = metadata_json
        session.add(upload)
        if commit:
            session.commit()
            session.refresh(upload)
        return upload
