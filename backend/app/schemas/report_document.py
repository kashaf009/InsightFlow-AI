"""Professional report document shared by the web reader, PDF and Excel.

The document is an additive, versioned view over the same persisted results as
the dashboard. It never recomputes a metric: KPIs, charts, insights and
recommendations are copied from the deterministic ``DashboardPresentation``
payload, and only layout text (cover, headings, interpretation) is derived here.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .analytics import MetricFilter
from .dashboard_presentation import (
    ChartSpec,
    Insight,
    KpiCard,
    PresentationMode,
    QualitySummary,
    RecommendationPriority,
)

REPORT_DOCUMENT_VERSION = "2.0"


class ReportCover(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    subtitle: str
    dataset_name: str
    domain: str
    period: str
    generated_at: datetime
    prepared_by: str = "InsightFlow AI"
    confidentiality_note: str
    accent: str


class ReportMapping(BaseModel):
    """One persisted field-to-column mapping, printed in the appendix."""

    model_config = ConfigDict(extra="forbid")

    field: str
    column: str


class ReportDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    row_count: int = Field(ge=0)
    column_count: int | None = None
    date_range: str
    dataset_versions: list[int] = Field(default_factory=list)
    metric_versions: list[str] = Field(default_factory=list)
    currency: str | None = None
    mapping: list[ReportMapping] = Field(default_factory=list)
    quality: QualitySummary


class ReportExecutiveSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    narrative: list[str] = Field(default_factory=list)
    kpi_highlights: list[str] = Field(default_factory=list)
    positives: list[str] = Field(default_factory=list)
    negatives: list[str] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)
    recommendations_summary: list[str] = Field(default_factory=list)


class ReportChart(BaseModel):
    """A chart plus the one-line interpretation printed below it."""

    model_config = ConfigDict(extra="forbid")

    chart: ChartSpec
    interpretation: str


class ReportSectionContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    title: str
    subtitle: str = ""
    paragraphs: list[str] = Field(default_factory=list)
    bullets: list[str] = Field(default_factory=list)
    charts: list[ReportChart] = Field(default_factory=list)
    interpretation: str | None = None


class ReportRisk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    detail: str
    evidence: str
    severity: str


class ReportOpportunity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    detail: str
    evidence: str
    severity: str


class ReportConclusion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paragraphs: list[str] = Field(default_factory=list)


class ReportDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str
    definition: str


class ReportAppendix(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_definitions: list[ReportDefinition] = Field(default_factory=list)
    methodology: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    excluded_charts: list[str] = Field(default_factory=list)
    quality: QualitySummary
    mapping: list[ReportMapping] = Field(default_factory=list)


class ReportProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result_ids: list[UUID] = Field(default_factory=list)
    dataset_versions: list[int] = Field(default_factory=list)
    metric_versions: list[str] = Field(default_factory=list)
    filters: list[MetricFilter] = Field(default_factory=list)
    currency: str | None = None
    scope_note: str
    mode: PresentationMode = "stored"


class ReportRecommendation(BaseModel):
    """A prioritised, advisory next step with its evidence trail."""

    model_config = ConfigDict(extra="forbid")

    id: str
    priority: RecommendationPriority
    title: str
    detail: str
    rationale: str
    next_step: str
    source: Literal["insight_rule", "analysis_run"]
    accent: str


class ReportDocument(BaseModel):
    """The versioned report body shared by every renderer and export."""

    model_config = ConfigDict(extra="forbid")

    document_version: Literal["2.0"] = REPORT_DOCUMENT_VERSION
    generated_at: datetime
    title: str
    subtitle: str
    domain: str
    cover: ReportCover
    executive_summary: ReportExecutiveSummary
    dataset: ReportDataset
    kpis: list[KpiCard] = Field(default_factory=list)
    sections: list[ReportSectionContent] = Field(default_factory=list)
    insights: list[Insight] = Field(default_factory=list)
    risks: list[ReportRisk] = Field(default_factory=list)
    opportunities: list[ReportOpportunity] = Field(default_factory=list)
    recommendations: list[ReportRecommendation] = Field(default_factory=list)
    conclusion: ReportConclusion
    appendix: ReportAppendix
    provenance: ReportProvenance


__all__ = [
    "REPORT_DOCUMENT_VERSION",
    "ReportAppendix",
    "ReportChart",
    "ReportConclusion",
    "ReportCover",
    "ReportDataset",
    "ReportDefinition",
    "ReportDocument",
    "ReportExecutiveSummary",
    "ReportMapping",
    "ReportOpportunity",
    "ReportProvenance",
    "ReportRecommendation",
    "ReportRisk",
    "ReportSectionContent",
]
