"""Durable execution wrapper around the compiled blog LangGraph.

The graph itself stays free of transport and database-scheduling concerns. This
module claims a task lease, wires the real adapters into a :class:`BlogRuntime`,
streams node updates into progress checkpoints and SSE events, and marks the
task complete or failed. It mirrors the analysis orchestrator's pattern without
importing its internals.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import threading
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from langgraph.types import Overwrite
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..db.models import AgentTask, Conversation
from ..db.repositories.agent_tasks import BLOG_TASK_TYPES, AgentTaskRepository
from ..db.repositories.agent_thoughts import AgentThoughtRepository
from ..db.repositories.blog import BlogDocumentRepository, BlogSourceRepository
from ..db.repositories.conversations import ConversationRepository
from ..db.repositories.messages import MessageRepository
from ..db.session import get_engine
from ..services.events import event_bus
from ..services.storage import get_storage_for_bucket
from .article_template import render_article, render_partial_article, resolve_cited_sources
from .cache import get_blog_cache
from .cancellation import BlogCancelled, clear_cancel, event_for, is_pause_requested
from .graph import build_blog_graph
from .llm import build_chat_model
from .nodes import BlogRuntime, Thought, TraceSink
from .pdf_cache import warm as warm_pdf_cache
from .schemas import BlogBrief, BlogPlan, GeneratedImage, ImagePlan, ResearchBundle, SeoMetadata
from .task_estimates import task_snapshot
from .tools.images import build_image_provider
from .tools.tavily import build_tavily_client

logger = logging.getLogger(__name__)

# FastAPI runs synchronous endpoints in a threadpool. Generation must be queued
# on the application's event loop (or a dedicated fallback thread in scripts),
# never with a bare asyncio.create_task() from the request thread.
_scheduler_loop: asyncio.AbstractEventLoop | None = None
_scheduled_tasks: set[asyncio.Task[None]] = set()


def bind_blog_scheduler(loop: asyncio.AbstractEventLoop | None) -> None:
    """Bind blog task scheduling to the application's running loop."""

    global _scheduler_loop
    _scheduler_loop = loop


def _on_task_done(task: asyncio.Task[None]) -> None:
    _scheduled_tasks.discard(task)
    if task.cancelled():
        return
    exception = task.exception()
    if exception is not None:
        # Retrieve the exception so asyncio never reports an unobserved task.
        # Only its type is logged; provider text may contain sensitive details.
        logger.error("blog scheduled task failed type=%s", type(exception).__name__)


def _track_task(task: asyncio.Task[None]) -> None:
    _scheduled_tasks.add(task)
    task.add_done_callback(_on_task_done)


def _schedule_worker(work: Callable[[], Coroutine[Any, Any, None]]) -> None:
    """Run a worker coroutine on the app loop, or a fallback daemon thread."""

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = _scheduler_loop

    if loop is not None and not loop.is_closed():

        def queue() -> None:
            _track_task(loop.create_task(work(), name="blog-generation"))

        try:
            loop.call_soon_threadsafe(queue)
            return
        except RuntimeError:
            logger.debug("blog scheduler loop unavailable; using fallback thread")

    def run_fallback() -> None:
        asyncio.run(work())

    threading.Thread(
        target=run_fallback,
        name="blog-generation",
        daemon=True,
    ).start()


# Progress is monotonic; worker updates are spread across 30-65 as sections land.
NODE_PROGRESS: dict[str, int] = {
    "start": 0,
    "router": 5,
    "research": 15,
    "orchestrator": 25,
    "dispatch": 28,
    "image_decider": 29,
    "image_prompts": 30,
    "image_generate": 32,
    "image_wait": 34,
    "reduce": 72,
    "merge": 78,
    "quality": 82,
    "repair_dispatch": 84,
    "seo": 86,
    "image_place": 96,
    "finalize": 100,
}
WORKER_PROGRESS_START = 30
WORKER_PROGRESS_END = 65
NODE_LABELS: dict[str, str] = {
    "start": "Starting generation",
    "router": "Choosing a research strategy",
    "research": "Gathering credible sources",
    "orchestrator": "Planning the article outline",
    "dispatch": "Starting section writers",
    "write_section": "Writing sections",
    "reduce": "Collecting the draft",
    "merge": "Joining the sections",
    "quality": "Reviewing quality",
    "repair_dispatch": "Improving weak sections",
    "seo": "Preparing metadata",
    "image_decider": "Deciding on images",
    "image_prompts": "Designing image prompts",
    "image_generate": "Generating images",
    "image_wait": "Waiting for images",
    "image_place": "Placing images",
    "finalize": "Publishing the article",
}

