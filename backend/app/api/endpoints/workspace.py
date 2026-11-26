"""One automatically managed workspace per authenticated user."""

from __future__ import annotations

import threading

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.ownership import owner_id_for
from ...db.repositories.conversations import ConversationRepository
from ...db.repositories.projects import ProjectRepository
from ...db.session import get_db_session
from ...schemas.chat import ConversationResponse
from ...schemas.workspace import WorkspaceResponse

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace"])

_DEFAULT_NAME = "My workspace"
_DEFAULT_CONVERSATION_TITLE = "New analysis"
_BOOTSTRAP_LOCK = threading.Lock()


def _workspace_response(session: Session, project, owner_id) -> WorkspaceResponse:
    conversations = ConversationRepository.list_for_owner(session, project.id, owner_id)
    return WorkspaceResponse(
        project_id=project.id,
        name=project.name,
        created_at=project.created_at,
        conversations=[
            ConversationResponse(
                id=conversation.id,
                project_id=conversation.project_id,
                title=conversation.title,
                status=conversation.status,
                created_at=conversation.created_at,
                updated_at=conversation.updated_at,
            )
            for conversation in conversations
        ],
    )


def _ensure_default_conversation(session: Session, project, owner_id) -> None:
    """Create one default chat only when the owner has none on this surface."""

    if ConversationRepository.list_for_owner(session, project.id, owner_id):
        return
    with _BOOTSTRAP_LOCK:
        if ConversationRepository.list_for_owner(session, project.id, owner_id):
            return
        ConversationRepository.create(
            session,
            project.id,
            owner_id,
            _DEFAULT_CONVERSATION_TITLE,
        )


def _ensure_project(session: Session, owner_id):
    projects = ProjectRepository.list_for_owner(session, owner_id)
    if projects:
        return projects[0]
    return ProjectRepository.create(session, owner_id, _DEFAULT_NAME)


@router.post("", response_model=WorkspaceResponse)
def open_workspace(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> WorkspaceResponse:
    """Return the user's workspace, creating it on first use."""

    owner_id = owner_id_for(user)
    project = _ensure_project(session, owner_id)
    _ensure_default_conversation(session, project, owner_id)
    return _workspace_response(session, project, owner_id)


@router.get("", response_model=WorkspaceResponse)
def get_workspace(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> WorkspaceResponse:
    """Return the workspace without creating one."""

    owner_id = owner_id_for(user)
    projects = ProjectRepository.list_for_owner(session, owner_id)
    project = projects[0] if projects else None
    if project is None:
        return WorkspaceResponse(
            project_id=None,
            name=None,
            created_at=None,
            conversations=[],
        )
    return _workspace_response(session, project, owner_id)
