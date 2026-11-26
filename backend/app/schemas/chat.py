"""Schemas for the unified chat interface."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ChatAction = Literal["dashboard", "report", "both", "follow_up"]
ChatControlStatus = Literal["paused", "stopped", "idle"]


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


class UploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    conversation_id: UUID | None
    dataset_id: UUID | None
    original_filename: str
    content_type: str | None
    size_bytes: int | None
    status: str
    error_code: str | None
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
    step_index: int = 0
    completed_steps: list[str] = Field(default_factory=list)
    result_json: dict[str, Any] | None
    error_json: dict[str, Any] | None
    started_at: datetime | None = None
    estimated_remaining_seconds: int | None = None
    estimated_total_seconds: int | None = None
    estimate_range_label: str | None = None
    created_at: datetime
    updated_at: datetime


class ChatStateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation: ConversationResponse
    messages: list[MessageResponse]
    uploads: list[UploadResponse]
    active_task: AgentTaskResponse | None
    thoughts: list[AgentThoughtResponse]
    needs_human_input: bool
    human_prompt: str | None
    actions: list[ChatAction]


class ChatActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: ChatAction


class ChatControlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID | None = None


class ChatControlAccepted(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID | None
    status: ChatControlStatus
    message: str
