"""Typed contracts for deterministic dashboard reports."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .analytics import MetricName, MetricUnit, MetricWarning
from .profiles import ProfileAnomaly
from .recommendations import RecommendationSet

REPORT_VERSION = "1.0"
FINDINGS_STATUS = Literal["available", "unavailable"]


class ReportKpi(BaseModel):
    """One persisted KPI summary from a saved dashboard widget."""

    model_config = ConfigDict(extra="forbid")

    metric: MetricName
    unit: MetricUnit
    title: str
    value: float | None = None
    available: bool = False
    reason_code: str | None = None
    reason: str | None = None


class ReportQualityNotes(BaseModel):
    """Quality signals taken from the stored profile and stored widget warnings."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["available", "unavailable"]
    reason: str | None = None
    row_count: int | None = None
    column_count: int | None = None
    missing_value_count: int | None = None
    missing_value_percent: float | None = None
    duplicate_row_count: int | None = None
    anomalies: list[ProfileAnomaly] = Field(default_factory=list)
    warnings: list[MetricWarning] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class ReportFindings(BaseModel):
    """Verified recommendations from the latest succeeded analysis, with provenance."""

    model_config = ConfigDict(extra="forbid")

    status: FINDINGS_STATUS
    analysis_id: UUID | None = None
    analysis_request: str | None = None
    analysis_finished_at: datetime | None = None
    recommendations: RecommendationSet


class Report(BaseModel):
    """A deterministic, persisted-data-only dashboard report."""

    model_config = ConfigDict(extra="forbid")

    report_version: str = REPORT_VERSION
    report_generated_at: datetime
    project_id: UUID
    dashboard_id: UUID
    dataset_id: UUID
    dataset_name: str
    dashboard_title: str
    dataset_versions: list[int] = Field(default_factory=list)
    metric_versions: list[str] = Field(default_factory=list)
    kpis: list[ReportKpi] = Field(default_factory=list)
    quality_notes: ReportQualityNotes
    findings: ReportFindings
    limitations: list[str] = Field(default_factory=list)


__all__ = [
    "FINDINGS_STATUS",
    "REPORT_VERSION",
    "Report",
    "ReportFindings",
    "ReportKpi",
    "ReportQualityNotes",
]