GENERATION_FAILED_MESSAGE = "I couldn't generate this article. Please try again."
STOPPED_MESSAGE = "Stopped by you."

# Only these graph keys are durable across a pause; identity, brief, and user
# input always come from the task row so a checkpoint cannot spoof ownership.
# Generated content is included: a fallback merge must be able to rebuild the
# article body from the checkpointed worker drafts, not from an empty title.
CHECKPOINT_STATE_KEYS = (
    "router",
    "mode",
    "route_reason",
    "research",
    "source_urls",
    "plan",
    "section_tasks",
    "worker_outputs",
    "worker_errors",
    "merged",
    "quality",
    "repair_sections",
    "seo",
    "image_plan",
    "images",
    "images_ready",
    "final",
    "repair_count",
    "warnings",
    "progress",
)

# Mirrors the operator.add reducers in BlogGraphState. A plain dict.update on
# streamed patches would keep only the last worker/image/warning update.
REDUCED_STATE_KEYS = ("worker_outputs", "worker_errors", "warnings", "images")


def _apply_state_patch(state: dict[str, Any], patch: dict[str, Any]) -> None:
    """Apply one graph update while preserving append-only state lists."""

    for key, value in patch.items():
        if key not in REDUCED_STATE_KEYS:
            state[key] = value
            continue
        if isinstance(value, Overwrite):
            state[key] = list(value.value)
            continue
        incoming = list(value) if isinstance(value, list) else []
        existing = state.get(key)
        state[key] = [*existing, *incoming] if isinstance(existing, list) else incoming


def start_blog_task(task_id: UUID | str, settings: Any, *, engine: Any = None) -> None:
    """Schedule a blog task without assuming the caller owns an event loop."""

    def work() -> Coroutine[Any, Any, None]:
        return asyncio.to_thread(run_blog_task, task_id, settings, engine=engine)

    _schedule_worker(work)


def recover_stale_blog_tasks(settings: Any) -> int:
    """Restart expired blog tasks, mirroring the analysis recovery path."""

    database_url = getattr(settings, "resolved_database_url", None)
    if not database_url:
        return 0
    try:
        with Session(get_engine(database_url)) as session:
            task_ids = [
                task.id
                for task in AgentTaskRepository.list_recoverable(
                    session, task_types=BLOG_TASK_TYPES
                )
            ]
    except Exception:
        logger.warning("stale blog task recovery skipped", exc_info=False)
        return 0
    for task_id in task_ids:
        start_blog_task(task_id, settings)
    return len(task_ids)


class _PersistingTraceSink(TraceSink):
    """Persist each node thought and broadcast it to connected browsers."""

    def __init__(
        self,
        session: Session,
        task: AgentTask,
        conversation_id: UUID,
        *,
        bind: Any | None = None,
    ) -> None:
        self.task_id = task.id
        self.conversation_id = conversation_id
        self.bind = bind or session.get_bind()

    def emit(self, thought: Thought) -> None:
        metadata = {"node": thought.node, "status": thought.status, **thought.metadata}
        thought_id = uuid4()
        created_at = datetime.now(UTC)
        try:
            # A bad thought row must never poison the graph worker's session.
            # The short-lived session keeps persistence failures isolated.
            with Session(self.bind) as thought_session:
                row = AgentThoughtRepository.create(
                    thought_session,
                    self.task_id,
                    self.conversation_id,
                    "thought",
                    thought.message,
                    metadata,
                )
                thought_id = row.id
                created_at = row.created_at
        except Exception as exc:
            # Tracing must never interrupt generation; publishing still happens
            # with an ephemeral id so live progress remains visible.
            logger.warning(
                "blog thought persistence failed type=%s node=%s",
                type(exc).__name__,
                thought.node,
            )
        event_bus.publish(
            self.conversation_id,
            {
                "type": "thought",
                "id": str(thought_id),
                "task_id": str(self.task_id),
                "thought_type": "thought",
                "content": thought.message,
                "metadata": metadata,
                "created_at": created_at.isoformat(),
            },
        )


