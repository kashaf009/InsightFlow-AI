"""Owner-scoped natural-language analysis routes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    AgentAnalysisNotFoundError,
    AgentAnalysisNotReadyError,
    AgentToolInvalidInputError,
    DashboardPersistenceError,
    DatasetNotFoundError,
    DatasetNotReadyError,
    DatasetVersionNotFoundError,
    request_id_for,
)
from ...core.limiter import limiter
from ...core.ownership import owner_id_for
from ...db.models import Run
from ...db.repositories.agent_events import AgentEventRepository
from ...db.repositories.analyses import AnalysesRepository
from ...db.repositories.dashboards import DashboardRepository
from ...db.repositories.datasets import DatasetRepository
from ...db.repositories.runs import sanitize_error_code
from ...db.session import get_db_session
from ...schemas.agent import AnalysisPlan
from ...schemas.analyses import (
    AnalysisCreateRequest,
    AnalysisDashboardCreate,
    AnalysisEnvelope,
    AnalysisEventView,
    AnalysisResponse,
)
from ...schemas.dashboards import DashboardDetail
from ...services.analysis_tasks import process_analysis_run
from ...services.dashboards import resolve_dashboard_widgets
from ...services.storage import StorageAdapter, get_cleaned_storage

router = APIRouter(tags=["analyses"])

_STORED_RESULT_UNAVAILABLE = "The stored analysis result is unavailable."


@router.post(
    "/api/v1/datasets/{dataset_id}/analyses",
    response_model=AnalysisResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit("5/hour")
def create_analysis(
    dataset_id: UUID,
    payload: AnalysisCreateRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> AnalysisResponse:
    """Queue one bounded analysis for an owned, ready dataset version."""

    owner_id = owner_id_for(user)
    if payload.version_id is not None:
        dataset_result = DatasetRepository.get_dataset_version_for_owner(
            session,
            dataset_id=dataset_id,
            dataset_version_id=payload.version_id,
            owner_id=owner_id,
        )
        if dataset_result is None:
            raise DatasetVersionNotFoundError()
    else:
        dataset_result = DatasetRepository.get_latest_version_for_owner(
            session,
            dataset_id=dataset_id,
            owner_id=owner_id,
        )
        if dataset_result is None:
            raise DatasetNotFoundError()

    dataset, version = dataset_result
    if not version.parquet_storage_path:
        raise DatasetNotReadyError()

    run = AnalysesRepository.create_queued(
        session,
        project_id=dataset.project_id,
        owner_id=owner_id,
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        request_text=payload.request_text,
    )
    if run is None:
        raise DatasetNotFoundError()

    background_tasks.add_task(
        process_analysis_run,
        run.id,
        owner_id,
        request_id_for(request),
        settings,
        cleaned_storage,
    )
    return _response(session, run, owner_id)


@router.get("/api/v1/analyses/{analysis_id}", response_model=AnalysisResponse)
def get_analysis(
    analysis_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> AnalysisResponse:
    """Return a structured analysis only to the owning user."""

    owner_id = owner_id_for(user)
    run = AnalysesRepository.get_for_owner(session, analysis_id, owner_id)
    if run is None:
        raise AgentAnalysisNotFoundError()
    return _response(session, run, owner_id)


@router.post(
    "/api/v1/analyses/{analysis_id}/dashboard",
    response_model=DashboardDetail,
    status_code=status.HTTP_201_CREATED,
)
def save_analysis_dashboard(
    analysis_id: UUID,
    payload: AnalysisDashboardCreate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DashboardDetail:
    """Save a dashboard draft that only cites results from this analysis."""

    owner_id = owner_id_for(user)
    run = AnalysesRepository.get_for_owner(session, analysis_id, owner_id)
    if run is None:
        raise AgentAnalysisNotFoundError()
    if run.status != "succeeded" or run.dataset_id is None:
        raise AgentAnalysisNotReadyError()

    envelope = _envelope(run)
    if envelope is None or envelope.answer is None or envelope.answer.status != "succeeded":
        raise AgentAnalysisNotReadyError()

    allowed_result_ids = {result_id for tool in envelope.tools for result_id in tool.result_ids}
    if not allowed_result_ids:
        raise AgentAnalysisNotReadyError()
    for widget in payload.spec.widgets:
        if widget.result_id not in allowed_result_ids:
            raise AgentToolInvalidInputError(
                "The dashboard can only use results from this analysis."
            )

    dataset = DashboardRepository.get_owned_dataset(
        session,
        project_id=run.project_id,
        dataset_id=run.dataset_id,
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
            project_id=run.project_id,
            dataset_id=dataset.id,
            title=payload.title,
            spec_json=validation.spec.model_dump(mode="json"),
        )
    except SQLAlchemyError:
        session.rollback()
        raise DashboardPersistenceError() from None

    return DashboardDetail(
        id=dashboard.id,
        project_id=dashboard.project_id,
        dataset_id=dashboard.dataset_id,
        dataset_name=dataset.name,
        title=dashboard.title,
        spec=validation.spec,
        widgets=widgets,
        created_at=dashboard.created_at,
        updated_at=dashboard.updated_at,
    )


def _envelope(run: Run) -> AnalysisEnvelope | None:
    if not isinstance(run.summary_json, dict):
        return None
    try:
        return AnalysisEnvelope.model_validate(run.summary_json)
    except ValidationError:
        return None


def _plan(run: Run) -> AnalysisPlan | None:
    if not isinstance(run.plan_json, dict):
        return None
    try:
        return AnalysisPlan.model_validate(run.plan_json)
    except ValidationError:
        return None


def _response(session: Session, run: Run, owner_id: UUID) -> AnalysisResponse:
    envelope = _envelope(run)
    events = AgentEventRepository.list_for_run(session, run_id=run.id, owner_id=owner_id)
    error_message = envelope.error_message if envelope is not None else None
    if run.status in {"succeeded", "needs_input"} and envelope is None:
        error_message = _STORED_RESULT_UNAVAILABLE

    return AnalysisResponse(
        id=run.id,
        project_id=run.project_id,
        dataset_id=run.dataset_id,
        dataset_version_id=run.dataset_version_id,
        status=run.status,  # type: ignore[arg-type]
        request_text=run.request_text,
        plan=_plan(run),
        answer=envelope.answer if envelope is not None else None,
        steps=[_event_view(event) for event in events[:60]],
        error_code=sanitize_error_code(run.error_code),
        error_message=error_message,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def _event_view(event: Any) -> AnalysisEventView:
    payload = event.event_json if isinstance(event.event_json, dict) else {}
    result_ids: list[UUID] = []
    raw_ids = payload.get("result_ids")
    if isinstance(raw_ids, list):
        for raw in raw_ids[:12]:
            try:
                result_ids.append(UUID(str(raw)))
            except ValueError:
                continue
    tool = payload.get("tool")
    summary = payload.get("summary")
    error_code = payload.get("error_code")
    return AnalysisEventView(
        step_name=event.step_name,
        status=event.status,
        tool=tool if isinstance(tool, str) else None,
        summary=summary if isinstance(summary, str) else None,
        result_ids=result_ids,
        error_code=error_code if isinstance(error_code, str) else None,
        created_at=event.created_at,
    )
