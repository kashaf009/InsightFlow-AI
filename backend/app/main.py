"""FastAPI application entry point."""

from fastapi import FastAPI
from pydantic import BaseModel

APP_VERSION = "0.1.0"


class HealthResponse(BaseModel):
    """Public response for the service health endpoint."""

    status: str
    version: str


app = FastAPI(
    title="InsightFlow AI API",
    version=APP_VERSION,
)


@app.get("/api/v1/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Report that the HTTP application is available."""

    return HealthResponse(status="ok", version=APP_VERSION)
