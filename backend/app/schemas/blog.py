"""Request and response schemas for the blog workspace API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..blog.schemas import (
    BlogBrief,
    BlogPlan,
    ImageMode,
    QualityReport,
    ResearchBundle,
    ResearchMode,
    SeoMetadata,
    SourceRecord,
    Tone,
)
from .chat import AgentTaskResponse, AgentThoughtResponse, ConversationResponse, MessageResponse


class BlogSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)


class BlogSessionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    title: str | None
    status: str
    surface: str
    created_at: datetime
    updated_at: datetime


class BlogBriefInput(BaseModel):
    """Optional fields the composer sends alongside the topic message."""

    model_config = ConfigDict(extra="forbid")

    audience: str = Field(default="business and data leaders", max_length=200)
    tone: Tone = "analytical"
    target_word_count: int = Field(default=1200, ge=300, le=10_000)
    language: str = Field(default="en", min_length=2, max_length=10)
    keywords: list[str] = Field(default_factory=list, max_length=12)
    must_include: list[str] = Field(default_factory=list, max_length=12)
    must_avoid: list[str] = Field(default_factory=list, max_length=12)
    research_mode: ResearchMode = "auto"
    image_mode: ImageMode = "auto"

    def to_brief(self, topic: str) -> BlogBrief:
        return BlogBrief(
            topic=topic,
            audience=self.audience,
            tone=self.tone,
            target_word_count=self.target_word_count,
            language=self.language,
            keywords=self.keywords,
            must_include=self.must_include,
            must_avoid=self.must_avoid,
            research_mode=self.research_mode,
            image_mode=self.image_mode,
        )


class BlogMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=8000)
    brief: BlogBriefInput | None = None
    client_request_id: str | None = Field(default=None, max_length=100)


class BlogDocumentSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    conversation_id: UUID
    version: int
    supersedes_id: UUID | None
    status: str
    title: str
    slug: str
    mode: str
    word_count: int | None
    reading_time_minutes: int | None
    has_pdf: bool
    has_cover: bool
    source_count: int = 0
    image_count: int = 0
    created_at: datetime
    updated_at: datetime


class BlogSourceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    source_key: str
    url: str
    title: str
    domain: str
    snippet: str
    published_at: datetime | None
    credibility: str
    score: float
    used_in_sections: list[str]


class BlogImageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    role: str
    section_id: str | None
    anchor: str | None
    alt_text: str
    caption: str
    provider: str
    model: str
    size: str
    width: int | None
    height: int | None
    status: str
    error_code: str | None
    url: str | None
    placeholder_data_url: str | None = None


class BlogDocumentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: BlogDocumentSummary
    brief: dict[str, Any]
    plan: BlogPlan | None
    research: ResearchBundle | None
    seo: SeoMetadata | None
    quality: QualityReport | None
    content_markdown: str
    sources: list[BlogSourceResponse]
    images: list[BlogImageResponse]
    warnings: list[str]


class BlogPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    version: int
    title: str
    markdown: str
    sources: list[SourceRecord]
    images: list[BlogImageResponse]
    word_count: int
    reading_time_minutes: int
    etag: str
    status: str = "ready"
    is_partial: bool = False
    updated_at: datetime | None = None


class BlogStateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation: ConversationResponse
    messages: list[MessageResponse]
    active_task: AgentTaskResponse | None
    thoughts: list[AgentThoughtResponse]
    documents: list[BlogDocumentSummary]
    active_document_id: UUID | None
    is_generating: bool


class BlogCancelAccepted(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID | None
    status: Literal["cancelled", "idle"]
    message: str


class BlogControlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID | None = None


class BlogPauseAccepted(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID | None
    status: Literal["paused", "idle"]
    message: str


class BlogMessageAccepted(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: UUID
    task_id: UUID | None
    document_id: UUID | None
    status: Literal["processing", "revision_started", "duplicate"]


class BlogReviseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instruction: str = Field(min_length=3, max_length=4000)
    brief: BlogBriefInput | None = None


class BlogRegenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    force_refresh: bool = True