def _build_runtime(
    settings: Any, session: Session, task: AgentTask, conversation: Conversation
) -> BlogRuntime:
    """Wire the real adapters into one run's runtime."""

    del conversation  # the trace sink only needs ids carried by the task
    cache = get_blog_cache(settings)
    storage = get_storage_for_bucket(settings, settings.blog_media_bucket)
    return BlogRuntime(
        settings=settings,
        model=build_chat_model(settings),
        trace=_PersistingTraceSink(session, task, task.conversation_id, bind=session.get_bind()),
        tavily=build_tavily_client(settings, cache=cache),
        image_provider=build_image_provider(settings),
        cache=cache,
        storage=storage,
        session=session,
        cancel_event=event_for(task.id),
    )


def _initial_state(task: AgentTask, state_json: dict[str, Any]) -> dict[str, Any]:
    """Turn a task's durable JSON payload into the graph's initial state."""

    state: dict[str, Any] = {
        "task_id": str(task.id),
        "conversation_id": str(task.conversation_id),
        "project_id": str(task.project_id),
        "owner_id": str(task.owner_id),
        "document_id": state_json.get("document_id"),
        "version": int(state_json.get("version") or 1),
        "brief": state_json.get("brief"),
        "user_message": state_json.get("message") or "",
        "short_term": state_json.get("short_term") or {},
        "relevant_memories": state_json.get("relevant_memories") or [],
        "force_refresh": bool(state_json.get("force_refresh", False)),
    }
    checkpoint = state_json.get("graph_state")
    if isinstance(checkpoint, dict):
        for key in CHECKPOINT_STATE_KEYS:
            if key in checkpoint:
                state[key] = checkpoint[key]
    return state


def _progress_for(node: str, completed: list[str], state: dict[str, Any]) -> int:
    if node == "write_section":
        plan = state.get("plan") or {}
        sections = plan.get("sections") or [] if isinstance(plan, dict) else []
        total = max(1, len(sections))
        done = min(total, sum(1 for step in completed if step == node) + 1)
        span = WORKER_PROGRESS_END - WORKER_PROGRESS_START
        return WORKER_PROGRESS_START + round(span * done / total)
    return NODE_PROGRESS.get(node, 50)


def _task_payload(task: AgentTask) -> dict[str, Any]:
    """Return the same compact task shape the chat SSE clients already consume."""

    return task_snapshot(task)


def _publish_task(task: AgentTask) -> None:
    event_bus.publish(task.conversation_id, {"type": "task", "task": _task_payload(task)})


def _checkpoint(
    session: Session,
    task: AgentTask,
    *,
    node: str,
    completed: list[str],
    state: dict[str, Any],
    state_json: dict[str, Any],
) -> None:
    AgentTaskRepository.checkpoint(
        session,
        task,
        step_index=len(completed),
        completed_steps=completed,
        progress_percent=max(
            int(task.progress_percent or 0), _progress_for(node, completed, state)
        ),
        current_step=NODE_LABELS.get(node, node),
        state_json=state_json,
    )
    _publish_task(task)


def _validated_model(model: Any, value: Any) -> Any:
    if not isinstance(value, dict):
        return None
    try:
        return model.model_validate(value)
    except Exception:
        return None


def _preview_digest(markdown: str, source_keys: list[str]) -> str:
    fingerprint = json.dumps({"markdown": markdown, "sources": source_keys}, sort_keys=True)
    digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:24]
    return f'"{digest}"'


