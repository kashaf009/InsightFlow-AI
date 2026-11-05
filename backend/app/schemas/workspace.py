"""Workspace contracts for the unified chat entry point."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from .chat import ConversationResponse


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID | None
    name: str | None
    created_at: datetime | None
    conversations: list[ConversationResponse]
