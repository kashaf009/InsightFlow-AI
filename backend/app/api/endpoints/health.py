"""Public service health endpoint."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ...config.settings import Settings, get_settings

router = APIRouter(prefix="/api/v1")


class HealthResponse(BaseModel):
    """Public response for the service health endpoint."""

    status: str
    version: str


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Report that the HTTP application is available without credentials."""

    return HealthResponse(status="ok", version=settings.app_version)