def _persist_live_preview(
    session: Session,
    task: AgentTask,
    state: dict[str, Any],
    state_json: dict[str, Any],
    node: str,
) -> None:
    """Write the in-progress article so the preview can stream it.

    Only the document row is touched: the task checkpoint, sources, and thread
    remain owned by the existing nodes. A failure here must never fail the run.
    """

    document_id = state.get("document_id") or state_json.get("document_id")
    if not document_id:
        return
    try:
        document = BlogDocumentRepository.get_for_owner(
            session, UUID(str(document_id)), task.owner_id
        )
    except (TypeError, ValueError):
        return
    if document is None or document.status == "ready":
        return

    plan = _validated_model(BlogPlan, state.get("plan"))
    research = _validated_model(ResearchBundle, state.get("research"))
    brief = _validated_model(BlogBrief, state_json.get("brief"))
    seo = _validated_model(SeoMetadata, state.get("seo"))
    image_plan = _validated_model(ImagePlan, state.get("image_plan"))
    images = [
        image
        for item in (state.get("images") or [])
        if (image := _validated_model(GeneratedImage, item)) is not None
    ]
    outputs = state.get("worker_outputs")
    worker_outputs = outputs if isinstance(outputs, list) else []
    stage_label = NODE_LABELS.get(node, node)
    merged = state.get("merged")
    merged_markdown = merged.get("markdown") if isinstance(merged, dict) else None

    if isinstance(merged_markdown, str) and merged_markdown.strip():
        # Past the merge node the article body is complete, so render the same
        # final template the finalize node will publish.
        markdown, _toc = render_article(
            merged_markdown,
            plan,
            research,
            brief=brief,
            seo=seo,
            images=images,
            generated_at=datetime.now(UTC),
        )
        cited = resolve_cited_sources(merged_markdown, research) if research is not None else []
    else:
        markdown = render_partial_article(
            plan,
            research,
            worker_outputs,
            brief=brief,
            images=images,
            image_plan=image_plan,
            generated_at=datetime.now(UTC),
            stage_label=stage_label,
        )
        cited = (
            resolve_cited_sources(markdown, research, include_all_when_uncited=False)
            if research is not None
            else []
        )
    if not markdown.strip():
        return
    if markdown == (document.content_markdown or ""):
        return

    word_count = len(markdown.split())
    BlogDocumentRepository.update_draft(
        session,
        document,
        title=(plan.title if plan is not None else document.title),
        markdown=markdown,
        word_count=word_count,
        reading_time_minutes=max(1, round(word_count / 220)),
        plan=(plan.model_dump(mode="json") if plan is not None else None),
        research=(research.model_dump(mode="json") if research is not None else None),
    )
    if research is not None:
        BlogSourceRepository.replace_for_blog(
            session,
            document.id,
            [source.model_dump(mode="json") for source in cited],
        )

    etag = _preview_digest(markdown, [source.id for source in cited])
    event_bus.publish(
        task.conversation_id,
        {
            "type": "preview",
            "task_id": str(task.id),
            "document_id": str(document.id),
            "version": document.version,
            "status": document.status,
            "is_partial": True,
            "etag": etag,
            "word_count": word_count,
            "node": node,
            "stage": stage_label,
            "progress_percent": task.progress_percent,
        },
    )


def _fail_task(
    session: Session,
    task: AgentTask,
    state_json: dict[str, Any],
    *,
    code: str,
    message: str,
    next_step: str,
    detail: str | None = None,
) -> None:
    error: dict[str, Any] = {"code": code, "message": message, "next_step": next_step}
    if detail:
        error["detail"] = detail[:300]
    AgentTaskRepository.fail(session, task, error, state_json=state_json)

    document_id = state_json.get("document_id")
    if document_id:
        document = BlogDocumentRepository.get_for_owner(
            session, UUID(str(document_id)), task.owner_id
        )
        if document is not None:
            BlogDocumentRepository.update_status(session, document, "failed")

    MessageRepository.create(
        session,
        task.conversation_id,
        "assistant",
        message,
        "text",
        {"error": error, "surface": "blog"},
    )
    _publish_task(task)
    event_bus.publish(
        task.conversation_id, {"type": "error", "error": error, "task_id": str(task.id)}
    )
    event_bus.publish(
        task.conversation_id, {"type": "done", "task_id": str(task.id), "status": "failed"}
    )


