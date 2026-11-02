"""Safe request and response contracts for natural-language analyses."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .agent import (
    MAX_ANALYSIS_REQUEST_CHARS,
    MAX_TOOL_SUMMARY_CHARS,
    AnalysisObservation,
    AnalysisPlan,
    AnswerStatus,
    ToolName,
    ToolStatus,
)
from .dashboards import DashboardSpec
from .recommendations import RecommendationSet, unavailable_recommendations
from .runs import RunStatusValue

MAX_ANALYSIS_ERROR_MESSAGE_CHARS = 300
MAX_ANALYSIS_TOOLS = 12


class AnalysisCreateRequest(BaseModel):
    """One bounded natural-language question for an owned dataset."""

    model_config = ConfigDict(extra="forbid")

    request_text: str = Field(min_length=1, max_length=MAX_ANALYSIS_REQUEST_CHARS)
    version_id: UUID | None = None

    @field_validator("request_text")
    @classmethod
    def _clean_request(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("request_text must not be empty")
        return cleaned


class AnalysisToolSummary(BaseModel):
    """A redacted summary of one executed tool call, without its payload."""

    model_config = ConfigDict(extra="forbid")

    tool: ToolName
    status: ToolStatus
    summary: str = Field(min_length=1, max_length=MAX_TOOL_SUMMARY_CHARS)
    result_ids: list[UUID] = Field(default_factory=list, max_length=12)
    error_code: str | None = Field(default=None, max_length=100)


class AnalysisAnswerSummary(BaseModel):
    """The model-authored answer with only persisted result references."""

    model_config = ConfigDict(extra="forbid")

    status: AnswerStatus
    summary: str = Field(min_length=1, max_length=2_000)
    observations: list[AnalysisObservation] = Field(default_factory=list, max_length=12)
    clarifying_question: str | None = Field(default=None, min_length=1, max_length=500)
    missing_data: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=10)
    recommendations: RecommendationSet = Field(default_factory=unavailable_recommendations)


class AnalysisEnvelope(BaseModel):
    """The bounded, safe content persisted in ``runs.summary_json``."""

    model_config = ConfigDict(extra="forbid")

    envelope_version: Literal[1] = 1
    answer: AnalysisAnswerSummary | None = None
    tools: list[AnalysisToolSummary] = Field(default_factory=list, max_length=MAX_ANALYSIS_TOOLS)
    tool_calls_used: int = Field(default=0, ge=0, le=8)
    total_tokens: int = Field(default=0, ge=0)
    elapsed_seconds: float = Field(default=0, ge=0)
    error_message: str | None = Field(
        default=None, min_length=1, max_length=MAX_ANALYSIS_ERROR_MESSAGE_CHARS
    )


class AnalysisEventView(BaseModel):
    """One safe step event exposed to the workspace."""

    model_config = ConfigDict(extra="forbid")

    step_name: str
    status: str
    tool: str | None = None
    summary: str | None = None
    result_ids: list[UUID] = Field(default_factory=list, max_length=12)
    error_code: str | None = None
    created_at: datetime


class AnalysisResponse(BaseModel):
    """Owner-scoped analysis status, plan, answer, and step list."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    dataset_id: UUID | None
    dataset_version_id: UUID | None
    status: RunStatusValue
    request_text: str | None
    plan: AnalysisPlan | None = None
    answer: AnalysisAnswerSummary | None = None
    steps: list[AnalysisEventView] = Field(default_factory=list, max_length=60)
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class AnalysisDashboardCreate(BaseModel):
    """A dashboard draft saved from one completed analysis."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=160)
    spec: DashboardSpec

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("title must not be empty")
        return cleaned


__all__ = [
    "AnalysisAnswerSummary",
    "AnalysisCreateRequest",
    "AnalysisDashboardCreate",
    "AnalysisEnvelope",
    "AnalysisEventView",
    "AnalysisResponse",
    "AnalysisToolSummary",
]
