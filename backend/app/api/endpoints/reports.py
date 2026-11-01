"""Owner-scoped deterministic dashboard report endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    AnalysisResultNotFoundError,
    DashboardNotFoundError,
    DashboardSpecInvalidError,
)
from ...core.ownership import owner_id_for
from ...db.repositories.dashboards import DashboardRepository
from ...db.repositories.profiles import ProfileRepository
from ...db.session import get_db_session
from ...schemas.dashboards import DashboardSpec
from ...schemas.profiles import DatasetProfile
from ...schemas.reports import Report
from ...services.dashboards import resolve_dashboard_widgets, unavailable_dashboard_widgets
from ...services.reports import build_report

router = APIRouter(tags=["reports"])


@router.get("/api/v1/dashboards/{dashboard_id}/report", response_model=Report)
def get_dashboard_report(
    dashboard_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Report:
    """Compose a persisted-data-only report for one owned saved dashboard."""

    owner_id = owner_id_for(user)
    row = DashboardRepository.get_for_owner(
        session,
        dashboard_id=dashboard_id,
        owner_id=owner_id,
    )
    if row is None:
        raise DashboardNotFoundError()
    dashboard, dataset = row

    try:
        spec = DashboardSpec.model_validate(dashboard.spec_json)
    except ValidationError:
        raise DashboardSpecInvalidError() from None

    try:
        _validation, widgets = resolve_dashboard_widgets(
            session,
            dataset_id=dashboard.dataset_id,
            owner_id=owner_id,
            spec=spec,
        )
    except AnalysisResultNotFoundError:
        widgets = unavailable_dashboard_widgets(spec)

    run = ProfileRepository.get_latest_run(
        session,
        dataset_id=dashboard.dataset_id,
        owner_id=owner_id,
    )
    profile_result = None
    if run is not None:
        profile_result = ProfileRepository.get_result_for_run(
            session,
            dataset_id=dashboard.dataset_id,
            run_id=run.id,
            owner_id=owner_id,
        )
    profile = None
    if profile_result is not None:
        try:
            profile = DatasetProfile.model_validate(profile_result.payload_json)
        except ValidationError:
            profile = None

    return build_report(
        dashboard=dashboard,
        dataset=dataset,
        widgets=widgets,
        profile=profile,
        generated_at=datetime.now(UTC),
    )