def _cancel_task(
    session: Session,
    task: AgentTask,
    state_json: dict[str, Any],
) -> None:
    """Persist and broadcast a user-requested stop."""

    AgentTaskRepository.cancel(session, task)
    document_id = state_json.get("document_id")
    if document_id:
        document = BlogDocumentRepository.get_for_owner(
            session, UUID(str(document_id)), task.owner_id
        )
        if document is not None:
            BlogDocumentRepository.update_status(session, document, "failed")
    MessageRepository.create(
        session,
        task.conversation_id,
        "assistant",
        STOPPED_MESSAGE,
        "text",
        {"stopped": True, "surface": "blog"},
    )
    _publish_task(task)
    event_bus.publish(
        task.conversation_id, {"type": "cancelled", "task_id": str(task.id), "status": "cancelled"}
    )
    event_bus.publish(
        task.conversation_id, {"type": "done", "task_id": str(task.id), "status": "cancelled"}
    )


def _pause_task(
    session: Session,
    task: AgentTask,
    state_json: dict[str, Any],
    *,
    node: str = "start",
    completed: list[str] | None = None,
    state: dict[str, Any] | None = None,
) -> None:
    """Persist a resumable checkpoint without touching the document or thread.

    The control endpoint writes its durable status in a different session, so
    refresh before deciding: a hard stop must not be rewritten as a pause.
    """

    session.refresh(task)
    if task.status in {"cancelled", "stopped"} or not is_pause_requested(task.id):
        # A legacy stop signal (or a durable stop) keeps its cancel semantics.
        _cancel_task(session, task, state_json)
        return

    completed_steps = list(completed) if completed is not None else None
    graph_state = state or {}
    checkpoint = dict(state_json)
    if graph_state:
        checkpoint["graph_state"] = _snapshot(graph_state)
    AgentTaskRepository.pause(
        session,
        task,
        state_json=checkpoint,
        completed_steps=completed_steps,
        step_index=len(completed_steps) if completed_steps is not None else None,
        progress_percent=task.progress_percent,
    )
    _publish_task(task)
    event_bus.publish(
        task.conversation_id,
        {"type": "paused", "task_id": str(task.id), "status": "paused"},
    )


