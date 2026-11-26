"""Checkpointed orchestrator for the unified conversational data analyst.

The pipeline is deliberately explicit: ingest, assess, clean, validate, analyze,
summarize. Every stage writes its output to PostgreSQL before the next stage
starts, and the task row records the completed stage names. A restart can
therefore resume from the first missing stage, while the lease prevents two
workers from running the same task.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pyarrow.parquet as pq
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config.settings import Settings
from ..core.errors import AppError, UploadValidationError
from ..db.models import AgentTask, Conversation, Dataset, DatasetVersion, Run, RunStatus, RunType
from ..db.repositories.agent_tasks import ANALYSIS_TASK_TYPES, AgentTaskRepository
from ..db.repositories.agent_thoughts import AgentThoughtRepository
from ..db.repositories.cleaning import CleaningRepository
from ..db.repositories.conversations import ConversationRepository
from ..db.repositories.dashboards import DashboardRepository
from ..db.repositories.datasets import DatasetRepository
from ..db.repositories.messages import MessageRepository
from ..db.repositories.profiles import ProfileRepository
from ..db.repositories.reports import ReportRepository
from ..db.repositories.uploads import UploadRepository
from ..db.session import get_engine
from ..schemas.cleaning import (
    CleaningPlan,
    FlagDuplicatesOperation,
    MissingValuesOperation,
    NormalizeColumnNamesOperation,
)
from ..schemas.dashboards import DashboardSpec
from ..schemas.profiles import DatasetProfile
from ..services import chat_control
from ..services.agent_events import ARTIFACT_PHASE, STEP_PHASE, eta_payload, thought_event_name
from ..services.auto_analysis import (
    run_document_analysis,
    run_tabular_analysis,
)
from ..services.chat_artifacts import build_report_artifact
from ..services.cleaning import CleaningRuleError, clean_table
from ..services.dashboards import resolve_dashboard_widgets
from ..services.document_ingest import ingest_upload
from ..services.events import event_bus
from ..services.memory import refresh_short_term_summary, remember_analysis
from ..services.parquet import table_to_parquet
from ..services.profile import profile_parquet
from ..services.report_content import build_report_content
from ..services.storage import StorageAdapter
from ..services.task_estimates import task_snapshot

logger = logging.getLogger(__name__)

PIPELINE_STAGES = ("ingest", "assess", "clean", "validate", "analyze", "summarize")
ACTION_STAGES: dict[str, tuple[str, ...]] = {
    "dashboard": ("dashboard",),
    "report": ("report",),
    "both": ("dashboard", "report"),
    "follow_up": (),
}
STAGE_PROGRESS = {
    "ingest": 15,
    "assess": 30,
    "clean": 45,
    "validate": 55,
    "analyze": 78,
    "summarize": 92,
    "dashboard": 96,
    "report": 99,
}
STAGE_LABELS = {
    "ingest": "Inspecting and storing the uploaded file",
    "assess": "Assessing data quality",
    "clean": "Cleaning the dataset",
    "validate": "Validating the dataset",
    "analyze": "Analyzing the data",
    "summarize": "Preparing your summary",
    "dashboard": "Building your dashboard",
    "report": "Writing your report",
}
STAGE_ACTIVITY = {
    "ingest": "planning",
    "assess": "planning",
    "clean": "planning",
    "validate": "planning",
    "analyze": "researching",
    "summarize": "generating",
    "dashboard": "exporting",
    "report": "exporting",
}
STAGE_NARRATION = {
    "ingest": "Planning: inspecting your file and storing a private copy.",
    "assess": "Planning: checking quality before changing any values.",
    "clean": "Planning: cleaning only what needs fixing.",
    "validate": "Planning: validating the stored dataset.",
    "analyze": "Researching: exploring patterns in the persisted data.",
    "summarize": "Generating: preparing a concise summary of the findings.",
    "dashboard": "Exporting: building your dashboard.",
    "report": "Exporting: writing your report.",
}


def start_task(
    task_id: UUID,
    settings: Settings,
    raw_storage: StorageAdapter,
    cleaned_storage: StorageAdapter,
) -> None:
    """Schedule one task without blocking the HTTP response."""

    asyncio.create_task(
        asyncio.to_thread(run_task, task_id, settings, raw_storage, cleaned_storage)
    )


def recover_stale_tasks(
    settings: Settings,
    raw_storage: StorageAdapter,
    cleaned_storage: StorageAdapter,
) -> int:
    """Resume tasks whose lease expired after a restart."""

    if not settings.resolved_database_url:
        return 0
    try:
        with Session(get_engine(settings.resolved_database_url)) as session:
            tasks = AgentTaskRepository.list_recoverable(session, task_types=ANALYSIS_TASK_TYPES)
            task_ids = [task.id for task in tasks]
    except Exception:
        logger.debug("stale task recovery skipped", exc_info=False)
        return 0
    if task_ids:
        logger.info("recovering stale agent tasks count=%s", len(task_ids))
    for task_id in task_ids:
        start_task(task_id, settings, raw_storage, cleaned_storage)
    return len(task_ids)


def run_task(
    task_id: UUID,
    settings: Settings,
    raw_storage: StorageAdapter,
    cleaned_storage: StorageAdapter,
    *,
    engine=None,
) -> None:
    """Execute one task from its last checkpoint using a fresh session."""

    database_url = settings.resolved_database_url
    if engine is None and not database_url:
        return
    active_engine = engine or get_engine(database_url or "")
    with Session(active_engine) as session:
        task = session.get(AgentTask, task_id)
        if task is None or task.status in {
            "completed",
            "failed",
            "cancelled",
            "stopped",
            "paused",
        }:
            return
        if task.task_type not in ANALYSIS_TASK_TYPES:
            logger.debug(
                "agent task skipped for wrong worker task_id=%s type=%s", task.id, task.task_type
            )
            return
        if task.status == "waiting_human":
            return
        if not AgentTaskRepository.claim(session, task_id):
            return
        session.expire_all()
        task = session.get(AgentTask, task_id)
        if task is None:
            return
        conversation = session.get(Conversation, task.conversation_id)
        if conversation is None:
            AgentTaskRepository.fail(
                session,
                task,
                {"code": "CONVERSATION_NOT_FOUND", "message": "Conversation missing."},
            )
            return
        state = dict(task.state_json or {})
        completed = list(task.completed_steps or [])
        action = state.get("action")
        stages = list(PIPELINE_STAGES) if not action else list(ACTION_STAGES.get(action, ()))
        logger.info(
            "agent task run task_id=%s conversation_id=%s stages=%s completed=%s action=%s",
            task.id,
            task.conversation_id,
            len(stages),
            len(completed),
            action or "-",
        )

        chat_control.register(task.id)
        try:
            for stage in stages:
                if stage in completed:
                    continue
                if stage == "summarize" and action:
                    continue
                _check_chat_control(session, task)
                _emit_stage_start(session, task, stage)
                _publish_task(task)
                logger.info("agent stage start task_id=%s stage=%s", task.id, stage)
                stage_started = time.perf_counter()
                if stage in {"ingest", "analyze", "dashboard", "report"}:
                    try:
                        state = _execute_stage(
                            session,
                            task,
                            conversation,
                            stage,
                            state,
                            settings,
                            raw_storage,
                            cleaned_storage,
                        )
                    except Exception as exc:
                        if stage in {"dashboard", "report"}:
                            safe = _safe_error(exc)
                            state.setdefault("action_errors", {})[stage] = safe
                            logger.warning(
                                "agent stage degraded task_id=%s stage=%s code=%s duration_ms=%s",
                                task.id,
                                stage,
                                safe.get("code", "UNKNOWN"),
                                int((time.perf_counter() - stage_started) * 1000),
                            )
                            _emit(
                                session,
                                task,
                                "observation",
                                f"I could not finish the {stage}: {_safe_message(exc)}",
                            )
                            completed.append(stage)
                            _checkpoint(session, task, completed, stage, state)
                            _check_chat_control(session, task)
                            _emit_stage_complete(
                                session,
                                task,
                                stage,
                                status="warning",
                                message=f"I could not finish the {stage}: {_safe_message(exc)}",
                            )
                            continue
                        raise
                else:
                    state = _execute_stage(
                        session,
                        task,
                        conversation,
                        stage,
                        state,
                        settings,
                        raw_storage,
                        cleaned_storage,
                    )
                completed.append(stage)
                _checkpoint(session, task, completed, stage, state)
                _check_chat_control(session, task)
                _emit_stage_complete(session, task, stage)
                logger.info(
                    "agent stage complete task_id=%s stage=%s duration_ms=%s",
                    task.id,
                    stage,
                    int((time.perf_counter() - stage_started) * 1000),
                )
                if stage == "summarize":
                    _enter_human_loop(session, task, conversation, state)
                    return

            if action:
                _complete_action(session, task, conversation, state, action)
                return
        except chat_control.ChatPaused:
            AgentTaskRepository.pause(session, task)
            logger.info(
                "agent task paused task_id=%s conversation_id=%s",
                task.id,
                task.conversation_id,
            )
        except chat_control.ChatStopped:
            AgentTaskRepository.stop(session, task)
            logger.info(
                "agent task stopped task_id=%s conversation_id=%s",
                task.id,
                task.conversation_id,
            )
        except UploadValidationError as exc:
            _fail_task(
                session,
                task,
                conversation,
                state,
                code=exc.code,
                message=exc.message,
                next_step=exc.next_step,
            )
        except CleaningRuleError as exc:
            _fail_task(
                session,
                task,
                conversation,
                state,
                code=exc.code,
                message=exc.message,
                next_step="Upload a corrected file or ask a follow-up question.",
            )
        except AppError as exc:
            _fail_task(
                session,
                task,
                conversation,
                state,
                code=exc.code,
                message=exc.message,
                next_step=exc.next_step,
            )
        except Exception as exc:
            _fail_task(
                session,
                task,
                conversation,
                state,
                code="AGENT_FAILED",
                message="The analysis could not be completed.",
                next_step="Retry the request or upload the file again.",
                detail=_safe_message(exc),
            )
        finally:
            chat_control.clear(task.id)


def _check_chat_control(session: Session, task: AgentTask) -> None:
    """Observe durable status first, then the in-process fast signal."""

    session.refresh(task)
    if task.status == "stopped":
        raise chat_control.ChatStopped()
    if task.status == "paused":
        raise chat_control.ChatPaused()
    chat_control.raise_if_requested(task.id)


def _emit_stage_start(session: Session, task: AgentTask, stage: str) -> None:
    """Persist and broadcast the start of one narrated pipeline stage."""

    _emit(
        session,
        task,
        "action",
        STAGE_NARRATION.get(stage, f"Working on {stage}."),
        {
            "phase": STEP_PHASE,
            "node": stage,
            "status": "running",
            "stage": stage,
            "activity": STAGE_ACTIVITY.get(stage, "planning"),
        },
    )


def _emit_stage_complete(
    session: Session,
    task: AgentTask,
    stage: str,
    *,
    status: str = "completed",
    message: str | None = None,
) -> None:
    """Persist and broadcast the end of one narrated pipeline stage."""

    _emit(
        session,
        task,
        "observation",
        message or f"Finished: {STAGE_LABELS.get(stage, stage)}.",
        {
            "phase": STEP_PHASE,
            "node": stage,
            "status": status,
            "stage": stage,
            "activity": STAGE_ACTIVITY.get(stage, "planning"),
        },
    )


def _execute_stage(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    stage: str,
    state: dict[str, Any],
    settings: Settings,
    raw_storage: StorageAdapter,
    cleaned_storage: StorageAdapter,
) -> dict[str, Any]:
    if stage == "ingest":
        return _stage_ingest(
            session, task, conversation, state, settings, raw_storage, cleaned_storage
        )
    if stage == "assess":
        return _stage_assess(session, task, conversation, state, cleaned_storage)
    if stage == "clean":
        return _stage_clean(session, task, conversation, state, cleaned_storage)
    if stage == "validate":
        return _stage_validate(session, task, conversation, state, cleaned_storage)
    if stage == "analyze":
        return _stage_analyze(session, task, conversation, state, cleaned_storage)
    if stage == "summarize":
        return _stage_summarize(session, task, conversation, state)
    if stage == "dashboard":
        return _stage_dashboard(session, task, conversation, state)
    if stage == "report":
        return _stage_report(session, task, conversation, state)
    return state


def _stage_ingest(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
    settings: Settings,
    raw_storage: StorageAdapter,
    cleaned_storage: StorageAdapter,
) -> dict[str, Any]:
    upload_ids = [UUID(str(value)) for value in state.get("upload_ids") or []]
    if not upload_ids and state.get("dataset_id"):
        return state
    if not upload_ids:
        raise UploadValidationError(
            "NO_FILE",
            "There is no file to analyze in this request.",
            "Upload a CSV, Excel, JSON, PDF, or text document, then retry.",
        )

    _emit(
        session,
        task,
        "action",
        "I've received your file. I'm inspecting its structure and storing a private copy.",
    )
    ingested: list[dict[str, Any]] = []
    primary: dict[str, Any] | None = None
    for upload_id in upload_ids:
        upload = UploadRepository.get_for_owner(session, upload_id, task.owner_id)
        if upload is None:
            continue
        if upload.dataset_id is not None:
            dataset = session.get(Dataset, upload.dataset_id)
            if dataset is not None:
                version = session.scalar(
                    select(DatasetVersion)
                    .where(DatasetVersion.dataset_id == dataset.id)
                    .order_by(DatasetVersion.version)
                )
                if version is not None:
                    ingested.append(
                        {
                            "upload_id": str(upload.id),
                            "dataset_id": str(dataset.id),
                            "version_id": str(version.id),
                            "filename": upload.original_filename,
                            "kind": (dataset.schema_json or {}).get("kind", "tabular"),
                        }
                    )
                    primary = primary or ingested[-1]
                    continue
        if not upload.storage_path:
            continue
        content = raw_storage.get(upload.storage_path)
        result = ingest_upload(
            filename=upload.original_filename,
            content_type=upload.content_type,
            content=content,
            settings=settings,
            worksheet=(upload.metadata_json or {}).get("worksheet"),
        )
        dataset_id = uuid4()
        version_id = uuid4()
        dataset_name = Path(upload.original_filename).stem or "Uploaded dataset"
        artifact_key = f"projects/{task.project_id}/datasets/{dataset_id}/derived/v1/data.parquet"
        cleaned_storage.put(artifact_key, result.parquet_bytes, "application/vnd.apache.parquet")
        dataset, version = DatasetRepository.create_raw(
            session,
            dataset_id=dataset_id,
            version_id=version_id,
            project_id=task.project_id,
            name=dataset_name,
            source_filename=upload.original_filename,
            storage_path=upload.storage_path,
            row_count=result.row_count,
            column_count=result.column_count,
            schema_json={
                **result.schema_json,
                "columns": [
                    {"name": column, "position": position}
                    for position, column in enumerate(result.columns, start=1)
                ],
            },
        )
        DatasetRepository.set_parquet_storage_path(
            session,
            dataset_version_id=version.id,
            owner_id=task.owner_id,
            parquet_storage_path=artifact_key,
        )
        UploadRepository.set_status(
            session,
            upload,
            "ready",
            dataset_id=dataset.id,
            metadata_json={
                **(upload.metadata_json or {}),
                "kind": result.kind,
                "columns": list(result.columns),
                "row_count": result.row_count,
                "column_count": result.column_count,
            },
        )
        _profile_version(session, dataset, version, result.parquet_bytes)
        entry = {
            "upload_id": str(upload.id),
            "dataset_id": str(dataset.id),
            "version_id": str(version.id),
            "filename": upload.original_filename,
            "kind": result.kind,
            "row_count": result.row_count,
            "column_count": result.column_count,
            "columns": list(result.columns),
            "text": result.text,
        }
        ingested.append(entry)
        if primary is None or (primary.get("kind") == "document" and result.kind == "tabular"):
            primary = entry

    if primary is None:
        raise UploadValidationError(
            "NO_READABLE_FILE",
            "No readable file could be processed.",
            "Upload a supported file, then retry.",
        )

    state["uploads"] = [
        {key: value for key, value in item.items() if key != "text"} for item in ingested
    ]
    state["dataset_id"] = primary["dataset_id"]
    state["version_id"] = primary["version_id"]
    state["dataset_name"] = Path(str(primary["filename"])).stem or "Uploaded dataset"
    state["kind"] = primary.get("kind", "tabular")
    state["document_text"] = (primary.get("text") or "")[:200_000]

    if state["kind"] == "tabular":
        _emit(
            session,
            task,
            "observation",
            f"I've identified {primary['column_count']} columns and "
            f"{primary['row_count']:,} records in {primary['filename']}.",
        )
    else:
        _emit(
            session,
            task,
            "observation",
            f"I've extracted the text from {primary['filename']} ({primary['row_count']:,} lines).",
        )
    if len(ingested) > 1:
        _emit(
            session,
            task,
            "observation",
            f"I received {len(ingested)} files and will analyze "
            f"{primary['filename']} as the primary dataset.",
        )
    _append_message(
        session,
        conversation,
        f"I've received {primary['filename']} and inspected its structure.",
        metadata={"upload_ids": [item["upload_id"] for item in ingested]},
    )
    _update_conversation_metadata(
        conversation,
        {
            "uploads": state["uploads"],
            "last_dataset": {
                "dataset_id": state["dataset_id"],
                "name": state["dataset_name"],
            },
        },
        session,
    )
    return state


def _stage_assess(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
    cleaned_storage: StorageAdapter,
) -> dict[str, Any]:
    _emit(
        session,
        task,
        "action",
        "I'm checking for missing values, duplicate records, and inconsistent fields.",
    )
    dataset, version = _primary_version(session, state, task.owner_id)
    profile = _latest_profile(session, dataset, version, task.owner_id, cleaned_storage)
    if state.get("kind") == "document":
        state["assessment"] = {
            "needed": False,
            "reasons": ["Document text does not require tabular cleaning."],
            "profile": profile.model_dump(mode="json", by_alias=True),
        }
        _emit(session, task, "observation", "The document is ready for analysis.")
        return state

    reasons: list[str] = []
    if profile.duplicate_row_count:
        reasons.append(f"{profile.duplicate_row_count:,} duplicate rows detected.")
    if profile.missing_value_count:
        reasons.append(f"{profile.missing_value_count:,} missing values detected.")
    conversion_failures = [
        anomaly
        for anomaly in profile.anomalies
        if anomaly.kind in {"date_conversion_failure", "number_conversion_failure"}
    ]
    if conversion_failures:
        reasons.append("Some values need explicit type conversion.")
    state["assessment"] = {
        "needed": bool(reasons),
        "reasons": reasons or ["No material quality issues were detected."],
        "profile": profile.model_dump(mode="json", by_alias=True),
    }
    if reasons:
        _emit(
            session,
            task,
            "observation",
            "I found quality signals that need attention: " + " ".join(reasons),
        )
    else:
        _emit(
            session,
            task,
            "observation",
            "The dataset is already clean. I'm skipping unnecessary cleaning.",
        )
    return state


def _default_cleaning_plan(profile: DatasetProfile) -> CleaningPlan:
    """Build the deterministic baseline cleaning plan for an assessed dataset."""

    operations: list[Any] = [NormalizeColumnNamesOperation(operation="normalize_column_names")]
    missing_columns = [column.name for column in profile.columns if column.missing_count > 0]
    if missing_columns:
        operations.append(
            MissingValuesOperation(
                operation="missing_values", columns=missing_columns, policy="leave"
            )
        )
    operations.append(FlagDuplicatesOperation(operation="flag_duplicates"))
    return CleaningPlan(operations=operations)


def _stage_clean(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
    cleaned_storage: StorageAdapter,
) -> dict[str, Any]:
    dataset, source_version = _primary_version(session, state, task.owner_id)
    assessment = state.get("assessment") or {}
    profile_payload = assessment.get("profile") or {}
    if state.get("kind") == "document" or not assessment.get("needed"):
        state["cleaning"] = {
            "applied": False,
            "reasons": assessment.get("reasons") or ["The dataset is already clean."],
        }
        _emit(
            session,
            task,
            "observation",
            "Data cleaning was not required. Your original file is unchanged.",
        )
        return state

    existing = _existing_cleaned_version(session, dataset.id, source_version.id)
    if existing is not None:
        state["version_id"] = str(existing.id)
        state["cleaning"] = {
            "applied": True,
            "operations": ["A processed version was already available."],
            "version": existing.version,
        }
        return state

    profile = DatasetProfile.model_validate(profile_payload)
    plan = _default_cleaning_plan(profile)
    if not source_version.parquet_storage_path:
        raise ValueError("The stored dataset artifact is unavailable.")

    table = pq.read_table(BytesIO(cleaned_storage.get(source_version.parquet_storage_path)))
    result = clean_table(table, plan, allow_key_column_fill=False)
    run = Run(
        project_id=dataset.project_id,
        dataset_id=dataset.id,
        dataset_version_id=source_version.id,
        run_type=RunType.CLEANING.value,
        status=RunStatus.RUNNING.value,
        request_text="autonomous chat cleaning",
        plan_json={"plan": plan.model_dump(mode="json"), "approved": False},
        started_at=datetime.now(UTC),
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    artifact_version = DatasetRepository.latest_version_number(session, dataset_id=dataset.id) + 1
    artifact_key = (
        f"projects/{dataset.project_id}/datasets/{dataset.id}/derived/"
        f"v{artifact_version}/data.parquet"
    )
    cleaned_storage.put(
        artifact_key, table_to_parquet(result.table), "application/vnd.apache.parquet"
    )
    version = CleaningRepository.persist_cleaned_version(
        session,
        dataset=dataset,
        source_version=source_version,
        run_id=run.id,
        storage_path=artifact_key,
        row_count=result.table.num_rows,
        operations=[operation.model_dump(mode="json") for operation in result.summary.operations],
        approved_by=task.owner_id,
    )
    run.status = RunStatus.SUCCEEDED.value
    run.summary_json = {
        "row_count": result.table.num_rows,
        "column_count": result.table.num_columns,
        "format": "parquet",
        "kind": "cleaned_dataset",
        "version": version.version,
    }
    run.finished_at = datetime.now(UTC)
    session.add(run)
    session.commit()

    state["version_id"] = str(version.id)
    state["cleaning"] = {
        "applied": True,
        "operations": [operation.operation for operation in result.summary.operations],
        "version": version.version,
        "rows_after": result.table.num_rows,
    }
    _emit(
        session,
        task,
        "observation",
        "I created a cleaned version of the dataset. Your original upload is preserved.",
    )
    return state


def _stage_validate(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
    cleaned_storage: StorageAdapter,
) -> dict[str, Any]:
    dataset, version = _primary_version(session, state, task.owner_id)
    if state.get("kind") == "document":
        state["validation"] = {"status": "ready", "checks": []}
        _emit(session, task, "observation", "Document validation is complete.")
        return state
    if not version.parquet_storage_path:
        raise ValueError("The stored dataset artifact is unavailable.")
    parquet_bytes = cleaned_storage.get(version.parquet_storage_path)
    profile = _profile_version(session, dataset, version, parquet_bytes)
    state["assessment"] = {
        **(state.get("assessment") or {}),
        "profile": profile.model_dump(mode="json", by_alias=True),
    }
    _emit(
        session,
        task,
        "action",
        "I'm validating the mapped columns and confirming the dataset is ready for analysis.",
    )
    state["validation"] = {
        "status": "ready",
        "checks": [
            {
                "key": "artifact",
                "status": "passed",
                "summary": "Stored Parquet artifact is readable.",
            },
            {
                "key": "rows",
                "status": "passed" if profile.row_count > 0 else "action_required",
                "summary": f"{profile.row_count:,} rows available.",
            },
        ],
    }
    _emit(session, task, "observation", "Data validation is complete.")
    return state


def _stage_analyze(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
    cleaned_storage: StorageAdapter,
) -> dict[str, Any]:
    dataset, version = _primary_version(session, state, task.owner_id)
    _emit(
        session,
        task,
        "action",
        "I'm performing exploratory data analysis on the persisted dataset.",
    )
    if state.get("kind") == "document":
        text = state.get("document_text") or ""
        outcome = run_document_analysis(
            session,
            dataset=dataset,
            version=version,
            text=text,
            dataset_name=state.get("dataset_name") or dataset.name,
        )
    else:
        if not version.parquet_storage_path:
            raise ValueError("The stored dataset artifact is unavailable.")
        parquet_bytes = cleaned_storage.get(version.parquet_storage_path)
        profile_payload = (state.get("assessment") or {}).get("profile")
        profile = (
            DatasetProfile.model_validate(profile_payload)
            if profile_payload
            else profile_parquet(parquet_bytes)
        )
        outcome = run_tabular_analysis(
            session,
            dataset=dataset,
            version=version,
            owner_id=task.owner_id,
            profile=profile,
            parquet_bytes=parquet_bytes,
            dataset_name=state.get("dataset_name") or dataset.name,
        )

    state["analysis"] = outcome.summary
    state["result_ids"] = [str(result_id) for result_id in outcome.result_ids]
    state["analysis_run_id"] = str(outcome.analysis_run_id) if outcome.analysis_run_id else None
    state["dashboard_spec"] = (
        outcome.dashboard_spec.model_dump(mode="json") if outcome.dashboard_spec else None
    )
    state["dashboard_title"] = outcome.dashboard_title
    state["notes"] = outcome.notes
    if outcome.analysis_run_id is not None:
        remember_analysis(
            session,
            owner_id=task.owner_id,
            project_id=task.project_id,
            conversation_id=conversation.id,
            analysis_run_id=outcome.analysis_run_id,
            dataset_name=state.get("dataset_name") or dataset.name,
            summary=outcome.summary,
        )
    observations = outcome.summary.get("observations") or []
    if observations:
        _emit(
            session,
            task,
            "observation",
            "I've identified several important findings. " + str(observations[0]),
        )
    _update_conversation_metadata(
        conversation,
        {
            "last_analysis": {
                "analysis_run_id": state.get("analysis_run_id"),
                "dataset_id": state.get("dataset_id"),
                "summary": outcome.summary.get("headline"),
            }
        },
        session,
    )
    return state


def _stage_summarize(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
) -> dict[str, Any]:
    summary = state.get("analysis") or {}
    observations = [str(item) for item in summary.get("observations") or []]
    kpis = [item for item in summary.get("kpis") or [] if isinstance(item, dict)]
    lines = ["Your data analysis is complete!", ""]
    if summary.get("row_count") is not None:
        lines.append(
            f"I processed {int(summary['row_count']):,} records and identified "
            f"{len(observations)} key findings:"
        )
    else:
        lines.append("I completed the analysis and identified the following findings:")
    for index, observation in enumerate(observations[:6], start=1):
        lines.append(f"{index}. {observation}")
    if kpis:
        lines.append("")
        lines.append("Key performance indicators:")
        for kpi in kpis[:4]:
            label = str(kpi.get("label") or kpi.get("metric") or "Metric")
            value = kpi.get("value")
            unit = str(kpi.get("unit") or "")
            if isinstance(value, (int, float)):
                formatted = _format_metric(value, unit)
                lines.append(f"- {label}: {formatted}")
            else:
                lines.append(f"- {label}: unavailable")
    if state.get("notes"):
        lines.extend(["", *[str(note) for note in state["notes"]]])
    lines.extend(
        [
            "",
            "Your dataset has been successfully processed and analyzed.",
            "Would you like me to create a dashboard, generate a detailed report, or both?",
        ]
    )
    prompt = "\n".join(lines)
    state["human_prompt"] = prompt
    state["pending_action"] = "dashboard|report|both|follow_up"
    _append_message(
        session,
        conversation,
        prompt,
        metadata={
            "needs_human_input": True,
            "analysis_run_id": state.get("analysis_run_id"),
            "dashboard_spec_ready": state.get("dashboard_spec") is not None,
        },
    )
    _update_conversation_metadata(
        conversation,
        {"pending_action": "dashboard|report|both|follow_up"},
        session,
    )
    refresh_short_term_summary(session, conversation)
    _emit(session, task, "summary", "Analysis complete. I'm ready for your decision.")
    return state


def _stage_dashboard(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
) -> dict[str, Any]:
    if task.dashboard_id is not None:
        state["dashboard_id"] = str(task.dashboard_id)
        return state
    if state.get("kind") == "document" or not state.get("dashboard_spec"):
        state["dashboard_id"] = None
        _append_message(
            session,
            conversation,
            "I can't build a dashboard from this document because it has no revenue table. "
            "I can still generate a report or answer a follow-up question.",
        )
        return state
    dataset, _version = _primary_version(session, state, task.owner_id)
    spec = DashboardSpec.model_validate(state["dashboard_spec"])
    dashboard = DashboardRepository.create(
        session,
        project_id=task.project_id,
        dataset_id=dataset.id,
        title=str(state.get("dashboard_title") or f"{dataset.name} overview"),
        spec_json=spec.model_dump(mode="json"),
        conversation_id=conversation.id,
        analysis_run_id=_uuid_or_none(state.get("analysis_run_id")),
    )
    task.dashboard_id = dashboard.id
    session.add(task)
    session.commit()
    state["dashboard_id"] = str(dashboard.id)
    _append_message(
        session,
        conversation,
        "Your dashboard is ready. You can open it from the Dashboards page.",
        metadata={"dashboard_id": str(dashboard.id)},
    )
    _emit(session, task, "summary", "Dashboard created and saved.")
    return state


def _profile_result_id(session: Session, dataset_id: UUID, owner_id: UUID) -> UUID | None:
    """Return the stored profile result id so reports can cite their source."""

    run = ProfileRepository.get_latest_run(session, dataset_id=dataset_id, owner_id=owner_id)
    if run is None:
        return None
    result = ProfileRepository.get_result_for_run(
        session, dataset_id=dataset_id, run_id=run.id, owner_id=owner_id
    )
    return result.id if result is not None else None


def _stage_report(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
) -> dict[str, Any]:
    if task.report_id is not None:
        state["report_id"] = str(task.report_id)
        return state
    dataset, version = _primary_version(session, state, task.owner_id)
    profile_payload = (state.get("assessment") or {}).get("profile")
    profile = profile_payload if isinstance(profile_payload, dict) else None
    widget_views: list[dict[str, Any]] = []
    dashboard_id = _uuid_or_none(state.get("dashboard_id"))
    if dashboard_id is not None:
        row = DashboardRepository.get_for_owner(
            session, dashboard_id=dashboard_id, owner_id=task.owner_id
        )
        if row is not None:
            dashboard, _dataset = row
            try:
                spec = DashboardSpec.model_validate(dashboard.spec_json)
                _validation, widgets = resolve_dashboard_widgets(
                    session,
                    dataset_id=dashboard.dataset_id,
                    owner_id=task.owner_id,
                    spec=spec,
                )
                widget_views = [widget.model_dump(mode="json") for widget in widgets]
            except Exception:
                widget_views = []
    content = build_report_content(
        project_id=task.project_id,
        dataset_id=dataset.id,
        dataset_name=state.get("dataset_name") or dataset.name,
        conversation_id=conversation.id,
        analysis_run_id=_uuid_or_none(state.get("analysis_run_id")),
        dashboard_id=dashboard_id,
        analysis_summary=state.get("analysis") or {},
        profile=profile,
        cleaning=state.get("cleaning"),
        dashboard_spec=state.get("dashboard_spec"),
        widget_views=widget_views,
        generated_at=datetime.now(UTC),
        profile_result_id=_profile_result_id(session, dataset.id, task.owner_id),
        mapping=dataset.column_mapping,
    )
    report = ReportRepository.create(
        session,
        owner_id=task.owner_id,
        project_id=task.project_id,
        dataset_id=dataset.id,
        conversation_id=conversation.id,
        analysis_run_id=_uuid_or_none(state.get("analysis_run_id")),
        dashboard_id=dashboard_id,
        title=content.title,
        content_json=content.model_dump(mode="json"),
    )
    task.report_id = report.id
    session.add(task)
    session.commit()
    state["report_id"] = str(report.id)
    artifact = build_report_artifact(report.id, content)
    state.setdefault("artifacts", {})["report"] = artifact
    _append_message(
        session,
        conversation,
        "Your report is ready. You can open or export it from the Reports page.",
        metadata={"report_id": str(report.id), "artifact": artifact},
    )
    _emit(
        session,
        task,
        "artifact",
        f"Report ready: {content.title}.",
        {
            **artifact,
            "artifact": artifact,
            "phase": ARTIFACT_PHASE,
            "node": "report",
            "status": "completed",
            "activity": "exporting",
        },
    )
    _emit(session, task, "summary", "Report created and saved.")
    return state


def _enter_human_loop(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
) -> None:
    AgentTaskRepository.waiting_human(
        session,
        task,
        progress_percent=100,
        current_step="Waiting for your decision",
        state_json=state,
    )
    _publish_task(task)
    event_bus.publish(
        conversation.id,
        {
            "type": "human_input",
            "task_id": str(task.id),
            "prompt": state.get("human_prompt"),
            "actions": ["dashboard", "report", "both", "follow_up"],
        },
    )
    event_bus.publish(conversation.id, {"type": "done", "task_id": str(task.id)})
    logger.info(
        "agent task waiting_human task_id=%s conversation_id=%s",
        task.id,
        conversation.id,
    )


def _complete_action(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
    action: str,
) -> None:
    if action == "follow_up":
        _append_message(
            session,
            conversation,
            "Of course. Ask your follow-up question and I'll use the stored analysis context.",
        )
    result = {
        "action": action,
        "dashboard_id": state.get("dashboard_id"),
        "report_id": state.get("report_id"),
        "analysis_run_id": state.get("analysis_run_id"),
        "artifacts": state.get("artifacts") or {},
        "action_errors": state.get("action_errors") or {},
    }
    AgentTaskRepository.complete(session, task, result, state_json={**state, "action": None})
    logger.info(
        "agent task action complete task_id=%s conversation_id=%s action=%s",
        task.id,
        conversation.id,
        action,
    )
    _update_conversation_metadata(
        conversation,
        {
            "pending_action": None,
            "last_action": action,
            "last_dashboard_id": state.get("dashboard_id"),
            "last_report_id": state.get("report_id"),
        },
        session,
    )
    logger.info(
        "agent task action complete task_id=%s conversation_id=%s action=%s",
        task.id,
        conversation.id,
        action,
    )
    _publish_task(task)
    event_bus.publish(
        conversation.id,
        {"type": "done", "task_id": str(task.id), "result": result},
    )


def _checkpoint(
    session: Session,
    task: AgentTask,
    completed: list[str],
    stage: str,
    state: dict[str, Any],
) -> None:
    AgentTaskRepository.checkpoint(
        session,
        task,
        step_index=len(completed),
        completed_steps=completed,
        progress_percent=STAGE_PROGRESS.get(stage, task.progress_percent),
        current_step=STAGE_LABELS.get(stage, stage),
        state_json=state,
    )
    _publish_task(task)


def _publish_task(task: AgentTask) -> None:
    event_bus.publish(task.conversation_id, {"type": "task", "task": task_snapshot(task)})
    event_bus.publish(task.conversation_id, eta_payload(task))


def _emit(
    session: Session,
    task: AgentTask,
    kind: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist one thought row and publish its typed live event.

    Only ``thought`` rows are persisted. The source node and status stay in
    ``metadata_json`` so replay can rebuild the same typed event.
    """

    stored_metadata = dict(metadata or {})
    stored_metadata.setdefault("kind", kind)
    stored_metadata.setdefault("phase", STEP_PHASE)
    stored_metadata.setdefault("node", "analysis")
    stored_metadata.setdefault("status", kind)
    thought = AgentThoughtRepository.create(
        session,
        task.id,
        task.conversation_id,
        "thought",
        content,
        stored_metadata,
    )
    event: dict[str, Any] = {
        "type": thought_event_name(stored_metadata),
        "id": str(thought.id),
        "task_id": str(task.id),
        "thought_type": "thought",
        "content": thought.content,
        "metadata": stored_metadata,
        "created_at": thought.created_at.isoformat(),
    }
    artifact = stored_metadata.get("artifact")
    if isinstance(artifact, dict):
        event["artifact"] = artifact
    event_bus.publish(task.conversation_id, event)


