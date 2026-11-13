"""Build the professional report document from one deterministic presentation."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from ..schemas.dashboard_presentation import (
    DashboardPresentation,
    Insight,
    Recommendation,
)
from ..schemas.recommendations import RecommendationSet
from ..schemas.report_document import (
    ReportAppendix,
    ReportChart,
    ReportConclusion,
    ReportCover,
    ReportDataset,
    ReportDefinition,
    ReportDocument,
    ReportExecutiveSummary,
    ReportMapping,
    ReportOpportunity,
    ReportProvenance,
    ReportRecommendation,
    ReportRisk,
    ReportSectionContent,
)
from .palette import EMPHASIS, NEGATIVE, POSITIVE

_CONFIDENTIALITY = "Confidential · prepared for the dashboard owner · not for redistribution."
_MAX_RECOMMENDATIONS = 8

_METRIC_DEFINITIONS = (
    ReportDefinition(
        term="Revenue",
        definition=(
            "Sum of the persisted revenue values for the selected scope. Derived revenue "
            "uses quantity × unit price when the source has no revenue column."
        ),
    ),
    ReportDefinition(
        term="Units sold",
        definition="Sum of the persisted quantity values in the selected scope.",
    ),
    ReportDefinition(
        term="Orders",
        definition="Count of distinct persisted order identifiers in the selected scope.",
    ),
    ReportDefinition(
        term="Average order value",
        definition="Revenue divided by the persisted order count for the same scope.",
    ),
    ReportDefinition(
        term="Change %",
        definition="(latest period − previous period) ÷ |previous period| × 100.",
    ),
    ReportDefinition(
        term="Contribution",
        definition="A dimension value's share of the total change between two stored periods.",
    ),
)

_FIELD_LABELS = {
    "date": "Date",
    "revenue": "Revenue",
    "quantity": "Quantity",
    "unit_price": "Unit price",
    "order_id": "Order ID",
    "product": "Product",
    "category": "Category",
    "region": "Region",
}

_SECTION_KEY_MAP: dict[str, str] = {
    "trend": "trend_analysis",
    "category": "category_analysis",
    "distribution": "distribution_analysis",
    "comparative": "comparative_analysis",
    "advanced": "advanced_analysis",
}


def build_report_document(
    presentation: DashboardPresentation,
    *,
    report_title: str,
    domain: str,
    generated_at: datetime,
    mapping: dict[str, object] | None = None,
    findings: RecommendationSet | None = None,
    limitations: list[str] | None = None,
) -> ReportDocument:
    """Map a presentation payload into the document layout.

    Nothing is recomputed here. Values, charts, insights and derived
    recommendations are copied from the presentation; the builder only adds
    report structure, titles and interpretation text that restates stored
    evidence.
    """

    mappings = _mapping_items(mapping)
    insights = presentation.insights
    risks = _risks(insights)
    opportunities = _opportunities(insights)
    recommendations = _recommendations(presentation.recommendations, findings)
    accent = presentation.kpis[0].accent if presentation.kpis else presentation.sections[0].accent
    period = " · ".join(presentation.scope.date_ranges) or "All stored periods"
    subtitle = f"{presentation.dataset_name} · {domain}"

    return ReportDocument(
        generated_at=generated_at,
        title=report_title,
        subtitle=subtitle,
        domain=domain,
        cover=ReportCover(
            title=report_title,
            subtitle=subtitle,
            dataset_name=presentation.dataset_name,
            domain=domain,
            period=period,
            generated_at=generated_at,
            confidentiality_note=_CONFIDENTIALITY,
            accent=accent,
        ),
        executive_summary=ReportExecutiveSummary(
            narrative=list(presentation.executive.narrative),
            kpi_highlights=list(presentation.executive.highlights),
            positives=[insight.headline for insight in insights if insight.severity == "positive"],
            negatives=[
                insight.headline
                for insight in insights
                if insight.severity in {"negative", "risk", "caution"}
            ],
            observations=[insight.evidence for insight in insights],
            recommendations_summary=[
                f"{item.title} — {item.next_step}" for item in recommendations[:3]
            ],
        ),
        dataset=ReportDataset(
            name=presentation.dataset_name,
            row_count=presentation.scope.row_count,
            column_count=presentation.quality.column_count,
            date_range=period,
            dataset_versions=list(presentation.scope.dataset_versions),
            metric_versions=list(presentation.scope.metric_versions),
            currency=presentation.scope.currency,
            mapping=mappings,
            quality=presentation.quality,
        ),
        kpis=list(presentation.kpis),
        sections=[_section(section) for section in presentation.sections],
        insights=list(insights),
        risks=risks,
        opportunities=opportunities,
        recommendations=recommendations,
        conclusion=_conclusion(presentation, risks),
        appendix=ReportAppendix(
            metric_definitions=list(_METRIC_DEFINITIONS),
            methodology=list(presentation.method.notes),
            assumptions=list(presentation.method.assumptions),
            limitations=list(limitations or []),
            excluded_charts=list(presentation.method.excluded_charts),
            quality=presentation.quality,
            mapping=mappings,
        ),
        provenance=ReportProvenance(
            result_ids=_result_ids(presentation),
            dataset_versions=list(presentation.scope.dataset_versions),
            metric_versions=list(presentation.scope.metric_versions),
            filters=list(presentation.scope.filters),
            currency=presentation.scope.currency,
            scope_note=presentation.scope.note,
            mode=presentation.mode,
        ),
    )


def _section(section) -> ReportSectionContent:
    charts: list[ReportChart] = []
    for chart in section.charts:
        if chart.annotation is not None:
            interpretation = chart.annotation.label
            if chart.annotation.detail:
                interpretation = f"{interpretation} · {chart.annotation.detail}"
        elif chart.type == "box":
            interpretation = (
                "Five-number summary across the full dataset; this chart is not filter-scoped."
            )
        else:
            interpretation = "The table below lists the stored values behind this chart."
        charts.append(ReportChart(chart=chart, interpretation=interpretation))
    return ReportSectionContent(
        key=_SECTION_KEY_MAP.get(section.key, section.key),
        title=section.title,
        subtitle=section.subtitle,
        paragraphs=[section.subtitle] if section.subtitle else [],
        charts=charts,
        interpretation=charts[0].interpretation if charts else None,
    )


def _mapping_items(mapping: dict[str, object] | None) -> list[ReportMapping]:
    if not mapping:
        return []
    items: list[ReportMapping] = []
    for field, value in mapping.items():
        if not isinstance(value, str) or not value.strip():
            continue
        items.append(
            ReportMapping(
                field=_FIELD_LABELS.get(field, field.replace("_", " ").title()),
                column=value,
            )
        )
    return items


def _risks(insights: list[Insight]) -> list[ReportRisk]:
    risks: list[ReportRisk] = []
    for insight in insights:
        if insight.severity not in {"negative", "risk", "caution"}:
            continue
        risks.append(
            ReportRisk(
                id=insight.id,
                title=insight.headline,
                detail=insight.implication,
                evidence=insight.evidence,
                severity=insight.severity,
            )
        )
    return risks


def _opportunities(insights: list[Insight]) -> list[ReportOpportunity]:
    return [
        ReportOpportunity(
            id=insight.id,
            title=insight.headline,
            detail=insight.implication,
            evidence=insight.evidence,
            severity=insight.severity,
        )
        for insight in insights
        if insight.severity == "positive"
    ]


def _recommendations(
    derived: list[Recommendation],
    findings: RecommendationSet | None,
) -> list[ReportRecommendation]:
    items: list[ReportRecommendation] = [
        ReportRecommendation(
            id=item.id,
            priority=item.priority,
            title=item.title,
            detail=item.detail,
            rationale=item.rationale,
            next_step=item.next_step,
            source="insight_rule",
            accent=item.accent,
        )
        for item in derived
    ]
    if findings is not None and findings.status == "available":
        for index, item in enumerate(findings.items):
            if any(existing.title == item.title for existing in items):
                continue
            priority = {"high": "high", "medium": "medium", "low": "low"}[item.confidence]
            accent = {"high": NEGATIVE, "medium": EMPHASIS, "low": POSITIVE}[priority]
            items.append(
                ReportRecommendation(
                    id=f"analysis-{index + 1}",
                    priority=priority,
                    title=item.title,
                    detail=item.finding.text,
                    rationale=(
                        "Interpretation (hypothesis, not a measured fact): "
                        f"{item.interpretation.text}"
                    ),
                    next_step=item.action.text,
                    source="analysis_run",
                    accent=accent,
                )
            )
    order = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda item: order[item.priority])
    return items[:_MAX_RECOMMENDATIONS]


def _result_ids(presentation: DashboardPresentation) -> list[UUID]:
    ordered: list[UUID] = []
    for result_id in presentation.method.result_ids:
        if result_id not in ordered:
            ordered.append(result_id)
    for insight in presentation.insights:
        for result_id in insight.result_ids:
            if result_id not in ordered:
                ordered.append(result_id)
    return ordered


def _conclusion(presentation: DashboardPresentation, risks: list[ReportRisk]) -> ReportConclusion:
    paragraphs = [
        "The dashboard and this report read the same persisted values; reloading either "
        "view cannot change those figures.",
    ]
    if presentation.executive.headline:
        paragraphs.insert(0, presentation.executive.headline + ".")
    if risks:
        paragraphs.append(
            f"{len(risks)} risk signal{'s' if len(risks) != 1 else ''} should be reviewed "
            "before the next planning cycle."
        )
    paragraphs.append(
        "Every action in this report is advisory and requires human approval before "
        "execution. No financial outcome is promised."
    )
    return ReportConclusion(paragraphs=paragraphs)


__all__ = ["build_report_document"]
