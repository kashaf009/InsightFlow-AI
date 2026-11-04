"""Schemas for chat interface."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    title: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=10000)
    content_type: Literal["text"] = "text"


class MessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    conversation_id: UUID
    role: str
    content: str
    content_type: str
    metadata_json: dict[str, Any]
    created_at: datetime


class AgentThoughtResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    task_id: UUID
    thought_type: str
    content: str
    metadata_json: dict[str, Any]
    created_at: datetime


class AgentTaskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    conversation_id: UUID
    task_type: str
    status: str
    progress_percent: int
    current_step: str | None
    result_json: dict[str, Any] | None
    error_json: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class ChatStateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation: ConversationResponse
    messages: list[MessageResponse]
    active_task: AgentTaskResponse | None
    thoughts: list[AgentThoughtResponse]
    needs_human_input: bool
    human_prompt: str | None
