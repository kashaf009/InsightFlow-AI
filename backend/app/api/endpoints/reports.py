"""Owner-scoped deterministic dashboard report endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.ownership import owner_id_for
from ...db.session import get_db_session
from ...schemas.reports import Report
from ...services.reports import build_owned_report

router = APIRouter(tags=["reports"])


@router.get("/api/v1/dashboards/{dashboard_id}/report", response_model=Report)
def get_dashboard_report(
    dashboard_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Report:
    """Compose a persisted-data-only report for one owned saved dashboard."""

    return build_owned_report(
        session,
        dashboard_id=dashboard_id,
        owner_id=owner_id_for(user),
        generated_at=datetime.now(UTC),
    )
