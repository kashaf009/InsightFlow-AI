"""Authenticated project CRUD endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import AuthenticationError, ProjectNotFoundError
from ...db.repositories.projects import ProjectRepository
from ...db.session import get_db_session
from ...schemas.projects import ProjectCreate, ProjectResponse

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


def owner_id_for(user: CurrentUser) -> UUID:
    """Convert the Supabase subject claim to the UUID used by the schema."""

    try:
        return UUID(user.user_id)
    except ValueError as exc:
        raise AuthenticationError(
            "INVALID_TOKEN",
            "The access token subject is invalid.",
            "Sign in again and retry the request.",
        ) from exc


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ProjectResponse:
    """Create a project owned by the authenticated user."""

    project = ProjectRepository.create(session, owner_id_for(user), payload.name)
    return ProjectResponse.model_validate(project)


@router.get("", response_model=list[ProjectResponse])
def list_projects(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[ProjectResponse]:
    """List only projects owned by the authenticated user."""

    projects = ProjectRepository.list_for_owner(session, owner_id_for(user))
    return [ProjectResponse.model_validate(project) for project in projects]


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ProjectResponse:
    """Return a project only when it belongs to the authenticated user."""

    project = ProjectRepository.get_for_owner(session, project_id, owner_id_for(user))
    if project is None:
        raise ProjectNotFoundError()
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Response:
    """Delete a project only when it belongs to the authenticated user."""

    deleted = ProjectRepository.delete_for_owner(session, project_id, owner_id_for(user))
    if not deleted:
        raise ProjectNotFoundError()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
