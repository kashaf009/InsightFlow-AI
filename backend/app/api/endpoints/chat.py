"""Unified chat endpoints: uploads, live execution events, and HITL actions."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    AppError,
    ConversationNotFoundError,
    ProjectNotFoundError,
    UploadValidationError,
)
from ...core.ownership import owner_id_for
from ...db.models import AgentTask, AgentThought
from ...db.repositories.agent_tasks import ANALYSIS_TASK_TYPES, AgentTaskRepository
from ...db.repositories.agent_thoughts import AgentThoughtRepository
from ...db.repositories.conversations import ConversationRepository
from ...db.repositories.datasets import DatasetRepository
from ...db.repositories.messages import MessageRepository
from ...db.repositories.projects import ProjectRepository
from ...db.repositories.uploads import UploadRepository
from ...db.session import get_db_session
from ...schemas.chat import (
    AgentTaskResponse,
    AgentThoughtResponse,
    ChatActionRequest,
    ChatControlAccepted,
    ChatControlRequest,
    ChatControlStatus,
    ChatStateResponse,
    ConversationCreate,
    ConversationResponse,
    MessageResponse,
    UploadResponse,
)
from ...services.chat_control import request_pause, request_stop
from ...services.document_ingest import extension_for
from ...services.events import event_bus
from ...services.filename import sanitize_filename
from ...services.memory import retrieve, short_term_context
from ...services.orchestrator import start_task
from ...services.storage import StorageAdapter, get_cleaned_storage, get_storage

router = APIRouter(tags=["chat"])

_ACTIONS = ["dashboard", "report", "both", "follow_up"]
# The activity panel renders only recent thoughts; bounding the replay keeps
# long conversations from returning megabytes of stale activity rows.
_THOUGHT_REPLAY_LIMIT = 200
_PAUSABLE_STATUSES = frozenset({"pending", "running"})
_STOPPABLE_STATUSES = frozenset({"pending", "running", "paused"})
# A terminal replay still closes the SSE stream and gives late subscribers the
# typed control event instead of leaving them waiting for a live frame.
_STREAM_TERMINAL_STATUSES = frozenset(
    {"completed", "failed", "cancelled", "stopped", "paused"}
)


def _conversation_response(conversation) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        project_id=conversation.project_id,
        title=conversation.title,
        status=conversation.status,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _task_response(task: AgentTask) -> AgentTaskResponse:
    return AgentTaskResponse(
        id=task.id,
        conversation_id=task.conversation_id,
        task_type=task.task_type,
        status=task.status,
        progress_percent=task.progress_percent,
        current_step=task.current_step,
        step_index=task.step_index,
        completed_steps=list(task.completed_steps or []),
        result_json=task.result_json,
        error_json=task.error_json,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _thought_response(thought: AgentThought) -> AgentThoughtResponse:
    return AgentThoughtResponse(
        id=thought.id,
        task_id=thought.task_id,
        thought_type=thought.thought_type,
        content=thought.content,
        metadata_json=thought.metadata_json,
        created_at=thought.created_at,
    )


def _upload_response(upload) -> UploadResponse:
    return UploadResponse(
        id=upload.id,
        conversation_id=upload.conversation_id,
        dataset_id=upload.dataset_id,
        original_filename=upload.original_filename,
        content_type=upload.content_type,
        size_bytes=upload.size_bytes,
        status=upload.status,
        error_code=upload.error_code,
        metadata_json=upload.metadata_json,
        created_at=upload.created_at,
    )


def _owned_chat_conversation(
    session: Session,
    project_id: UUID,
    session_id: UUID,
    owner_id: UUID,
):
    conversation = ConversationRepository.get_for_owner(
        session, session_id, owner_id, surface="chat"
    )
    if conversation is None or conversation.project_id != project_id:
        raise ConversationNotFoundError()
    return conversation


def _control_chat_task(
    project_id: UUID,
    session_id: UUID,
    action: str,
    payload: ChatControlRequest | None,
    user: CurrentUser,
    session: Session,
) -> ChatControlAccepted:
    conversation = _owned_chat_conversation(
        session, project_id, session_id, owner_id_for(user)
    )
    task = AgentTaskRepository.get_active_for_conversation(session, conversation.id)
    if task is None or task.task_type not in ANALYSIS_TASK_TYPES:
        return ChatControlAccepted(task_id=None, status="idle", message="No active task.")
    if payload is not None and payload.task_id is not None and payload.task_id != task.id:
        raise AppError(
            409,
            "STALE_TASK",
            "That task is no longer active.",
            "Refresh the conversation and retry.",
        )

    allowed = _PAUSABLE_STATUSES if action == "pause" else _STOPPABLE_STATUSES
    if task.status not in allowed:
        return ChatControlAccepted(task_id=None, status="idle", message="No active task.")

    controlled_status: ChatControlStatus
    if action == "pause":
        request_pause(task.id)
        AgentTaskRepository.pause(session, task)
        controlled_status = "paused"
        message = "Paused by you."
    else:
        request_stop(task.id)
        AgentTaskRepository.stop(session, task)
        controlled_status = "stopped"
        message = "Stopped by you."

    event_bus.publish(
        conversation.id,
        {"type": "task", "task": _task_payload(task)},
    )
    event_bus.publish(
        conversation.id,
        {
            "type": controlled_status,
            "task_id": str(task.id),
            "status": controlled_status,
        },
    )
    event_bus.publish(
        conversation.id,
        {"type": "done", "task_id": str(task.id), "status": controlled_status},
    )
    return ChatControlAccepted(
        task_id=task.id,
        status=controlled_status,
        message=message,
    )


@router.post("/api/v1/projects/{project_id}/chat/sessions", response_model=ConversationResponse)
def create_session(
    project_id: UUID,
    payload: ConversationCreate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ConversationResponse:
    owner_id = owner_id_for(user)
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()
    conversation = ConversationRepository.create(session, project_id, owner_id, payload.title)
    return _conversation_response(conversation)


@router.get(
    "/api/v1/projects/{project_id}/chat/sessions", response_model=list[ConversationResponse]
)
def list_sessions(
    project_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[ConversationResponse]:
    owner_id = owner_id_for(user)
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()
    return [
        _conversation_response(conversation)
        for conversation in ConversationRepository.list_for_owner(session, project_id, owner_id)
    ]


@router.delete(
    "/api/v1/projects/{project_id}/chat/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_session(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> Response:
    """Delete a conversation and its persisted chat history for the owner."""

    owner_id = owner_id_for(user)
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()
    conversation = ConversationRepository.get_for_owner(
        session, session_id, owner_id, surface="chat"
    )
    if conversation is None or conversation.project_id != project_id:
        raise ConversationNotFoundError()
    try:
        ConversationRepository.delete(session, conversation)
    except SQLAlchemyError:
        session.rollback()
        raise AppError(
            503,
            "CONVERSATION_DELETE_FAILED",
            "The conversation could not be deleted.",
            "Try again in a moment.",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/api/v1/projects/{project_id}/chat/sessions/{session_id}/messages")
async def send_message(
    project_id: UUID,
    session_id: UUID,
    request: Request,
    content: str = Form(default=""),
    files: list[UploadFile] = File(default=[]),
    user: CurrentUser = Depends(get_current_user),
    db_session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageAdapter = Depends(get_storage),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
):
    """Persist the user turn and start the checkpointed pipeline."""

    owner_id = owner_id_for(user)
    conversation = ConversationRepository.get_for_owner(
        db_session, session_id, owner_id, surface="chat"
    )
    if conversation is None or conversation.project_id != project_id:
        raise ConversationNotFoundError()
    text = " ".join(content.split())
    if not text and not files:
        raise AppError(
            400,
            "EMPTY_MESSAGE",
            "Enter a message or attach a file.",
            "Type a request or choose a document, then retry.",
        )

    upload_ids: list[str] = []
    attachment_names: list[str] = []
    for file in files:
        payload = await file.read(settings.max_upload_bytes + 1)
        filename = file.filename or "upload"
        extension = extension_for(filename)
        if extension not in {
            ".csv",
            ".xlsx",
            ".json",
            ".ndjson",
            ".jsonl",
            ".pdf",
            ".txt",
            ".md",
            ".markdown",
        }:
            raise UploadValidationError(
                "UNSUPPORTED_FILE_TYPE",
                "This file type is not supported.",
                "Upload a CSV, Excel, JSON, PDF, TXT, or Markdown file, then retry.",
            )
        safe_name = sanitize_filename(filename, extension or ".csv")
        upload_id = uuid4()
        storage_key = f"projects/{project_id}/uploads/{upload_id}/raw/{safe_name}"
        storage.put(storage_key, payload, file.content_type or "application/octet-stream")
        upload = UploadRepository.create(
            db_session,
            owner_id=owner_id,
            project_id=project_id,
            conversation_id=conversation.id,
            message_id=None,
            original_filename=safe_name,
            content_type=file.content_type,
            size_bytes=len(payload),
            storage_path=storage_key,
        )
        upload_ids.append(str(upload.id))
        attachment_names.append(safe_name)

    user_message = MessageRepository.create(
        db_session,
        conversation.id,
        "user",
        text or "Please analyze the attached document.",
        "file" if files else "text",
        {"upload_ids": upload_ids, "attachments": attachment_names},
    )
    if upload_ids:
        for upload_id in upload_ids:
            upload = UploadRepository.get_for_owner(db_session, UUID(upload_id), owner_id)
            if upload is not None:
                upload.message_id = user_message.id
                db_session.add(upload)
        db_session.commit()

    metadata = dict(conversation.metadata_json or {})
    state: dict[str, Any] = {
        "message": text,
        "upload_ids": upload_ids,
        "attachments": attachment_names,
        "short_term": short_term_context(db_session, conversation),
        "requested_at": datetime.now(UTC).isoformat(),
    }

    if not files:
        last_dataset = metadata.get("last_dataset") if isinstance(metadata, dict) else None
        dataset_id = None
        if isinstance(last_dataset, dict):
            dataset_id = last_dataset.get("dataset_id")
        if dataset_id:
            state["dataset_id"] = str(dataset_id)
            state["dataset_name"] = last_dataset.get("name") or "Previous dataset"
            result = DatasetRepository.get_latest_version_for_owner(
                db_session, dataset_id=UUID(str(dataset_id)), owner_id=owner_id
            )
            if result is not None:
                _dataset, version = result
                state["version_id"] = str(version.id)
            query = (text or state.get("dataset_name") or "previous analysis").strip()
            relevant = (
                retrieve(
                    db_session,
                    owner_id=owner_id,
                    project_id=project_id,
                    query=query,
                    limit=5,
                )
                if query
                else []
            )
            relevant_memories = [
                {
                    "id": str(memory.id),
                    "memory_type": memory.memory_type,
                    "content": memory.content[:200],
                    "importance_score": memory.importance_score,
                }
                for memory in relevant
            ]
            state["relevant_memories"] = relevant_memories
            _append_follow_up_message(db_session, conversation, text, relevant_memories)
        else:
            _append_assistant_message(
                db_session,
                conversation,
                "Upload a CSV, Excel, JSON, PDF, or text document to start the analysis. "
                "You can attach more than one file at a time.",
            )
            return {
                "message_id": str(user_message.id),
                "task_id": None,
                "status": "awaiting_upload",
            }

    task = AgentTaskRepository.create(
        db_session,
        conversation.id,
        project_id,
        owner_id,
        task_type="upload_process" if files else "analyze",
        state_json=state,
    )
    ConversationRepository.touch(db_session, conversation)
    start_task(task.id, settings, storage, cleaned_storage)
    return {
        "message_id": str(user_message.id),
        "task_id": str(task.id),
        "status": "processing",
    }


@router.post(
    "/api/v1/projects/{project_id}/chat/sessions/{session_id}/actions",
    response_model=AgentTaskResponse,
)
async def chat_action(
    project_id: UUID,
    session_id: UUID,
    payload: ChatActionRequest,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageAdapter = Depends(get_storage),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> AgentTaskResponse:
    """Record the human decision and resume the same checkpointed task."""

    owner_id = owner_id_for(user)
    conversation = ConversationRepository.get_for_owner(
        session, session_id, owner_id, surface="chat"
    )
    if conversation is None or conversation.project_id != project_id:
        raise ConversationNotFoundError()
    task = AgentTaskRepository.get_active_for_conversation(session, conversation.id)
    if task is None or task.status != "waiting_human":
        raise AppError(
            409,
            "NO_PENDING_DECISION",
            "There is no pending analysis decision.",
            "Send a new request or upload a document, then retry.",
        )
    state = dict(task.state_json or {})
    state["action"] = payload.action
    AgentTaskRepository.set_action(session, task, payload.action, state_json=state)
    ConversationRepository.update_metadata(
        session,
        conversation,
        {
            **(conversation.metadata_json or {}),
            "pending_action": payload.action,
        },
    )
    start_task(task.id, settings, storage, cleaned_storage)
    return _task_response(task)


@router.post(
    "/api/v1/projects/{project_id}/chat/sessions/{session_id}/pause",
    response_model=ChatControlAccepted,
)
def pause_chat_task(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    payload: ChatControlRequest | None = None,
) -> ChatControlAccepted:
    """Pause the active run while preserving its checkpoint and files."""

    return _control_chat_task(project_id, session_id, "pause", payload, user, session)


@router.post(
    "/api/v1/projects/{project_id}/chat/sessions/{session_id}/stop",
    response_model=ChatControlAccepted,
)
def stop_chat_task(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    payload: ChatControlRequest | None = None,
) -> ChatControlAccepted:
    """End the current run without deleting the chat or its artifacts."""

    return _control_chat_task(project_id, session_id, "stop", payload, user, session)


@router.get(
    "/api/v1/projects/{project_id}/chat/sessions/{session_id}/state",
    response_model=ChatStateResponse,
)
def get_chat_state(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db_session: Session = Depends(get_db_session),
) -> ChatStateResponse:
    owner_id = owner_id_for(user)
    conversation = ConversationRepository.get_for_owner(
        db_session, session_id, owner_id, surface="chat"
    )
    if conversation is None or conversation.project_id != project_id:
        raise ConversationNotFoundError()

    messages = MessageRepository.list_for_conversation(db_session, session_id)
    uploads = UploadRepository.list_for_conversation(db_session, session_id, owner_id)
    active_task = AgentTaskRepository.get_active_for_conversation(db_session, session_id)
    thoughts = AgentThoughtRepository.list_for_conversation(
        db_session,
        session_id,
        limit=_THOUGHT_REPLAY_LIMIT,
    )
    waiting = active_task is not None and active_task.status == "waiting_human"
    human_prompt = None
    if waiting and isinstance(active_task.state_json, dict):
        human_prompt = active_task.state_json.get("human_prompt")

    return ChatStateResponse(
        conversation=_conversation_response(conversation),
        messages=[
            MessageResponse(
                id=message.id,
                conversation_id=message.conversation_id,
                role=message.role,
                content=message.content,
                content_type=message.content_type,
                metadata_json=message.metadata_json,
                created_at=message.created_at,
            )
            for message in messages
        ],
        uploads=[_upload_response(upload) for upload in uploads],
        active_task=_task_response(active_task) if active_task else None,
        thoughts=[_thought_response(thought) for thought in thoughts],
        needs_human_input=waiting,
        human_prompt=human_prompt,
        actions=_ACTIONS if waiting else [],
    )


@router.get("/api/v1/projects/{project_id}/chat/sessions/{session_id}/stream")
async def stream_chat(
    project_id: UUID,
    session_id: UUID,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db_session: Session = Depends(get_db_session),
):
    """Replay persisted events, then tail live events until the turn finishes."""

    owner_id = owner_id_for(user)
    conversation = ConversationRepository.get_for_owner(
        db_session, session_id, owner_id, surface="chat"
    )
    if conversation is None or conversation.project_id != project_id:
        raise ConversationNotFoundError()

    async def event_generator():
        queue = event_bus.subscribe(conversation.id)
        last_seen = datetime.min.replace(tzinfo=UTC)
        try:
            thoughts = AgentThoughtRepository.list_for_conversation(
                db_session,
                conversation.id,
                limit=_THOUGHT_REPLAY_LIMIT,
            )
            for thought in thoughts:
                yield _sse(
                    "thought",
                    {
                        "type": "thought",
                        "id": str(thought.id),
                        "task_id": str(thought.task_id),
                        "thought_type": thought.thought_type,
                        "content": thought.content,
                        "metadata": thought.metadata_json,
                        "created_at": thought.created_at.isoformat(),
                    },
                )
                last_seen = thought.created_at
            task = AgentTaskRepository.get_latest_for_conversation(db_session, conversation.id)
            if task is not None and task.task_type in ANALYSIS_TASK_TYPES:
                replay, finished = _task_replay_events(task)
                for event in replay:
                    yield event
                if finished:
                    return

            idle_seconds = 0
            while idle_seconds < 300:
                if await request.is_disconnected():
                    return
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=1.0)
                    yield _sse(event.get("type", "message"), event)
                    if event.get("type") in {
                        "done",
                        "error",
                        "human_input",
                        "paused",
                        "stopped",
                    }:
                        return
                    continue
                except TimeoutError:
                    idle_seconds += 1

                db_session.expire_all()
                fresh = list(
                    db_session.scalars(
                        select(AgentThought)
                        .where(AgentThought.conversation_id == conversation.id)
                        .where(AgentThought.created_at > last_seen)
                        .order_by(AgentThought.created_at, AgentThought.id)
                    )
                )
                for thought in fresh:
                    yield _sse(
                        "thought",
                        {
                            "type": "thought",
                            "id": str(thought.id),
                            "task_id": str(thought.task_id),
                            "thought_type": thought.thought_type,
                            "content": thought.content,
                            "metadata": thought.metadata_json,
                            "created_at": thought.created_at.isoformat(),
                        },
                    )
                    last_seen = thought.created_at
                task = AgentTaskRepository.get_latest_for_conversation(
                    db_session, conversation.id
                )
                if task is not None and task.task_type in ANALYSIS_TASK_TYPES:
                    replay, finished = _task_replay_events(task)
                    for event in replay:
                        yield event
                    if finished:
                        return
                if idle_seconds % 15 == 0:
                    yield ": keep-alive\n\n"
        finally:
            event_bus.unsubscribe(conversation.id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _task_replay_events(task: AgentTask) -> tuple[list[str], bool]:
    """Build durable stream frames for a task found on reconnect."""

    events = [_sse("task", {"type": "task", "task": _task_payload(task)})]
    if task.status in _STREAM_TERMINAL_STATUSES:
        if task.status in {"paused", "stopped"}:
            events.append(
                _sse(
                    task.status,
                    {
                        "type": task.status,
                        "task_id": str(task.id),
                        "status": task.status,
                    },
                )
            )
        events.append(
            _sse("done", {"type": "done", "task_id": str(task.id), "status": task.status})
        )
        return events, True
    if task.status == "waiting_human":
        events.append(
            _sse(
                "human_input",
                {
                    "type": "human_input",
                    "task_id": str(task.id),
                    "prompt": (task.state_json or {}).get("human_prompt"),
                    "actions": _ACTIONS,
                },
            )
        )
        return events, True
    return events, False


def _task_payload(task: AgentTask) -> dict[str, Any]:
    return {
        "id": str(task.id),
        "status": task.status,
        "progress_percent": task.progress_percent,
        "current_step": task.current_step,
        "completed_steps": list(task.completed_steps or []),
        "step_index": task.step_index,
        "error": task.error_json,
    }


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _append_assistant_message(session: Session, conversation, content: str) -> None:
    MessageRepository.create(session, conversation.id, "assistant", content, "text", {})
    ConversationRepository.touch(session, conversation)


def _append_follow_up_message(
    session: Session, conversation, content: str, relevant_memories: list | None = None
) -> None:
    if not content:
        return
    memories = relevant_memories or []
    if memories:
        snippets: list[str] = []
        for item in memories[:3]:
            text = (
                item.get("content", "") if isinstance(item, dict) else getattr(item, "content", "")
            )
            if text:
                snippets.append(str(text)[:120])
        if snippets:
            message = (
                "I'm using stored analysis context for your follow-up. "
                f"Relevant notes from prior work: {'; '.join(snippets)}"
            )
            _append_assistant_message(session, conversation, message)
            return
    _append_assistant_message(
        session,
        conversation,
        "I'm using the stored analysis context to answer your follow-up.",
    )
