"""Blog workspace endpoints: sessions, execution events, and deliverables."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
from datetime import UTC, datetime
from datetime import time as time_of_day
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...blog import pdf_cache
from ...blog.cancellation import clear_cancel, request_cancel, request_pause
from ...blog.events import thought_event_name
from ...blog.media import (
    content_type_for,
    delete_media,
    list_image_keys,
    placeholder_key_for,
    read_media,
    signed_media_url,
    verify_media_token,
)
from ...blog.memory import blog_long_term, blog_short_term
from ...blog.orchestration import find_client_request_task, start_blog_task
from ...blog.schemas import (
    BlogBrief,
    BlogPlan,
    QualityReport,
    ResearchBundle,
    SeoMetadata,
    SourceRecord,
)
from ...blog.task_estimates import task_estimate, task_snapshot, task_started_at
from ...config.settings import Settings, get_settings
from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    AppError,
    BlogDisabledError,
    BlogDocumentNotReadyError,
    BlogMediaLinkInvalidError,
    BlogNotFoundError,
    BlogPDFError,
    ConversationNotFoundError,
    ProjectNotFoundError,
    StorageConfigurationError,
)
from ...core.limiter import limiter
from ...core.ownership import owner_id_for
from ...db.models import (
    AgentTask,
    AgentThought,
    BlogDocument,
    BlogImage,
    BlogSource,
    Conversation,
    Message,
)
from ...db.readiness import assert_blog_schema
from ...db.repositories.agent_tasks import BLOG_TASK_TYPES, AgentTaskRepository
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
    BlogCancelAccepted,
    BlogControlRequest,
    BlogDocumentResponse,
    BlogDocumentSummary,
    BlogImageResponse,
    BlogMessageAccepted,
    BlogMessageCreate,
    BlogPauseAccepted,
    BlogPreviewResponse,
    BlogRegenerateRequest,
    BlogReviseRequest,
    BlogSessionCreate,
    BlogSessionResponse,
    BlogSourceResponse,
    BlogStateResponse,
)
from ...schemas.chat import (
    AgentTaskResponse,
    AgentThoughtResponse,
    ConversationResponse,
    MessageResponse,
)
from ...services.events import event_bus
from ...services.storage import StorageAdapter, get_storage_for_bucket

router = APIRouter(tags=["blog"])

logger = logging.getLogger(__name__)

_THOUGHT_REPLAY_LIMIT = 200
_PLACEHOLDER_CACHE: dict[str, str] = {}


def _image_placeholder(settings: Settings, image: BlogImage) -> str | None:
    key = image.storage_path
    if not key:
        return None
    cached = _PLACEHOLDER_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        storage = get_storage_for_bucket(settings, settings.blog_media_bucket)
        sidecar = read_media(storage, placeholder_key_for(key))
        if sidecar:
            placeholder = f"data:image/jpeg;base64,{base64.b64encode(sidecar).decode('ascii')}"
        else:
            raw = read_media(storage, key)
            if not raw:
                return None
            from ...blog.image_placeholder import blur_placeholder_data_url

            placeholder = blur_placeholder_data_url(raw)
            # Backfill sidecar for legacy images (best-effort) so next request is cheap.
            if placeholder:
                try:
                    from ...blog.image_placeholder import blur_placeholder_jpeg_bytes

                    jpeg = blur_placeholder_jpeg_bytes(raw)
                    if jpeg:
                        storage.put(placeholder_key_for(key), jpeg, "image/jpeg")
                except Exception:
                    pass
    except Exception:
        return None
    if placeholder:
        _PLACEHOLDER_CACHE[key] = placeholder
    return placeholder


_STREAM_IDLE_TIMEOUT_SECONDS = 300
_TERMINAL_TASK_STATUSES = {"completed", "failed", "cancelled"}
_PAUSABLE_TASK_STATUSES = {"pending", "running"}
_RESUMABLE_TASK_STATUSES = {"paused"}


def _blog_rate_limit() -> str:
    return get_settings().blog_rate_limit


def _blog_pdf_rate_limit() -> str:
    return get_settings().blog_pdf_rate_limit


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
        started_at=task_started_at(task),
        **task_estimate(task),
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


def _document_summary(
    document: BlogDocument, *, source_count: int, image_count: int
) -> BlogDocumentSummary:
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
        source_count=source_count,
        image_count=image_count,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def _source_response(source: BlogSource) -> BlogSourceResponse:
    published = source.published_at
    if published is not None and not isinstance(published, datetime):
        published = datetime.combine(published, time_of_day.min, tzinfo=UTC)
    return BlogSourceResponse(
        id=source.id,
        source_key=source.source_key,
        url=source.url,
        title=source.title,
        domain=source.domain,
        snippet=source.snippet,
        published_at=published,
        credibility=source.credibility,
        score=source.score,
        used_in_sections=list(source.used_in_sections or []),
    )


def _image_response(settings: Settings, image: BlogImage) -> BlogImageResponse:
    url = None
    placeholder_data_url = None
    if image.status == "ready" and image.storage_path:
        url = signed_media_url(settings, image_id=image.id, owner_id=image.owner_id)
        placeholder_data_url = _image_placeholder(settings, image)
    return BlogImageResponse(
        id=image.id,
        role=image.role,
        section_id=image.section_id,
        anchor=image.anchor,
        alt_text=image.alt_text,
        caption=image.caption,
        provider=image.provider,
        model=image.model,
        size=image.size,
        width=image.width,
        height=image.height,
        status=image.status,
        error_code=image.error_code,
        url=url,
        placeholder_data_url=placeholder_data_url,
    )


def _owned_document(
    session: Session, project_id: UUID, document_id: UUID, owner_id: UUID
) -> BlogDocument:
    document = _owned_document_any(session, project_id, document_id, owner_id)
    if document.status != "ready":
        raise BlogDocumentNotReadyError()
    return document


def _owned_document_any(
    session: Session, project_id: UUID, document_id: UUID, owner_id: UUID
) -> BlogDocument:
    document = BlogDocumentRepository.get_for_owner(session, document_id, owner_id)
    if document is None or document.project_id != project_id:
        raise BlogNotFoundError()
    return document


def _start_blog_generation(
    session: Session, task: AgentTask, document: BlogDocument, settings: Settings
) -> None:
    """Queue generation without leaving pending rows behind on failure."""

    try:
        start_blog_task(task.id, settings)
    except Exception as exc:
        logger.warning(
            "blog task scheduling failed type=%s task_id=%s", type(exc).__name__, task.id
        )
        error = {
            "code": "BLOG_TASK_SCHEDULE_FAILED",
            "message": "The article could not be queued.",
            "next_step": "Try again. If it continues, provide the request ID to support.",
            "detail": type(exc).__name__,
        }
        AgentTaskRepository.fail(session, task, error, state_json=dict(task.state_json or {}))
        BlogDocumentRepository.update_status(session, document, "failed")
        raise AppError(
            503,
            error["code"],
            error["message"],
            error["next_step"],
        ) from exc


def _task_payload(task: AgentTask) -> dict[str, Any]:
    return task_snapshot(task)


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _blog_media_storage(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    return get_storage_for_bucket(settings, settings.blog_media_bucket)


def _blog_media_cleanup_storage(
    settings: Settings = Depends(get_settings),
) -> StorageAdapter | None:
    """Best-effort storage for deletion; a broken config must not block cleanup."""

    try:
        return get_storage_for_bucket(settings, settings.blog_media_bucket)
    except StorageConfigurationError:
        logger.debug("blog media storage unavailable for session cleanup", exc_info=False)
        return None


def _blog_session_media_keys(session: Session, conversation_id: UUID, owner_id: UUID) -> list[str]:
    """Collect every image and cached PDF key across all versions of a session."""

    keys: list[str] = []
    documents = BlogDocumentRepository.list_for_conversation(session, conversation_id, owner_id)
    for document in documents:
        if document.pdf_storage_path:
            keys.append(document.pdf_storage_path)
        images = BlogImageRepository.list_for_blog(session, document.id)
        keys.extend(list_image_keys(images))
    return keys


def _validate(model: Any, payload: Any) -> Any | None:
    """Validate a persisted JSON blob, ignoring stale or partial shapes."""

    if not isinstance(payload, dict) or not payload:
        return None
    try:
        return model.model_validate(payload)
    except Exception:
        logger.debug("blog persisted payload did not validate", exc_info=False)
        return None


def _source_records(document: BlogDocument, sources: list[BlogSource]) -> list[SourceRecord]:
    """Rebuild citable source records from the persisted research bundle."""

    research = document.research_json
    raw = research.get("sources") if isinstance(research, dict) else None
    if isinstance(raw, list):
        records = [record for item in raw if (record := _validate(SourceRecord, item)) is not None]
        if records:
            return records

    records = []
    for source in sources:
        published = source.published_at
        record = _validate(
            SourceRecord,
            {
                "id": source.source_key or "source",
                "url": source.url,
                "title": source.title,
                "domain": source.domain,
                "snippet": source.snippet,
                "published_at": published.isoformat() if published is not None else None,
                "score": source.score,
                "credibility": source.credibility,
            },
        )
        if record is not None:
            records.append(record)
    return records


def _document_response(
    session: Session, settings: Settings, document: BlogDocument
) -> BlogDocumentResponse:
    sources = BlogSourceRepository.list_for_blog(session, document.id)
    images = BlogImageRepository.list_for_blog(session, document.id)
    return BlogDocumentResponse(
        summary=_document_summary(
            document,
            source_count=len(sources),
            image_count=len(images),
        ),
        brief=document.brief_json if isinstance(document.brief_json, dict) else {},
        plan=_validate(BlogPlan, document.plan_json),
        research=_validate(ResearchBundle, document.research_json),
        seo=_validate(SeoMetadata, document.seo_json),
        quality=_validate(QualityReport, document.quality_json),
        content_markdown=document.content_markdown or "",
        sources=[_source_response(source) for source in sources],
        images=[_image_response(settings, image) for image in images],
        warnings=list(document.warnings_json or []),
    )


def _preview_etag(
    document: BlogDocument, sources: list[BlogSource], images: list[BlogImage]
) -> str:
    fingerprint = json.dumps(
        {
            "document_id": str(document.id),
            "version": document.version,
            "status": document.status,
            "markdown": document.content_markdown or "",
            "sources": [source.source_key for source in sources],
            "images": [str(image.id) for image in images],
        },
        sort_keys=True,
    )
    digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:24]
    return f'"{digest}"'


def _start_followup(
    session: Session,
    settings: Settings,
    conversation: Conversation,
    owner_id: UUID,
    *,
    prior: BlogDocument,
    brief: BlogBrief,
    message: str,
    status: Literal["processing", "revision_started"],
    task_type: str,
    force_refresh: bool,
    revision_instruction: str | None = None,
) -> BlogMessageAccepted:
    """Create a new article version that supersedes an existing one."""

    user_message = MessageRepository.create(
        session,
        conversation.id,
        "user",
        message[:500],
        "text",
        {"surface": "blog", "task_type": task_type},
    )
    relevant = blog_long_term(
        session,
        owner_id=owner_id,
        project_id=conversation.project_id,
        query=f"{brief.topic} {revision_instruction or ''}",
        limit=5,
    )

    short_term = dict(blog_short_term(session, conversation))
    excerpt = (prior.content_markdown or "").strip()[:1200]
    context_lines = [f"Prior article version {prior.version}: {prior.title}."]
    if excerpt:
        context_lines.append(excerpt)
    if revision_instruction:
        context_lines.append(f"Revision request: {revision_instruction}")
    base_summary = str(short_term.get("summary") or "").strip()
    short_term["summary"] = "\n".join([*context_lines, base_summary])[:2500]

    document = BlogDocumentRepository.create(
        session,
        owner_id=owner_id,
        project_id=conversation.project_id,
        conversation_id=conversation.id,
        task_id=None,
        version=BlogDocumentRepository.next_version(session, conversation.id),
        supersedes_id=prior.id,
        brief=brief.model_dump(mode="json"),
        status="generating",
    )
    task_state: dict[str, Any] = {
        "brief": brief.model_dump(mode="json"),
        "message": message,
        "message_id": str(user_message.id),
        "document_id": str(document.id),
        "version": document.version,
        "short_term": short_term,
        "relevant_memories": [
            {"id": str(item.get("id")), "content": str(item.get("content", ""))[:400]}
            for item in relevant
        ],
        "force_refresh": force_refresh,
        "prior_document_id": str(prior.id),
        "prior_markdown": excerpt,
    }
    if revision_instruction:
        task_state["revision_instruction"] = revision_instruction

    task = AgentTaskRepository.create(
        session,
        conversation.id,
        conversation.project_id,
        owner_id,
        task_type,
        state_json=task_state,
    )
    BlogDocumentRepository.attach_task(session, document, task.id)
    ConversationRepository.touch(session, conversation)
    _start_blog_generation(session, task, document, settings)
    return BlogMessageAccepted(
        message_id=user_message.id,
        task_id=task.id,
        document_id=document.id,
        status=status,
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
    storage: StorageAdapter | None = Depends(_blog_media_cleanup_storage),
) -> Response:
    _require_blog(settings)
    owner_id = owner_id_for(user)
    conversation = _owned_conversation(session, project_id, session_id, owner_id)
    media_keys = _blog_session_media_keys(session, session_id, owner_id)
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

    # Files are removed only after the rows are gone, so a failed DB delete
    # never leaves documents pointing at missing media. Cleanup is best-effort:
    # an unreachable bucket must not turn a successful delete into an error.
    if storage is not None:
        delete_media(storage, media_keys)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/v1/projects/{project_id}/blog/sessions/{session_id}/messages",
    response_model=BlogMessageAccepted,
)
@limiter.limit(_blog_rate_limit)
def send_blog_message(
    project_id: UUID,
    session_id: UUID,
    payload: BlogMessageCreate,
    request: Request,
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
    _start_blog_generation(session, task, document, settings)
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
    counts = BlogDocumentRepository.resource_counts(
        session, [document.id for document in documents]
    )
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
        documents=[
            _document_summary(
                document,
                source_count=counts.get(document.id, (0, 0))[0],
                image_count=counts.get(document.id, (0, 0))[1],
            )
            for document in documents
        ],
        active_document_id=active_document_id,
        is_generating=is_generating,
    )


@router.post(
    "/api/v1/projects/{project_id}/blog/sessions/{session_id}/pause",
    response_model=BlogPauseAccepted,
)
def pause_blog_generation(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    payload: BlogControlRequest | None = None,
) -> BlogPauseAccepted:
    """Pause the active run without touching its document, artifacts, or thread."""

    _require_blog(settings)
    conversation = _owned_conversation(session, project_id, session_id, owner_id_for(user))
    task = AgentTaskRepository.get_active_for_conversation(session, conversation.id)
    if task is None or task.task_type not in BLOG_TASK_TYPES:
        return BlogPauseAccepted(
            task_id=None,
            status="idle",
            message="Nothing is running in this blog session.",
        )
    if payload is not None and payload.task_id is not None and payload.task_id != task.id:
        raise AppError(
            409,
            "STALE_TASK",
            "That task is no longer active.",
            "Refresh the session and retry.",
        )
    if task.status not in _PAUSABLE_TASK_STATUSES:
        return BlogPauseAccepted(
            task_id=None,
            status="idle",
            message="Nothing is running in this blog session.",
        )

    request_pause(task.id)
    checkpoint = task.state_json if isinstance(task.state_json, dict) else {}
    AgentTaskRepository.pause(session, task, state_json=checkpoint)
    event_bus.publish(conversation.id, {"type": "task", "task": _task_payload(task)})
    event_bus.publish(
        conversation.id,
        {"type": "paused", "task_id": str(task.id), "status": "paused"},
    )
    return BlogPauseAccepted(task_id=task.id, status="paused", message="Paused by you.")


@router.post(
    "/api/v1/projects/{project_id}/blog/sessions/{session_id}/resume",
    response_model=AgentTaskResponse,
)
def resume_blog_generation(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    payload: BlogControlRequest | None = None,
) -> AgentTaskResponse:
    """Requeue this session's paused task and replay its durable checkpoint."""

    _require_blog(settings)
    owner_id = owner_id_for(user)
    conversation = _owned_conversation(session, project_id, session_id, owner_id)
    task = AgentTaskRepository.get_active_for_conversation(session, conversation.id)
    if task is None or task.task_type not in BLOG_TASK_TYPES:
        raise AppError(
            409,
            "NO_PAUSED_TASK",
            "There is no paused generation to resume.",
            "Start a new article or wait for the current one to finish.",
        )
    if payload is not None and payload.task_id is not None and payload.task_id != task.id:
        raise AppError(
            409,
            "STALE_TASK",
            "That task is no longer active.",
            "Refresh the session and retry.",
        )
    if (
        task.conversation_id != conversation.id
        or task.owner_id != owner_id
        or task.status not in _RESUMABLE_TASK_STATUSES
    ):
        raise AppError(
            409,
            "NO_PAUSED_TASK",
            "There is no paused generation to resume.",
            "Start a new article or wait for the current one to finish.",
        )

    clear_cancel(task.id)
    AgentTaskRepository.resume(session, task)
    event_bus.publish(conversation.id, {"type": "task", "task": _task_payload(task)})
    start_blog_task(task.id, settings)
    return _task_response(task)


