"""Typed persisted report content shared by the API and the PDF exporter."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .dashboard_presentation import DeltaDirection
from .report_document import ReportDocument

REPORT_CONTENT_VERSION = "1.0"


class ReportSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    title: str
    paragraphs: list[str] = Field(default_factory=list)
    bullets: list[str] = Field(default_factory=list)


class ReportKpiItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric: str
    label: str
    value: float | None = None
    unit: str
    available: bool
    reason: str | None = None
    delta_percent: float | None = None
    direction: DeltaDirection | None = None
    comparison_label: str | None = None
    formatted: str | None = None
    explanation: str | None = None


class ReportVisualization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    widget_id: str
    widget_type: str
    title: str
    metric: str
    available: bool


class ReportContent(BaseModel):
    """Structured report persisted as JSON and rendered by the web/PDF views."""

    model_config = ConfigDict(extra="forbid")

    content_version: str = REPORT_CONTENT_VERSION
    title: str
    generated_at: datetime
    project_id: UUID
    dataset_id: UUID
    dataset_name: str
    conversation_id: UUID | None = None
    analysis_run_id: UUID | None = None
    dashboard_id: UUID | None = None
    executive_summary: str
    sections: list[ReportSection]
    kpis: list[ReportKpiItem] = Field(default_factory=list)
    visualizations: list[ReportVisualization] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    document: ReportDocument | None = None