def run_blog_task(
    task_id: UUID | str,
    settings: Any,
    *,
    engine: Any = None,
    graph_factory: Any = None,
    runtime_factory: Any = None,
) -> None:
    """Run one claimed blog task to completion, then release its lease.

    ``graph_factory`` and ``runtime_factory`` are injection points for tests;
    production uses the compiled LangGraph and real adapters by default.
    """

    active_engine = engine or get_engine(settings.resolved_database_url or "")
    build_graph = graph_factory or build_blog_graph
    build_runtime = runtime_factory or _build_runtime

    with Session(active_engine) as session:
        task = session.get(AgentTask, UUID(str(task_id)))
        if task is None or task.task_type not in BLOG_TASK_TYPES:
            return
        if task.status in {"completed", "failed", "cancelled", "stopped", "paused"}:
            return
        if not AgentTaskRepository.claim(session, task.id):
            return
        cancel_event = event_for(task.id)
        if cancel_event.is_set():
            _pause_task(session, task, dict(task.state_json or {}))
            clear_cancel(task.id)
            return
        cancel_event.clear()

        session.expire_all()
        task = session.get(AgentTask, task.id)
        assert task is not None
        conversation = ConversationRepository.get_for_owner(
            session, task.conversation_id, task.owner_id, surface="blog"
        )
        if conversation is None:
            _fail_task(
                session,
                task,
                dict(task.state_json or {}),
                code="BLOG_NOT_FOUND",
                message="This blog session is no longer available.",
                next_step="Create a new blog session and try again.",
            )
            return

        state_json = dict(task.state_json or {})
        checkpoint_json = state_json
        last_node = "start"
        completed: list[str] = []
        state = _initial_state(task, state_json)
        _checkpoint(
            session,
            task,
            node="start",
            completed=completed,
            state=state,
            state_json=state_json,
        )
        try:
            _persist_live_preview(session, task, state, state_json, "start")
        except Exception:
            logger.warning("blog live preview persist failed node=start", exc_info=False)
        try:
            runtime = build_runtime(settings, session, task, conversation)
            graph = build_graph(runtime)
            for update in graph.stream(state, stream_mode="updates"):
                for node, patch in update.items():
                    if isinstance(patch, dict):
                        _apply_state_patch(state, patch)
                    completed.append(node)
                    persistent = dict(state_json)
                    persistent["graph_state"] = _snapshot(state)
                    checkpoint_json = persistent
                    last_node = node
                    _checkpoint(
                        session,
                        task,
                        node=node,
                        completed=completed,
                        state=state,
                        state_json=persistent,
                    )
                    try:
                        _persist_live_preview(session, task, state, persistent, node)
                    except Exception:
                        logger.warning(
                            "blog live preview persist failed node=%s",
                            node,
                            exc_info=False,
                        )

            # Rendering here keeps the first reader click on the cached-bytes
            # path. A failure is diagnostic only: the article is already saved
            # and the download endpoint can still render on demand.
            raw_document_id = state.get("document_id")
            document_id = UUID(str(raw_document_id)) if raw_document_id else None
            storage = getattr(runtime, "storage", None)
            if document_id is not None and storage is not None:
                try:
                    document = BlogDocumentRepository.get_for_owner(
                        session, document_id, task.owner_id
                    )
                    if document is not None:
                        warm_pdf_cache(session, storage, document)
                except Exception:
                    logger.warning("blog pdf warm-up after finalize failed", exc_info=False)

            final = state.get("final")
            result_json = {
                "document_id": state_json.get("document_id"),
                "warnings": list(state.get("warnings") or []),
            }
            if isinstance(final, dict):
                result_json.update(
                    {
                        "title": final.get("title"),
                        "slug": final.get("slug"),
                        "mode": final.get("mode"),
                        "word_count": final.get("word_count"),
                    }
                )
            persistent = dict(state_json)
            persistent["graph_state"] = _snapshot(state)
            AgentTaskRepository.complete(session, task, result_json, state_json=persistent)
            _publish_task(task)
            event_bus.publish(
                task.conversation_id,
                {"type": "done", "task_id": str(task.id), "status": "completed"},
            )
        except BlogCancelled:
            _pause_task(
                session,
                task,
                checkpoint_json,
                node=last_node,
                completed=completed,
                state=state,
            )
        except AppError as exc:
            _fail_task(
                session,
                task,
                state_json,
                code=exc.code,
                message=exc.message,
                next_step=exc.next_step,
            )
        except Exception as exc:  # a failed run must still release its lease
            # Only the exception type is user-facing; raw provider text can carry
            # URLs or identifiers that must never reach an error envelope.
            logger.warning("blog task failed type=%s", type(exc).__name__)
            _fail_task(
                session,
                task,
                state_json,
                code="BLOG_GENERATION_FAILED",
                message=GENERATION_FAILED_MESSAGE,
                next_step="Retry the request. If it continues, provide the request ID to support.",
                detail=type(exc).__name__,
            )
        finally:
            clear_cancel(task.id)


def _snapshot(state: dict[str, Any]) -> dict[str, Any]:
    """Keep the durable checkpoint small and JSON-safe."""

    return {key: state[key] for key in CHECKPOINT_STATE_KEYS if key in state}


def find_client_request_task(
    session: Session, conversation_id: UUID, client_request_id: str
) -> AgentTask | None:
    """Return the newest task in a conversation with the same client request id."""

    statement = (
        select(AgentTask)
        .where(AgentTask.conversation_id == conversation_id)
        .order_by(AgentTask.created_at.desc())
        .limit(25)
    )
    for task in session.scalars(statement):
        state_json = task.state_json if isinstance(task.state_json, dict) else {}
        if state_json.get("client_request_id") == client_request_id:
            return task
    return None


__all__ = [
    "BLOG_TASK_TYPES",
    "CHECKPOINT_STATE_KEYS",
    "NODE_PROGRESS",
    "find_client_request_task",
    "recover_stale_blog_tasks",
    "run_blog_task",
    "start_blog_task",
]
