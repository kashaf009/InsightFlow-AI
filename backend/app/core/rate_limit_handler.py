"""Custom rate limit exception handler to match API error envelope."""

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from .errors import REQUEST_ID_HEADER, request_id_for


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Return rate limit errors in the standard error envelope."""
    request_id = request_id_for(request)
    return JSONResponse(
        status_code=429,
        content={
            "error": {
                "code": "RATE_LIMIT_EXCEEDED",
                "message": "Too many requests. Please try again later.",
                "next_step": "Wait and retry the request.",
                "request_id": request_id,
            }
        },
        headers={REQUEST_ID_HEADER: request_id},
    )
