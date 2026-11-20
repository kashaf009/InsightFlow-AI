"""Blog API errors map onto the shared, user-safe error envelope."""

from __future__ import annotations

import pytest
from app.core.errors import (
    REQUEST_ID_HEADER,
    AppError,
    BlogDisabledError,
    BlogDocumentNotReadyError,
    BlogImageError,
    BlogMediaLinkInvalidError,
    BlogNotFoundError,
    BlogPDFError,
    BlogResearchError,
    handle_app_error,
)
from fastapi import Request


def _request() -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/blog/sessions",
            "headers": [],
            "query_string": b"",
        }
    )


@pytest.mark.parametrize(
    ("error", "status_code", "code"),
    [
        (BlogDisabledError, 403, "BLOG_DISABLED"),
        (BlogNotFoundError, 404, "BLOG_NOT_FOUND"),
        (BlogDocumentNotReadyError, 409, "BLOG_DOCUMENT_NOT_READY"),
        (BlogResearchError, 502, "BLOG_RESEARCH_FAILED"),
        (BlogImageError, 502, "BLOG_IMAGE_FAILED"),
        (BlogPDFError, 503, "BLOG_PDF_FAILED"),
        (BlogMediaLinkInvalidError, 403, "BLOG_MEDIA_LINK_INVALID"),
    ],
)
def test_blog_errors_use_stable_codes(error: type[AppError], status_code: int, code: str) -> None:
    exc = error()

    assert isinstance(exc, AppError)
    assert exc.status_code == status_code
    assert exc.code == code
    assert exc.message
    assert exc.next_step
    assert exc.details is None


def test_blog_error_renders_standard_envelope() -> None:
    import asyncio
    import json

    response = asyncio.run(handle_app_error(_request(), BlogDocumentNotReadyError()))

    assert response.status_code == 409
    assert REQUEST_ID_HEADER in response.headers
    payload = json.loads(response.body)
    error = payload["error"]
    assert error["code"] == "BLOG_DOCUMENT_NOT_READY"
    assert error["message"] == "This article is still being generated."
    assert error["next_step"]
    assert error["request_id"]
