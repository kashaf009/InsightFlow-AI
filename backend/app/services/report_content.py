"""Deterministic report composition for the unified chat workflow."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from ..schemas.dashboard_presentation import KpiCard
from ..schemas.dashboards import DashboardWidgetView
from ..schemas.profiles import DatasetProfile
from ..schemas.report_content import (
    ReportContent,
    ReportKpiItem,
    ReportSection,
    ReportVisualization,
)
from .dashboard_presentation import build_dashboard_presentation
from .report_document import build_report_document

_LIMITATIONS = (
    "This report renders persisted analysis results only.",
    "Recommendations are advisory and require human review before any action.",
)


def build_report_content(
    *,
    project_id: UUID,
    dataset_id: UUID,
    dataset_name: str,
    conversation_id: UUID | None,
    analysis_run_id: UUID | None,
    dashboard_id: UUID | None,
    analysis_summary: dict[str, Any],
    profile: dict[str, Any] | None,
    cleaning: dict[str, Any] | None,
    dashboard_spec: dict[str, Any] | None,
    widget_views: list[dict[str, Any]] | None,
    generated_at: datetime,
    profile_result_id: UUID | None = None,
    mapping: dict[str, Any] | None = None,
) -> ReportContent:
    kind = str(analysis_summary.get("kind") or "tabular")
    observations = [str(item) for item in analysis_summary.get("observations") or []]
    kpis = _kpis(analysis_summary)
    visualizations = _visualizations(dashboard_spec, widget_views)
    quality = _quality_section(profile)
    cleaning_section = _cleaning_section(cleaning)
    trends = _trends(observations)
    findings = _statistical_findings(profile)
    anomalies = _anomalies(profile)
    insights = _business_insights(observations, kpis)
    recommendations = _recommendations(kind, observations, quality)

    document = _document(
        widget_views=widget_views,
        title=f"{dataset_name} analysis report",
        dataset_name=dataset_name,
        kind=kind,
        generated_at=generated_at,
        profile=profile,
        profile_result_id=profile_result_id,
        mapping=mapping,
    )
    if document is not None:
        kpis = [_kpi_item(card) for card in document.kpis]

    executive_summary = _executive_summary(dataset_name, kind, observations, kpis)
    row_count = profile.get("row_count") if profile else analysis_summary.get("row_count")
    column_count = profile.get("column_count") if profile else analysis_summary.get("column_count")
    analysis_label = "tabular revenue analysis" if kind == "tabular" else "document review"
    sections = [
        ReportSection(
            key="dataset_overview",
            title="Dataset Overview",
            paragraphs=[
                f"Dataset: {dataset_name}.",
                f"Rows: {_number(row_count)}.",
                f"Columns: {_number(column_count)}.",
                f"Analysis type: {analysis_label}.",
            ],
        ),
        ReportSection(
            key="data_quality",
            title="Data Quality Summary",
            paragraphs=quality["paragraphs"],
            bullets=quality["bullets"],
        ),
        ReportSection(
            key="data_cleaning",
            title="Data Cleaning Summary",
            paragraphs=cleaning_section["paragraphs"],
            bullets=cleaning_section["bullets"],
        ),
        ReportSection(
            key="exploratory_analysis",
            title="Exploratory Data Analysis",
            paragraphs=[
                "The analysis was computed from the persisted dataset version and stored "
                "metric results."
            ],
            bullets=observations or ["No observations were produced."],
        ),
        ReportSection(
            key="key_performance_indicators",
            title="Key Performance Indicators",
            bullets=[f"{kpi.label}: {_format_kpi(kpi)}" for kpi in kpis if kpi.available]
            or ["No KPI metrics were available for this dataset."],
        ),
        ReportSection(
            key="trends",
            title="Important Trends",
            bullets=trends or ["No time-based trend could be computed."],
        ),
        ReportSection(
            key="statistical_findings",
            title="Statistical Findings",
            bullets=findings or ["No additional statistical findings were produced."],
        ),
        ReportSection(
            key="visualizations",
            title="Visualizations",
            bullets=[_visualization_line(item) for item in visualizations]
            or ["No visualizations were generated."],
        ),
        ReportSection(
            key="anomalies",
            title="Anomalies and Observations",
            bullets=anomalies or ["No anomalies were detected by the deterministic profiler."],
        ),
        ReportSection(
            key="business_insights",
            title="Business Insights",
            bullets=insights or ["No business insight could be derived."],
        ),
        ReportSection(
            key="recommendations",
            title="Recommendations",
            bullets=recommendations,
        ),
        ReportSection(
            key="conclusion",
            title="Final Conclusion",
            paragraphs=[
                "The dataset was ingested, profiled, analyzed, and summarized from persisted "
                "results. Use the dashboard or a follow-up question to explore any finding in "
                "more detail."
            ],
        ),
    ]

    return ReportContent(
        content_version="2.0" if document is not None else "1.0",
        title=f"{dataset_name} analysis report",
        generated_at=generated_at,
        project_id=project_id,
        dataset_id=dataset_id,
        dataset_name=dataset_name,
        conversation_id=conversation_id,
        analysis_run_id=analysis_run_id,
        dashboard_id=dashboard_id,
        executive_summary=executive_summary,
        sections=sections,
        kpis=kpis,
        visualizations=visualizations,
        observations=observations,
        recommendations=recommendations,
        limitations=list(_LIMITATIONS),
        metadata={
            "kind": kind,
            "row_count": row_count,
            "column_count": column_count,
            "cleaning": cleaning,
        },
        document=document,
    )


def _document(
    *,
    widget_views: list[dict[str, Any]] | None,
    title: str,
    dataset_name: str,
    kind: str,
    generated_at: datetime,
    profile: dict[str, Any] | None,
    profile_result_id: UUID | None,
    mapping: dict[str, Any] | None,
):
    """Build the document only when persisted widget views are available."""

    if not widget_views:
        return None
    try:
        widgets = [DashboardWidgetView.model_validate(view) for view in widget_views]
        parsed_profile = DatasetProfile.model_validate(profile) if profile else None
        presentation = build_dashboard_presentation(
            widgets,
            title=title,
            dataset_name=dataset_name,
            generated_at=generated_at,
            profile=parsed_profile,
            profile_result_id=profile_result_id,
        )
        return build_report_document(
            presentation,
            report_title=title,
            domain="Revenue analysis" if kind == "tabular" else "Document review",
            generated_at=generated_at,
            mapping=mapping,
            limitations=list(_LIMITATIONS),
        )
    except (ValidationError, ValueError):
        return None


def _kpi_item(card: KpiCard) -> ReportKpiItem:
    return ReportKpiItem(
        metric=card.metric,
        label=card.label,
        value=card.value if card.available else None,
        unit=card.unit,
        available=card.available,
        reason=card.reason,
        delta_percent=(
            card.comparison.change_percent if card.comparison is not None else None
        ),
        direction=card.direction,
        comparison_label=(
            f"vs {card.comparison.label_a}" if card.comparison is not None else None
        ),
        formatted=card.value_text,
        explanation=card.explanation,
    )


def _kpis(summary: dict[str, Any]) -> list[ReportKpiItem]:
    items: list[ReportKpiItem] = []
    for item in summary.get("kpis") or []:
        if not isinstance(item, dict):
            continue
        items.append(
            ReportKpiItem(
                metric=str(item.get("metric") or "revenue"),
                label=str(item.get("label") or item.get("metric") or "Metric"),
                value=item.get("value") if isinstance(item.get("value"), (int, float)) else None,
                unit=str(item.get("unit") or "currency"),
                available=bool(item.get("available")),
                reason=item.get("reason") if isinstance(item.get("reason"), str) else None,
            )
        )
    return items


def _visualizations(
    spec: dict[str, Any] | None,
    views: list[dict[str, Any]] | None,
) -> list[ReportVisualization]:
    if not spec:
        return []
    availability = {str(view.get("widget_id")): bool(view.get("available")) for view in views or []}
    items: list[ReportVisualization] = []
    for widget in spec.get("widgets") or []:
        if not isinstance(widget, dict):
            continue
        widget_id = str(widget.get("id") or "widget")
        items.append(
            ReportVisualization(
                widget_id=widget_id,
                widget_type=str(widget.get("type") or "kpi"),
                title=str(widget.get("title") or "Widget"),
                metric=str(widget.get("metric") or "revenue"),
                available=availability.get(widget_id, False),
            )
        )
    return items


def _quality_section(profile: dict[str, Any] | None) -> dict[str, list[str]]:
    if not profile:
        return {
            "paragraphs": ["No stored quality profile was available."],
            "bullets": [],
        }
    missing = profile.get("missing_value_count")
    duplicates = profile.get("duplicate_row_count")
    bullets = [
        f"Missing values: {_number(missing)} "
        f"({profile.get('missing_value_percent', 0):.2f}% of cells).",
        f"Duplicate rows detected: {_number(duplicates)}.",
        f"Columns profiled: {_number(profile.get('column_count'))}.",
    ]
    return {
        "paragraphs": ["Quality signals come from the deterministic profiler."],
        "bullets": bullets,
    }


def _cleaning_section(cleaning: dict[str, Any] | None) -> dict[str, list[str]]:
    if not cleaning:
        return {"paragraphs": ["No cleaning step was recorded."], "bullets": []}
    if not cleaning.get("applied"):
        reasons = cleaning.get("reasons") or ["No material quality issues required cleaning."]
        return {
            "paragraphs": ["The dataset was already clean enough for analysis."],
            "bullets": [str(reason) for reason in reasons],
        }
    operations = cleaning.get("operations") or []
    return {
        "paragraphs": ["A separate processed version was created; the original upload was kept."],
        "bullets": [str(operation) for operation in operations] or ["A cleaning pass was applied."],
    }


def _trends(observations: list[str]) -> list[str]:
    return [item for item in observations if "period" in item.lower() or "trend" in item.lower()]


def _statistical_findings(profile: dict[str, Any] | None) -> list[str]:
    if not profile:
        return []
    findings: list[str] = []
    for column in (profile.get("columns") or [])[:8]:
        if not isinstance(column, dict):
            continue
        numeric = column.get("numeric_summary")
        if not isinstance(numeric, dict):
            continue
        findings.append(
            f"{column.get('name')}: mean {numeric.get('mean'):,.2f}, "
            f"median {numeric.get('median'):,.2f}, "
            f"range {numeric.get('minimum'):,.2f} to {numeric.get('maximum'):,.2f}."
        )
    return findings


def _anomalies(profile: dict[str, Any] | None) -> list[str]:
    if not profile:
        return []
    return [
        str(item.get("message"))
        for item in profile.get("anomalies") or []
        if isinstance(item, dict) and item.get("message")
    ][:10]


def _business_insights(observations: list[str], kpis: list[ReportKpiItem]) -> list[str]:
    insights = list(observations[:4])
    available = [kpi for kpi in kpis if kpi.available]
    if available:
        insights.append(
            "The leading KPI is " + f"{available[0].label.lower()} at {_format_kpi(available[0])}."
        )
    return insights


def _recommendations(
    kind: str, observations: list[str], quality: dict[str, list[str]]
) -> list[str]:
    recommendations: list[str] = []
    if kind == "tabular":
        recommendations.append("Review the dashboard for the dimensions that matter most.")
        recommendations.append(
            "Ask a follow-up question to drill into a product, region, or period."
        )
    else:
        recommendations.append("Use the extracted document text to ask a focused follow-up.")
    if any("decreased" in item.lower() for item in observations):
        recommendations.append("Investigate the period with the largest decline before acting.")
    if quality["bullets"] and "Duplicate rows detected: 0." not in quality["bullets"]:
        recommendations.append("Decide whether duplicate rows are valid repeat transactions.")
    return recommendations


def _executive_summary(
    dataset_name: str,
    kind: str,
    observations: list[str],
    kpis: list[ReportKpiItem],
) -> str:
    lead = observations[0] if observations else "The analysis completed successfully."
    if kind == "tabular":
        return (
            f"{dataset_name} was analyzed successfully. {lead} "
            "The report below records the persisted metrics, quality signals, and "
            "recommendations produced by the analysis."
        )
    return (
        f"{dataset_name} was processed as a document. {lead} "
        "No revenue metrics were inferred from the document."
    )


def _format_kpi(kpi: ReportKpiItem) -> str:
    # Prefer the server-formatted value, which carries the persisted currency
    # token. Never guess a currency symbol for older items that lack it.
    if kpi.formatted:
        return kpi.formatted
    if kpi.value is None:
        return "unavailable"
    if kpi.unit == "currency":
        return f"{kpi.value:,.2f}"
    if kpi.unit == "currency_per_order":
        return f"{kpi.value:,.2f} per order"
    if kpi.unit == "units":
        return f"{kpi.value:,.0f} units"
    if kpi.unit == "orders":
        return f"{kpi.value:,.0f} orders"
    return f"{kpi.value:,.2f}"


def _number(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{value:,.0f}"
    return "unknown"


def _visualization_line(item: ReportVisualization) -> str:
    state = "available" if item.available else "unavailable"
    return f"{item.title} ({item.widget_type}) — {state}"
