"""Owner-scoped dashboard CRUD endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    AnalysisResultNotFoundError,
    DashboardNotFoundError,
    DashboardPersistenceError,
    DashboardSpecInvalidError,
    DatasetNotFoundError,
    ProjectNotFoundError,
)
from ...core.ownership import owner_id_for
from ...db.models import Dashboard, Dataset
from ...db.repositories.dashboards import DashboardRepository
from ...db.repositories.projects import ProjectRepository
from ...db.session import get_db_session
from ...schemas.dashboards import (
    DashboardCreate,
    DashboardDetail,
    DashboardListResponse,
    DashboardSpec,
    DashboardSummary,
    DashboardUpdate,
    DashboardWidgetView,
)
from ...services.dashboard_presentation import (
    build_dashboard_presentation,
    load_dataset_profile,
)
from ...services.dashboards import (
    resolve_dashboard_widgets,
    unavailable_dashboard_widgets,
)

router = APIRouter(tags=["dashboards"])


def _stored_spec(dashboard: Dashboard) -> DashboardSpec:
    try:
        return DashboardSpec.model_validate(dashboard.spec_json)
    except ValidationError:
        raise DashboardSpecInvalidError() from None


def _presentation(
    session: Session,
    *,
    dashboard: Dashboard,
    dataset: Dataset,
    widgets: list[DashboardWidgetView],
    owner_id: UUID,
):
    version_id = next(
        (widget.dataset_version_id for widget in widgets if widget.dataset_version_id),
        None,
    )
    profile = None
    profile_result_id = None
    if version_id is not None:
        try:
            loaded = load_dataset_profile(
                session,
                dataset_id=dashboard.dataset_id,
                owner_id=owner_id,
                version_id=version_id,
            )
        except SQLAlchemyError:
            loaded = None
        if loaded is not None:
            profile, profile_result_id = loaded
    return build_dashboard_presentation(
        widgets,
        title=dashboard.title,
        dataset_name=dataset.name,
        generated_at=dashboard.updated_at,
        profile=profile,
        profile_result_id=profile_result_id,
    )


def _detail(
    dashboard: Dashboard,
    dataset: Dataset,
    spec: DashboardSpec,
    widgets: list[DashboardWidgetView],
    presentation=None,
) -> DashboardDetail:
    return DashboardDetail(
        id=dashboard.id,
        project_id=dashboard.project_id,
        dataset_id=dashboard.dataset_id,
        dataset_name=dataset.name,
        title=dashboard.title,
        spec=spec,
        widgets=widgets,
        presentation=presentation,
        created_at=dashboard.created_at,
        updated_at=dashboard.updated_at,
    )


def _summary(dashboard: Dashboard, dataset: Dataset) -> DashboardSummary:
    spec = _stored_spec(dashboard)
    return DashboardSummary(
        id=dashboard.id,
        project_id=dashboard.project_id,
        dataset_id=dashboard.dataset_id,
        dataset_name=dataset.name,
        title=dashboard.title,
        widget_count=len(spec.widgets),
        created_at=dashboard.created_at,
        updated_at=dashboard.updated_at,
    )


def _owned_project(
    session: Session,
    *,
    project_id: UUID,
    owner_id: UUID,
) -> None:
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()


@router.post(
    "/api/v1/projects/{project_id}/dashboards",
    response_model=DashboardDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_dashboard(
    project_id: UUID,
    payload: DashboardCreate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DashboardDetail:
    """Validate and save a dashboard only for the project owner."""

    owner_id = owner_id_for(user)
    _owned_project(session, project_id=project_id, owner_id=owner_id)
    dataset = DashboardRepository.get_owned_dataset(
        session,
        project_id=project_id,
        dataset_id=payload.dataset_id,
        owner_id=owner_id,
    )
    if dataset is None:
        raise DatasetNotFoundError()

    validation, widgets = resolve_dashboard_widgets(
        session,
        dataset_id=dataset.id,
        owner_id=owner_id,
        spec=payload.spec,
    )
    try:
        dashboard = DashboardRepository.create(
            session,
            project_id=project_id,
            dataset_id=dataset.id,
            title=payload.title,
            spec_json=validation.spec.model_dump(mode="json"),
        )
    except SQLAlchemyError:
        session.rollback()
        raise DashboardPersistenceError() from None
    return _detail(
        dashboard,
        dataset,
        validation.spec,
        widgets,
        _presentation(
            session,
            dashboard=dashboard,
            dataset=dataset,
            widgets=widgets,
            owner_id=owner_id,
        ),
    )


@router.get(
    "/api/v1/projects/{project_id}/dashboards",
    response_model=DashboardListResponse,
)
def list_dashboards(
    project_id: UUID,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10_000),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DashboardListResponse:
    """List only the owner's dashboards, newest first and bounded."""

    owner_id = owner_id_for(user)
    _owned_project(session, project_id=project_id, owner_id=owner_id)
    rows, total = DashboardRepository.list_for_owner(
        session,
        project_id=project_id,
        owner_id=owner_id,
        limit=limit,
        offset=offset,
    )
    return DashboardListResponse(
        items=[_summary(dashboard, dataset) for dashboard, dataset in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/api/v1/dashboards/{dashboard_id}", response_model=DashboardDetail)
def get_dashboard(
    dashboard_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DashboardDetail:
    """Reload a saved dashboard with values from the persisted results."""

    owner_id = owner_id_for(user)
    row = DashboardRepository.get_for_owner(
        session,
        dashboard_id=dashboard_id,
        owner_id=owner_id,
    )
    if row is None:
        raise DashboardNotFoundError()
    dashboard, dataset = row
    spec = _stored_spec(dashboard)
    try:
        _validation, widgets = resolve_dashboard_widgets(
            session,
            dataset_id=dashboard.dataset_id,
            owner_id=owner_id,
            spec=spec,
        )
    except AnalysisResultNotFoundError:
        widgets = unavailable_dashboard_widgets(spec)
    return _detail(
        dashboard,
        dataset,
        spec,
        widgets,
        _presentation(
            session,
            dashboard=dashboard,
            dataset=dataset,
            widgets=widgets,
            owner_id=owner_id,
        ),
    )


@router.put("/api/v1/dashboards/{dashboard_id}", response_model=DashboardDetail)
def update_dashboard(
    dashboard_id: UUID,
    payload: DashboardUpdate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DashboardDetail:
    """Update a saved dashboard after revalidating any new spec."""

    owner_id = owner_id_for(user)
    row = DashboardRepository.get_for_owner(
        session,
        dashboard_id=dashboard_id,
        owner_id=owner_id,
    )
    if row is None:
        raise DashboardNotFoundError()
    dashboard, dataset = row
    spec = payload.spec or _stored_spec(dashboard)
    validation, widgets = resolve_dashboard_widgets(
        session,
        dataset_id=dashboard.dataset_id,
        owner_id=owner_id,
        spec=spec,
    )
    try:
        dashboard = DashboardRepository.update(
            session,
            dashboard=dashboard,
            title=payload.title,
            spec_json=(
                validation.spec.model_dump(mode="json") if payload.spec is not None else None
            ),
        )
    except SQLAlchemyError:
        session.rollback()
        raise DashboardPersistenceError() from None
    return _detail(
        dashboard,
        dataset,
        validation.spec,
        widgets,
        _presentation(
            session,
            dashboard=dashboard,
            dataset=dataset,
            widgets=widgets,
            owner_id=owner_id,
        ),
    )


@router.post("/api/v1/dashboards/{dashboard_id}/regenerate", response_model=DashboardDetail)
def regenerate_dashboard(
    dashboard_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DashboardDetail:
    """Revalidate and refresh a saved dashboard from its persisted metrics sources."""

    owner_id = owner_id_for(user)
    row = DashboardRepository.get_for_owner(
        session,
        dashboard_id=dashboard_id,
        owner_id=owner_id,
    )
    if row is None:
        raise DashboardNotFoundError()
    dashboard, dataset = row
    spec = _stored_spec(dashboard)
    try:
        validation, widgets = resolve_dashboard_widgets(
            session,
            dataset_id=dashboard.dataset_id,
            owner_id=owner_id,
            spec=spec,
        )
        normalized_spec = validation.spec
    except AnalysisResultNotFoundError:
        widgets = unavailable_dashboard_widgets(spec)
        normalized_spec = spec
    try:
        dashboard = DashboardRepository.update(
            session,
            dashboard=dashboard,
            title=None,
            spec_json=normalized_spec.model_dump(mode="json"),
        )
    except SQLAlchemyError:
        session.rollback()
        raise DashboardPersistenceError() from None
    return _detail(
        dashboard,
        dataset,
        normalized_spec,
        widgets,
        _presentation(
            session,
            dashboard=dashboard,
            dataset=dataset,
            widgets=widgets,
            owner_id=owner_id,
        ),
    )


@router.delete("/api/v1/dashboards/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dashboard(
    dashboard_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Response:
    """Delete a dashboard only when it belongs to the authenticated owner."""

    owner_id = owner_id_for(user)
    row = DashboardRepository.get_for_owner(
        session,
        dashboard_id=dashboard_id,
        owner_id=owner_id,
    )
    if row is None:
        raise DashboardNotFoundError()
    dashboard, _dataset = row
    try:
        DashboardRepository.delete(session, dashboard)
    except SQLAlchemyError:
        session.rollback()
        raise DashboardPersistenceError() from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
