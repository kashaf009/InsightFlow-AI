"""Chat interface endpoints with streaming and agent state."""

from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import ProjectNotFoundError
from ...core.limiter import limiter
from ...core.ownership import owner_id_for
from ...db.repositories.agent_tasks import AgentTaskRepository
from ...db.repositories.conversations import ConversationRepository
from ...db.repositories.messages import MessageRepository
from ...db.repositories.projects import ProjectRepository
from ...db.session import get_db_session
from ...schemas.chat import (
    AgentTaskResponse,
    AgentThoughtResponse,
    ChatStateResponse,
    ConversationCreate,
    ConversationResponse,
    MessageCreate,
    MessageResponse,
)
from ...services.chat_agent import process_chat_message, stream_agent_thoughts

router = APIRouter(tags=["chat"])


@router.post("/api/v1/projects/{project_id}/chat/sessions", response_model=ConversationResponse)
@limiter.limit("30/hour")
def create_session(
    request: Request,
    project_id: UUID,
    payload: ConversationCreate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ConversationResponse:
    owner_id = owner_id_for(user)
    project = ProjectRepository.get_for_owner(session, project_id, owner_id)
    if project is None:
        raise ProjectNotFoundError()

    conversation = ConversationRepository.create(session, project_id, owner_id, payload.title)
    return ConversationResponse(
        id=conversation.id,
        project_id=conversation.project_id,
        title=conversation.title,
        status=conversation.status,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


@router.get("/api/v1/projects/{project_id}/chat/sessions", response_model=list[ConversationResponse])
def list_sessions(
    project_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[ConversationResponse]:
    owner_id = owner_id_for(user)
    project = ProjectRepository.get_for_owner(session, project_id, owner_id)
    if project is None:
        raise ProjectNotFoundError()

    conversations = ConversationRepository.list_for_owner(session, project_id, owner_id)
    return [
        ConversationResponse(
            id=c.id,
            project_id=c.project_id,
            title=c.title,
            status=c.status,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in conversations
    ]


@router.post("/api/v1/projects/{project_id}/chat/sessions/{session_id}/messages")
@limiter.limit("60/hour")
async def send_message(
    request: Request,
    project_id: UUID,
    session_id: UUID,
    content: str = Form(...),
    file: UploadFile | None = File(default=None),
    user: CurrentUser = Depends(get_current_user),
    db_session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
):
    owner_id = owner_id_for(user)
    conversation = ConversationRepository.get_for_owner(db_session, session_id, owner_id)
    if conversation is None or conversation.project_id != project_id:
        raise ProjectNotFoundError()

    # Create user message
    user_message = MessageRepository.create(
        db_session, session_id, "user", content, "text" if file is None else "file"
    )

    # Process message with agent (async/background) and return task info
    task = await process_chat_message(
        db_session, conversation, user_message, file, settings, owner_id
    )

    return {
        "message_id": str(user_message.id),
        "task_id": str(task.id) if task else None,
        "status": "processing",
    }


@router.get("/api/v1/projects/{project_id}/chat/sessions/{session_id}/stream")
async def stream_chat(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db_session: Session = Depends(get_db_session),
):
    owner_id = owner_id_for(user)
    conversation = ConversationRepository.get_for_owner(db_session, session_id, owner_id)
    if conversation is None or conversation.project_id != project_id:
        raise ProjectNotFoundError()

    async def event_generator():
        async for event in stream_agent_thoughts(db_session, session_id):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/api/v1/projects/{project_id}/chat/sessions/{session_id}/state", response_model=ChatStateResponse)
def get_chat_state(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db_session: Session = Depends(get_db_session),
) -> ChatStateResponse:
    owner_id = owner_id_for(user)
    conversation = ConversationRepository.get_for_owner(db_session, session_id, owner_id)
    if conversation is None or conversation.project_id != project_id:
        raise ProjectNotFoundError()

    messages = MessageRepository.list_for_conversation(db_session, session_id)
    active_task = AgentTaskRepository.get_active_for_conversation(db_session, session_id)

    thoughts = []
    needs_human_input = False
    human_prompt = None
    if active_task and active_task.status == "waiting_human":
        needs_human_input = True
        human_prompt = active_task.state_json.get("human_prompt")

    return ChatStateResponse(
        conversation=ConversationResponse(
            id=conversation.id,
            project_id=conversation.project_id,
            title=conversation.title,
            status=conversation.status,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        ),
        messages=[
            MessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                role=m.role,
                content=m.content,
                content_type=m.content_type,
                metadata_json=m.metadata_json,
                created_at=m.created_at,
            )
            for m in messages
        ],
        active_task=AgentTaskResponse(
            id=active_task.id,
            conversation_id=active_task.conversation_id,
            task_type=active_task.task_type,
            status=active_task.status,
            progress_percent=active_task.progress_percent,
            current_step=active_task.current_step,
            result_json=active_task.result_json,
            error_json=active_task.error_json,
            created_at=active_task.created_at,
            updated_at=active_task.updated_at,
        )
        if active_task
        else None,
        thoughts=[
            AgentThoughtResponse(
                id=t.id,
                task_id=t.task_id,
                thought_type=t.thought_type,
                content=t.content,
                metadata_json=t.metadata_json,
                created_at=t.created_at,
            )
            for t in thoughts
        ],
        needs_human_input=needs_human_input,
        human_prompt=human_prompt,
    )
