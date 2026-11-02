"""Background execution of one bounded natural-language analysis run."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..config.settings import Settings
from ..core.errors import AppError
from ..db.models import RunStatus
from ..db.repositories.agent_events import AgentEventRepository
from ..db.repositories.analyses import AnalysesRepository
from ..db.repositories.datasets import DatasetRepository
from ..db.repositories.runs import RunRepository
from ..db.session import get_engine
from ..schemas.analyses import (
    AnalysisAnswerSummary,
    AnalysisEnvelope,
    AnalysisToolSummary,
)
from .agent import AgentBudgets, AgentRun, run_agent
from .agent_tools import ToolContext
from .llm import LLMConfigurationError, build_llm_client
from .storage import StorageAdapter


def _safe_envelope(run: AgentRun) -> AnalysisEnvelope:
    answer = run.answer
    return AnalysisEnvelope(
        answer=AnalysisAnswerSummary(
            status=answer.status,
            summary=answer.summary,
            observations=answer.observations,
            clarifying_question=answer.clarifying_question,
            missing_data=answer.missing_data,
            limitations=answer.limitations,
            recommendations=answer.recommendations,
        ),
        tools=[
            AnalysisToolSummary(
                tool=result.tool,
                status=result.status,
                summary=result.summary,
                result_ids=result.result_ids,
                error_code=result.error.code if result.error is not None else None,
            )
            for result in answer.tool_results
        ],
        tool_calls_used=run.tool_calls_used,
        total_tokens=run.total_tokens,
        elapsed_seconds=round(run.elapsed_seconds, 3),
    )


def _failure_envelope(message: str, *, tool_calls_used: int = 0) -> AnalysisEnvelope:
    return AnalysisEnvelope(
        error_message=message,
        tool_calls_used=tool_calls_used,
    )


def _safe_failure(exc: Exception) -> tuple[str, str]:
    """Map any failure to a stable code and a user-safe message."""

    if isinstance(exc, AppError):
        return exc.code, exc.message
    if isinstance(exc, LLMConfigurationError):
        return "AGENT_TOOL_FAILED", "The analysis service is not configured."
    return "AGENT_TOOL_FAILED", "The analysis could not be completed."


def process_analysis_run(
    run_id: UUID,
    owner_id: UUID,
    request_id: str,
    settings: Settings,
    storage: StorageAdapter,
) -> None:
    """Plan, execute, and persist one queued analysis using a fresh session."""

    database_url = settings.resolved_database_url
    if not database_url:
        return

    with Session(get_engine(database_url)) as session:
        run = AnalysesRepository.get_for_owner(session, run_id, owner_id)
        if run is None or run.status != RunStatus.QUEUED.value:
            return
        RunRepository.mark_running(session, run_id, owner_id)
        AgentEventRepository.add(
            session,
            run_id=run_id,
            request_id=request_id,
            step_name="run",
            status="started",
            event_json={"run_type": "analysis"},
        )

        if run.dataset_id is None or run.dataset_version_id is None:
            _record_failure(
                session,
                run_id=run_id,
                owner_id=owner_id,
                message="The analysis dataset is unavailable.",
                code="DATASET_NOT_READY",
            )
            return

        dataset_result = DatasetRepository.get_dataset_version_for_owner(
            session,
            dataset_id=run.dataset_id,
            dataset_version_id=run.dataset_version_id,
            owner_id=owner_id,
        )
        if dataset_result is None:
            _record_failure(
                session,
                run_id=run_id,
                owner_id=owner_id,
                message="The analysis dataset is unavailable.",
                code="DATASET_NOT_FOUND",
            )
            return
        dataset, version = dataset_result
        if not version.parquet_storage_path:
            _record_failure(
                session,
                run_id=run_id,
                owner_id=owner_id,
                message="The analysis dataset is not ready yet.",
                code="DATASET_NOT_READY",
            )
            return

        context = ToolContext(
            session=session,
            owner_id=owner_id,
            project_id=dataset.project_id,
            dataset_id=dataset.id,
            request_id=request_id,
            storage=storage,
            remaining_tool_calls=settings.agent_max_tool_calls,
        )

        def on_event(step_name: str, status: str, event_json: dict[str, object]) -> None:
            AgentEventRepository.add(
                session,
                run_id=run_id,
                request_id=request_id,
                step_name=step_name,
                status=status,
                event_json=event_json,
            )

        llm = None
        try:
            llm = build_llm_client(settings)
            result = run_agent(
                context=context,
                request_text=run.request_text or "",
                llm=llm,
                budgets=AgentBudgets.from_settings(settings),
                on_event=on_event,
            )
        except Exception as exc:
            try:
                session.rollback()
            except SQLAlchemyError:
                pass
            code, message = _safe_failure(exc)
            AgentEventRepository.add(
                session,
                run_id=run_id,
                request_id=request_id,
                step_name="run",
                status="failed",
                event_json={"error_code": code},
            )
            _record_failure(
                session,
                run_id=run_id,
                owner_id=owner_id,
                message=message,
                code=code,
            )
            return
        finally:
            close = getattr(llm, "close", None)
            if callable(close):
                close()

        envelope = _safe_envelope(result)
        if result.answer.status == "needs_input":
            status = RunStatus.NEEDS_INPUT
        elif result.answer.status == "succeeded":
            status = RunStatus.SUCCEEDED
        else:
            status = RunStatus.FAILED
        AgentEventRepository.add(
            session,
            run_id=run_id,
            request_id=request_id,
            step_name="run",
            status=status.value,
            event_json={
                "tool_calls_used": result.tool_calls_used,
                "total_tokens": result.total_tokens,
            },
        )
        AnalysesRepository.record_outcome(
            session,
            run_id=run_id,
            owner_id=owner_id,
            status=status,
            envelope=envelope.model_dump(mode="json"),
            plan_json=result.plan.model_dump(mode="json"),
            error_code="AGENT_TOOL_FAILED" if status == RunStatus.FAILED else None,
        )


def _record_failure(
    session: Session,
    *,
    run_id: UUID,
    owner_id: UUID,
    message: str,
    code: str,
) -> None:
    AnalysesRepository.record_outcome(
        session,
        run_id=run_id,
        owner_id=owner_id,
        status=RunStatus.FAILED,
        envelope=_failure_envelope(message).model_dump(mode="json"),
        error_code=code,
    )


__all__ = ["process_analysis_run"]
