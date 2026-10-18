"""FastAPI application entry point."""

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError

from .api.endpoints.health import router as health_router
from .api.endpoints.projects import router as projects_router
from .config.settings import get_settings
from .core.errors import (
    AppError,
    handle_app_error,
    handle_http_error,
    handle_unexpected_error,
    handle_validation_error,
)
from .middlewares.request_id import RequestIDMiddleware


def create_app() -> FastAPI:
    """Create the API with public health and shared HTTP safeguards."""

    application = FastAPI(
        title="InsightFlow AI API",
        version=get_settings().app_version,
    )
    application.add_middleware(RequestIDMiddleware)
    application.add_exception_handler(AppError, handle_app_error)
    application.add_exception_handler(HTTPException, handle_http_error)
    application.add_exception_handler(RequestValidationError, handle_validation_error)
    application.add_exception_handler(Exception, handle_unexpected_error)
    application.include_router(health_router)
    application.include_router(projects_router)

    return application


app = create_app()