@router.post(
    "/api/v1/projects/{project_id}/blog/sessions/{session_id}/cancel",
    response_model=BlogCancelAccepted,
)
def cancel_blog_generation(
    project_id: UUID,
    session_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BlogCancelAccepted:
    """Stop the active generation immediately without a rate-limit gate."""

    _require_blog(settings)
    conversation = _owned_conversation(session, project_id, session_id, owner_id_for(user))
    task = AgentTaskRepository.get_active_for_conversation(session, conversation.id)
    if task is None:
        return BlogCancelAccepted(
            task_id=None,
            status="idle",
            message="Nothing is running in this blog session.",
        )

    request_cancel(task.id)
    AgentTaskRepository.cancel(session, task)
    task_state = task.state_json if isinstance(task.state_json, dict) else {}
    document_id = task_state.get("document_id")
    if document_id:
        document = BlogDocumentRepository.get_for_owner(
            session, UUID(str(document_id)), task.owner_id
        )
        if document is not None:
            BlogDocumentRepository.update_status(session, document, "failed")

    event_bus.publish(conversation.id, {"type": "task", "task": _task_payload(task)})
    event_bus.publish(
        conversation.id, {"type": "cancelled", "task_id": str(task.id), "status": "cancelled"}
    )
    event_bus.publish(
        conversation.id, {"type": "done", "task_id": str(task.id), "status": "cancelled"}
    )
    return BlogCancelAccepted(task_id=task.id, status="cancelled", message="Stopped by you.")


@router.get("/api/v1/projects/{project_id}/blog/sessions/{session_id}/stream")
async def stream_blog(
    project_id: UUID,
    session_id: UUID,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Replay persisted blog activity, then tail live events until the turn ends."""

    _require_blog(settings)
    owner_id = owner_id_for(user)
    conversation = _owned_conversation(session, project_id, session_id, owner_id)
    conversation_id = conversation.id

    def thought_event(thought: AgentThought) -> str:
        metadata = thought.metadata_json if isinstance(thought.metadata_json, dict) else {}
        event_name = thought_event_name(metadata)
        return _sse(
            event_name,
            {
                "type": event_name,
                "id": str(thought.id),
                "task_id": str(thought.task_id),
                "thought_type": thought.thought_type,
                "content": thought.content,
                "metadata": metadata,
                "created_at": thought.created_at.isoformat(),
            },
        )

    def snapshot_events() -> tuple[list[str], bool]:
        """Return replay events and whether the current run has finished."""

        events: list[str] = []
        task = AgentTaskRepository.get_latest_for_conversation(session, conversation_id)
        if task is None:
            return events, False
        events.append(_sse("task", {"type": "task", "task": _task_payload(task)}))
        finished = task.status in _TERMINAL_TASK_STATUSES
        if finished:
            events.append(_sse("done", {"type": "done", "task_id": str(task.id)}))
        return events, finished

    async def event_generator():
        queue = event_bus.subscribe(conversation_id)
        last_seen = datetime.min.replace(tzinfo=UTC)
        try:
            for thought in AgentThoughtRepository.list_for_conversation(
                session, conversation_id, limit=_THOUGHT_REPLAY_LIMIT
            ):
                yield thought_event(thought)
                last_seen = thought.created_at

            replay, finished = snapshot_events()
            for event in replay:
                yield event
            if finished:
                return

            idle_seconds = 0
            while idle_seconds < _STREAM_IDLE_TIMEOUT_SECONDS:
                if await request.is_disconnected():
                    return
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=1.0)
                    event_name = event.get("type", "message")
                    if event_name == "thought":
                        event_name = thought_event_name(event.get("metadata"))
                        event = {**event, "type": event_name}
                    yield _sse(event_name, event)
                    if event.get("type") in {"done", "error"}:
                        return
                    continue
                except TimeoutError:
                    idle_seconds += 1

                session.expire_all()
                fresh = list(
                    session.scalars(
                        select(AgentThought)
                        .where(AgentThought.conversation_id == conversation_id)
                        .where(AgentThought.created_at > last_seen)
                        .order_by(AgentThought.created_at, AgentThought.id)
                    )
                )
                for thought in fresh:
                    yield thought_event(thought)
                    last_seen = thought.created_at

                tail, finished = snapshot_events()
                for event in tail:
                    yield event
                if finished:
                    return
                if idle_seconds % 15 == 0:
                    yield ": keep-alive\n\n"
        finally:
            event_bus.unsubscribe(conversation_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/api/v1/projects/{project_id}/blog/documents/{document_id}",
    response_model=BlogDocumentResponse,
)
def get_blog_document(
    project_id: UUID,
    document_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BlogDocumentResponse:
    _require_blog(settings)
    assert_blog_schema(session)
    owner_id = owner_id_for(user)
    document = _owned_document(session, project_id, document_id, owner_id)
    return _document_response(session, settings, document)


@router.get(
    "/api/v1/projects/{project_id}/blog/documents/{document_id}/preview",
    response_model=BlogPreviewResponse,
)
def get_blog_preview(
    project_id: UUID,
    document_id: UUID,
    response: Response,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BlogPreviewResponse:
    _require_blog(settings)
    assert_blog_schema(session)
    owner_id = owner_id_for(user)
    document = _owned_document_any(session, project_id, document_id, owner_id)
    sources = BlogSourceRepository.list_for_blog(session, document.id)
    images = BlogImageRepository.list_for_blog(session, document.id)
    etag = _preview_etag(document, sources, images)
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "private, must-revalidate"
    return BlogPreviewResponse(
        document_id=document.id,
        version=document.version,
        title=document.title,
        markdown=document.content_markdown or "",
        sources=_source_records(document, sources),
        images=[_image_response(settings, image) for image in images],
        word_count=document.word_count or 0,
        reading_time_minutes=document.reading_time_minutes or 1,
        etag=etag,
        status=document.status,
        is_partial=document.status != "ready",
        updated_at=document.updated_at,
    )


def _warm_pdf_in_background(
    engine: Any, settings: Settings, owner_id: UUID, document_id: UUID
) -> None:
    """Render one cached PDF outside the request that announced it."""

    try:
        storage = get_storage_for_bucket(settings, settings.blog_media_bucket)
        with Session(engine) as session:
            document = BlogDocumentRepository.get_for_owner(session, document_id, owner_id)
            if document is not None:
                pdf_cache.warm(session, storage, document)
    except Exception:
        logger.warning("blog pdf background warm-up failed", exc_info=False)


@router.post(
    "/api/v1/projects/{project_id}/blog/documents/{document_id}/pdf/warm",
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit(_blog_pdf_rate_limit)
def warm_blog_pdf(
    project_id: UUID,
    document_id: UUID,
    background_tasks: BackgroundTasks,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageAdapter = Depends(_blog_media_storage),
) -> dict[str, str]:
    """Warm a ready article's PDF so the next download needs no rendering."""

    del request
    _require_blog(settings)
    assert_blog_schema(session)
    owner_id = owner_id_for(user)
    document = _owned_document(session, project_id, document_id, owner_id)
    if pdf_cache.cached_bytes(storage, document) is not None:
        return {"status": "ready"}
    background_tasks.add_task(
        _warm_pdf_in_background, session.get_bind(), settings, owner_id, document.id
    )
    return {"status": "warming"}


@router.get("/api/v1/projects/{project_id}/blog/documents/{document_id}/pdf")
@limiter.limit(_blog_pdf_rate_limit)
def get_blog_pdf(
    project_id: UUID,
    document_id: UUID,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageAdapter = Depends(_blog_media_storage),
) -> Response:
    """Download a private PDF, rendering only when a warm copy is unavailable."""

    del request
    _require_blog(settings)
    assert_blog_schema(session)
    owner_id = owner_id_for(user)
    document = _owned_document(session, project_id, document_id, owner_id)

    payload = pdf_cache.cached_bytes(storage, document)
    if payload is None:
        try:
            payload = pdf_cache.render_and_cache(session, storage, document)
        except Exception:
            logger.warning("blog pdf render failed", exc_info=False)
            raise BlogPDFError() from None

    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{pdf_cache.filename(document)}"'},
    )


@router.get("/api/v1/blog/media/{image_id}")
def get_blog_media(
    image_id: UUID,
    token: str,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageAdapter = Depends(_blog_media_storage),
) -> Response:
    """Serve one private image to a holder of its short-lived capability token."""

    assert_blog_schema(session)
    owner_raw = token.split(".", 1)[0] if token else ""
    try:
        owner_id = UUID(owner_raw)
    except (ValueError, AttributeError):
        raise BlogMediaLinkInvalidError() from None
    if not verify_media_token(settings, image_id=image_id, owner_id=owner_id, token=token):
        raise BlogMediaLinkInvalidError()

    image = BlogImageRepository.get_for_owner(session, image_id, owner_id)
    if image is None or image.status != "ready" or not image.storage_path:
        raise BlogMediaLinkInvalidError()

    headers = {
        "Cache-Control": "private, max-age=31536000, immutable",
        "Vary": "Authorization",
    }
    media_type = content_type_for(image.storage_path)

    # For local storage, serve the file directly to avoid Python read/copy overhead.
    local_path_getter = getattr(storage, "get_local_path", None)
    if callable(local_path_getter):
        from fastapi.responses import FileResponse

        try:
            path = local_path_getter(image.storage_path)
        except Exception:
            path = None
        if path is not None and path.is_file():
            try:
                stat = path.stat()
                headers["ETag"] = f'W/"{image.id.hex}-{int(stat.st_mtime)}-{stat.st_size}"'
            except OSError:
                pass
            return FileResponse(path, media_type=media_type, headers=headers)

    content = read_media(storage, image.storage_path)
    if content is None:
        raise BlogNotFoundError()
    return Response(content=content, media_type=media_type, headers=headers)


@router.post(
    "/api/v1/projects/{project_id}/blog/documents/{document_id}/revise",
    response_model=BlogMessageAccepted,
)
@limiter.limit(_blog_rate_limit)
def revise_blog_document(
    project_id: UUID,
    document_id: UUID,
    payload: BlogReviseRequest,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BlogMessageAccepted:
    """Queue a new version that applies a reader instruction to prior content."""

    _require_blog(settings)
    assert_blog_schema(session)
    owner_id = owner_id_for(user)
    prior = _owned_document(session, project_id, document_id, owner_id)
    conversation = ConversationRepository.get_for_owner(
        session, prior.conversation_id, owner_id, surface="blog"
    )
    if conversation is None or conversation.project_id != project_id:
        raise BlogNotFoundError()

    instruction = " ".join(payload.instruction.split())[:4000]
    if len(instruction) < 3:
        raise AppError(
            400,
            "BLOG_REVISION_REQUIRED",
            "Describe how the article should change.",
            "Add a clear revision instruction and try again.",
        )

    if payload.brief is not None:
        base = prior.brief_json if isinstance(prior.brief_json, dict) else {}
        merged = {**base, **payload.brief.model_dump(exclude_unset=True)}
        brief = _validate(BlogBrief, merged)
    else:
        brief = _validate(BlogBrief, prior.brief_json)
    if brief is None:
        brief = BlogBrief(topic=prior.title or "Improve this article")

    return _start_followup(
        session,
        settings,
        conversation,
        owner_id,
        prior=prior,
        brief=brief,
        message=f"Revise the previous article: {instruction}",
        status="revision_started",
        task_type="blog_revise",
        force_refresh=False,
        revision_instruction=instruction,
    )


@router.post(
    "/api/v1/projects/{project_id}/blog/documents/{document_id}/regenerate",
    response_model=BlogMessageAccepted,
)
@limiter.limit(_blog_rate_limit)
def regenerate_blog_document(
    project_id: UUID,
    document_id: UUID,
    payload: BlogRegenerateRequest,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BlogMessageAccepted:
    """Queue a fresh version of the article with the same brief."""

    _require_blog(settings)
    assert_blog_schema(session)
    owner_id = owner_id_for(user)
    prior = _owned_document(session, project_id, document_id, owner_id)
    conversation = ConversationRepository.get_for_owner(
        session, prior.conversation_id, owner_id, surface="blog"
    )
    if conversation is None or conversation.project_id != project_id:
        raise BlogNotFoundError()

    brief = _validate(BlogBrief, prior.brief_json)
    if brief is None:
        brief = BlogBrief(topic=prior.title or "Refresh this article")

    return _start_followup(
        session,
        settings,
        conversation,
        owner_id,
        prior=prior,
        brief=brief,
        message=f"Regenerate the article with fresh research: {brief.topic}",
        status="processing",
        task_type="blog_generate",
        force_refresh=payload.force_refresh,
    )


__all__ = ["router"]