def _append_message(
    session: Session,
    conversation: Conversation,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    MessageRepository.create(
        session,
        conversation.id,
        "assistant",
        content,
        "text",
        metadata or {},
    )
    ConversationRepository.touch(session, conversation)


def _update_conversation_metadata(
    conversation: Conversation,
    updates: dict[str, Any],
    session: Session,
) -> None:
    metadata = dict(conversation.metadata_json or {})
    metadata.update(updates)
    ConversationRepository.update_metadata(session, conversation, metadata)


def _fail_task(
    session: Session,
    task: AgentTask,
    conversation: Conversation,
    state: dict[str, Any],
    *,
    code: str,
    message: str,
    next_step: str,
    detail: str | None = None,
) -> None:
    error = {"code": code, "message": message, "next_step": next_step}
    if detail:
        error["detail"] = detail[:300]
    logger.warning(
        "agent task failed task_id=%s conversation_id=%s code=%s",
        task.id,
        conversation.id,
        code,
    )
    AgentTaskRepository.fail(session, task, error, state_json=state)
    _emit(session, task, "observation", f"I couldn't complete the request. {message}")
    _append_message(
        session,
        conversation,
        f"I couldn't complete the request. {message} {next_step}",
        metadata={"error": error},
    )
    event_bus.publish(
        task.conversation_id,
        {"type": "error", "task_id": str(task.id), "error": error},
    )
    event_bus.publish(task.conversation_id, {"type": "done", "task_id": str(task.id)})


def _primary_version(
    session: Session, state: dict[str, Any], owner_id: UUID
) -> tuple[Dataset, DatasetVersion]:
    version_id = state.get("version_id")
    if version_id:
        result = DatasetRepository.get_version_for_owner(
            session, dataset_version_id=UUID(str(version_id)), owner_id=owner_id
        )
        if result is not None:
            return result
    dataset_id = state.get("dataset_id")
    if not dataset_id:
        raise ValueError("The task is missing its dataset reference.")
    result = DatasetRepository.get_latest_version_for_owner(
        session, dataset_id=UUID(str(dataset_id)), owner_id=owner_id
    )
    if result is None:
        raise ValueError("The dataset is unavailable.")
    return result


def _latest_profile(
    session: Session,
    dataset: Dataset,
    version: DatasetVersion,
    owner_id: UUID,
    cleaned_storage: StorageAdapter,
) -> DatasetProfile:
    run = ProfileRepository.get_latest_run(session, dataset_id=dataset.id, owner_id=owner_id)
    if run is not None:
        result = ProfileRepository.get_result_for_run(
            session, dataset_id=dataset.id, run_id=run.id, owner_id=owner_id
        )
        if result is not None:
            try:
                return DatasetProfile.model_validate(result.payload_json)
            except Exception:
                pass
    if version.parquet_storage_path:
        return profile_parquet(cleaned_storage.get(version.parquet_storage_path))
    raise ValueError("No stored quality profile is available for this dataset.")


def _profile_version(
    session: Session,
    dataset: Dataset,
    version: DatasetVersion,
    parquet_bytes: bytes,
) -> DatasetProfile:
    profile = profile_parquet(parquet_bytes)
    run = Run(
        project_id=dataset.project_id,
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        run_type=RunType.PROFILING.value,
        status=RunStatus.SUCCEEDED.value,
        request_text="autonomous chat profile",
        summary_json={
            "row_count": profile.row_count,
            "column_count": profile.column_count,
            "format": "profile",
            "kind": "quality_profile",
            "version": version.version,
        },
    )
    session.add(run)
    session.flush()
    ProfileRepository.add_result(
        session,
        dataset_id=dataset.id,
        run_id=run.id,
        payload=profile.model_dump(mode="json", by_alias=True),
    )
    session.commit()
    return profile


def _existing_cleaned_version(
    session: Session, dataset_id: UUID, parent_version_id: UUID
) -> DatasetVersion | None:
    return session.scalar(
        select(DatasetVersion)
        .where(
            DatasetVersion.dataset_id == dataset_id,
            DatasetVersion.parent_version_id == parent_version_id,
            DatasetVersion.kind == "cleaned",
        )
        .order_by(DatasetVersion.version.desc())
    )


def _format_metric(value: float, unit: str) -> str:
    if unit == "currency":
        return f"${value:,.2f}"
    if unit == "currency_per_order":
        return f"${value:,.2f} per order"
    if unit == "units":
        return f"{value:,.0f} units"
    if unit == "orders":
        return f"{value:,.0f} orders"
    return f"{value:,.2f}"


def _uuid_or_none(value: Any) -> UUID | None:
    if not value:
        return None
    try:
        return UUID(str(value))
    except ValueError:
        return None


def _safe_message(exc: Exception) -> str:
    return str(exc)[:300] or exc.__class__.__name__


def _safe_error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, AppError):
        return {"code": exc.code, "message": exc.message}
    if isinstance(exc, UploadValidationError):
        return {"code": exc.code, "message": exc.message}
    return {"code": "STAGE_FAILED", "message": _safe_message(exc)}
