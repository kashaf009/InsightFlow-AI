"""Blog workspace endpoints: sessions, message submission, and reload state."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...blog.memory import blog_long_term, blog_short_term
from ...blog.orchestration import find_client_request_task, start_blog_task
from ...blog.schemas import BlogBrief
from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    AppError,
    BlogDisabledError,
    ConversationNotFoundError,
    ProjectNotFoundError,
)
from ...core.ownership import owner_id_for
from ...db.models import AgentTask, AgentThought, BlogDocument, Conversation, Message
from ...db.readiness import assert_blog_schema
from ...db.repositories.agent_tasks import AgentTaskRepository
from ...db.repositories.agent_thoughts import AgentThoughtRepository
from ...db.repositories.blog import (
    BlogDocumentRepository,
    BlogImageRepository,
    BlogSourceRepository,
)
from ...db.repositories.conversations import ConversationRepository
from ...db.repositories.messages import MessageRepository
from ...db.repositories.projects import ProjectRepository
from ...db.session import get_db_session
from ...schemas.blog import (
    BlogDocumentSummary,
    BlogMessageAccepted,
    BlogMessageCreate,
    BlogSessionCreate,
    BlogSessionResponse,
    BlogStateResponse,
)
from ...schemas.chat import (
    AgentTaskResponse,
    AgentThoughtResponse,
    ConversationResponse,
    MessageResponse,
)

router = APIRouter(tags=["blog"])

_THOUGHT_REPLAY_LIMIT = 200


def _require_blog(settings: Settings) -> None:
    if not (settings.blog_enabled and settings.blog_configured):
        raise BlogDisabledError()


def _session_response(conversation: Conversation) -> BlogSessionResponse:
    return BlogSessionResponse(
        id=conversation.id,
        project_id=conversation.project_id,
        title=conversation.title,
        status=conversation.status,
        surface=getattr(conversation, "surface", "blog") or "blog",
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


def _message_response(message: Message) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,
        content=message.content,
        content_type=message.content_type,
        metadata_json=message.metadata_json,
        created_at=message.created_at,
    )


def _document_summary(session: Session, document: BlogDocument) -> BlogDocumentSummary:
    return BlogDocumentSummary(
        id=document.id,
        conversation_id=document.conversation_id,
        version=document.version,
        supersedes_id=document.supersedes_id,
        status=document.status,
        title=document.title,
        slug=document.slug,
        mode=document.mode,
        word_count=document.word_count,
        reading_time_minutes=document.reading_time_minutes,
        has_pdf=bool(document.pdf_storage_path),
        has_cover=document.cover_image_id is not None,
        source_count=len(BlogSourceRepository.list_for_blog(session, document.id)),
        image_count=len(BlogImageRepository.list_for_blog(session, document.id)),
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def _owned_conversation(
    session: Session, project_id: UUID, session_id: UUID, owner_id: UUID
) -> Conversation:
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()
    conversation = ConversationRepository.get_for_owner(
        session, session_id, owner_id, surface="blog"
    )
    if conversation is None or conversation.project_id != project_id:
        raise ConversationNotFoundError()
    return conversation


@router.post("/api/v1/projects/{project_id}/blog/sessions", response_model=BlogSessionResponse)
def create_blog_session(
    project_id: UUID,
    payload: BlogSessionCreate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BlogSessionResponse:
    _require_blog(settings)
    assert_blog_schema(session)
    owner_id = owner_id_for(user)
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()
    conversation = ConversationRepository.create(
        session, project_id, owner_id, payload.title, surface="blog"
    )
    return _session_response(conversation)


@router.get(
    "/api/v1/projects/{project_id}/blog/sessions",
    response_model=list[BlogSessionResponse],
)
def list_blog_sessions(
    project_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> list[BlogSessionResponse]:
    _require_blog(settings)
    owner_id = owner_id_for(user)
    if ProjectRepository.get_for_owner(session, project_id, owner_id) is None:
        raise ProjectNotFoundError()
    return [
        _session_response(conversation)
        for conversation in ConversationRepository.list_for_owner(
            session, project_id, owner_id, surface="blog"
        )
    ]


@router.delete(
    "/api/v1/projects/{project_id}/blog/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_blog_session(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    _require_blog(settings)
    owner_id = owner_id_for(user)
    conversation = _owned_conversation(session, project_id, session_id, owner_id)
    try:
        ConversationRepository.delete(session, conversation)
    except SQLAlchemyError:
        session.rollback()
        raise AppError(
            503,
            "BLOG_SESSION_DELETE_FAILED",
            "The blog session could not be deleted.",
            "Try again in a moment.",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/v1/projects/{project_id}/blog/sessions/{session_id}/messages",
    response_model=BlogMessageAccepted,
)
def send_blog_message(
    project_id: UUID,
    session_id: UUID,
    payload: BlogMessageCreate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BlogMessageAccepted:
    """Persist the user turn, create a generating document, and start the graph."""

    _require_blog(settings)
    assert_blog_schema(session)
    owner_id = owner_id_for(user)
    conversation = _owned_conversation(session, project_id, session_id, owner_id)

    topic = " ".join(payload.message.split())[:500]
    if not topic:
        raise AppError(
            400,
            "BLOG_TOPIC_REQUIRED",
            "Describe the article you want to generate.",
            "Add a topic and try again.",
        )

    brief = payload.brief.to_brief(topic) if payload.brief is not None else BlogBrief(topic=topic)
    if payload.client_request_id:
        existing = find_client_request_task(session, conversation.id, payload.client_request_id)
        if existing is not None:
            existing_state = existing.state_json if isinstance(existing.state_json, dict) else {}
            return BlogMessageAccepted(
                message_id=UUID(str(existing_state["message_id"])),
                task_id=existing.id,
                document_id=(
                    UUID(str(existing_state["document_id"]))
                    if existing_state.get("document_id")
                    else None
                ),
                status="duplicate",
            )

    user_message = MessageRepository.create(
        session, conversation.id, "user", topic, "text", {"surface": "blog"}
    )
    relevant = blog_long_term(
        session,
        owner_id=owner_id,
        project_id=project_id,
        query=f"{topic} {brief.audience}",
        limit=5,
    )
    document = BlogDocumentRepository.create(
        session,
        owner_id=owner_id,
        project_id=project_id,
        conversation_id=conversation.id,
        task_id=None,
        version=BlogDocumentRepository.next_version(session, conversation.id),
        brief=brief.model_dump(mode="json"),
        status="generating",
    )
    task_state: dict[str, Any] = {
        "brief": brief.model_dump(mode="json"),
        "message": topic,
        "message_id": str(user_message.id),
        "document_id": str(document.id),
        "version": document.version,
        "short_term": blog_short_term(session, conversation),
        "relevant_memories": [
            {"id": str(item.get("id")), "content": str(item.get("content", ""))[:400]}
            for item in relevant
        ],
        "force_refresh": False,
    }
    if payload.client_request_id:
        task_state["client_request_id"] = payload.client_request_id

    task = AgentTaskRepository.create(
        session,
        conversation.id,
        project_id,
        owner_id,
        task_type="blog_generate",
        state_json=task_state,
    )
    BlogDocumentRepository.attach_task(session, document, task.id)
    ConversationRepository.touch(session, conversation)
    start_blog_task(task.id, settings)
    return BlogMessageAccepted(
        message_id=user_message.id,
        task_id=task.id,
        document_id=document.id,
        status="processing",
    )


@router.get(
    "/api/v1/projects/{project_id}/blog/sessions/{session_id}/state",
    response_model=BlogStateResponse,
)
def get_blog_state(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BlogStateResponse:
    _require_blog(settings)
    owner_id = owner_id_for(user)
    conversation = _owned_conversation(session, project_id, session_id, owner_id)

    active_task = AgentTaskRepository.get_active_for_conversation(session, conversation.id)
    documents = BlogDocumentRepository.list_for_conversation(session, conversation.id, owner_id)
    task_state = (
        active_task.state_json if active_task and isinstance(active_task.state_json, dict) else {}
    )
    active_document_id: UUID | None = None
    if task_state.get("document_id"):
        active_document_id = UUID(str(task_state["document_id"]))
    elif documents:
        active_document_id = documents[0].id

    is_generating = active_task is not None and active_task.status in {
        "pending",
        "running",
        "waiting_human",
    }
    return BlogStateResponse(
        conversation=ConversationResponse(
            id=conversation.id,
            project_id=conversation.project_id,
            title=conversation.title,
            status=conversation.status,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        ),
        messages=[
            _message_response(message)
            for message in MessageRepository.list_for_conversation(session, conversation.id)
        ],
        active_task=_task_response(active_task) if active_task else None,
        thoughts=[
            _thought_response(thought)
            for thought in AgentThoughtRepository.list_for_conversation(
                session, conversation.id, limit=_THOUGHT_REPLAY_LIMIT
            )
        ],
        documents=[_document_summary(session, document) for document in documents],
        active_document_id=active_document_id,
        is_generating=is_generating,
    )


__all__ = ["router"]
