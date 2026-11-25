"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded

from .api.endpoints.analyses import router as analyses_router
from .api.endpoints.blog import router as blog_router
from .api.endpoints.chat import router as chat_router
from .api.endpoints.cleaning import router as cleaning_router
from .api.endpoints.dashboards import router as dashboards_router
from .api.endpoints.datasets import router as datasets_router
from .api.endpoints.exports import router as exports_router
from .api.endpoints.health import router as health_router
from .api.endpoints.mapping import router as mapping_router
from .api.endpoints.metrics import router as metrics_router
from .api.endpoints.profiles import router as profiles_router
from .api.endpoints.projects import router as projects_router
from .api.endpoints.reports import router as reports_router
from .api.endpoints.runs import router as runs_router
from .api.endpoints.validation import router as validation_router
from .api.endpoints.versions import router as versions_router
from .api.endpoints.workspace import router as workspace_router
from .blog.cache import get_blog_cache
from .blog.orchestration import bind_blog_scheduler, recover_stale_blog_tasks
from .config.settings import Settings, get_settings
from .core.errors import (
    AppError,
    handle_app_error,
    handle_http_error,
    handle_unexpected_error,
    handle_validation_error,
)
from .core.limiter import limiter
from .core.rate_limit_handler import rate_limit_exceeded_handler
from .middlewares.request_id import RequestIDMiddleware
from .middlewares.size_limit import RequestSizeLimitMiddleware
from .middlewares.timeout import TimeoutMiddleware
from .services.events import event_bus
from .services.orchestrator import recover_stale_tasks
from .services.run_tasks import recover_stale_ingestion_runs
from .services.storage import get_storage_for_bucket

logger = logging.getLogger(__name__)


def _recover_agent_tasks(settings: Settings) -> None:
    """Resume checkpointed agent tasks after a restart without blocking startup."""

    try:
        raw_storage = get_storage_for_bucket(settings, settings.storage_bucket_raw)
        cleaned_storage = get_storage_for_bucket(settings, settings.storage_bucket_cleaned)
    except Exception:
        return
    recover_stale_tasks(settings, raw_storage, cleaned_storage)


def _recover_blog_tasks(settings: Settings) -> None:
    """Resume interrupted blog graph runs after a restart."""

    recover_stale_blog_tasks(settings)


def _prune_blog_cache(settings: Settings) -> None:
    """Remove stale blog cache files left behind by an earlier process."""

    try:
        removed = get_blog_cache(settings).prune()
    except Exception:
        # Cache hygiene is best-effort and must never block application startup.
        return
    if removed:
        logger.info("pruned %s stale blog cache entries", removed)


def create_app() -> FastAPI:
    """Create the API with public health and shared HTTP safeguards."""

    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_application: FastAPI):
        loop = asyncio.get_running_loop()
        event_bus.bind_loop(loop)
        bind_blog_scheduler(loop)
        _recover_agent_tasks(settings)
        _recover_blog_tasks(settings)
        _prune_blog_cache(settings)
        yield

    application = FastAPI(
        title="InsightFlow AI API",
        version=settings.app_version,
        lifespan=lifespan,
    )
    application.state.limiter = limiter
    application.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_cors_origins,
        allow_origin_regex=settings.allowed_cors_origin_regex,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
        allow_headers=["Accept", "Authorization", "Content-Type", "X-Request-ID"],
    )
    application.add_middleware(RequestIDMiddleware)
    application.add_middleware(TimeoutMiddleware, timeout_seconds=300)
    application.add_middleware(RequestSizeLimitMiddleware, max_size_bytes=10 * 1024 * 1024)
    application.add_exception_handler(AppError, handle_app_error)
    application.add_exception_handler(HTTPException, handle_http_error)
    application.add_exception_handler(RequestValidationError, handle_validation_error)
    application.add_exception_handler(Exception, handle_unexpected_error)
    application.include_router(health_router)
    application.include_router(projects_router)
    application.include_router(workspace_router)
    application.include_router(chat_router)
    application.include_router(blog_router)
    application.include_router(dashboards_router)
    application.include_router(datasets_router)
    application.include_router(exports_router)
    application.include_router(cleaning_router)
    application.include_router(analyses_router)
    application.include_router(versions_router)
    application.include_router(validation_router)
    application.include_router(mapping_router)
    application.include_router(metrics_router)
    application.include_router(profiles_router)
    application.include_router(reports_router)
    application.include_router(runs_router)
    recover_stale_ingestion_runs(settings)

    return application


app = create_app()
