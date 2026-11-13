"""Deterministic report composition from persisted dashboard results."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..core.errors import (
    AnalysisResultNotFoundError,
    DashboardNotFoundError,
    DashboardSpecInvalidError,
)
from ..db.models import Dashboard, Dataset, Run
from ..db.repositories.analyses import AnalysesRepository
from ..db.repositories.dashboards import DashboardRepository
from ..db.repositories.profiles import ProfileRepository
from ..schemas.analyses import AnalysisEnvelope
from ..schemas.analytics import MetricWarning
from ..schemas.dashboard_presentation import DashboardPresentation, KpiCard
from ..schemas.dashboards import DashboardSpec, DashboardWidgetView
from ..schemas.profiles import DatasetProfile
from ..schemas.recommendations import unavailable_recommendations
from ..schemas.report_document import ReportDocument
from ..schemas.reports import Report, ReportFindings, ReportKpi, ReportQualityNotes
from .dashboard_presentation import build_dashboard_presentation, load_dataset_profile
from .dashboards import resolve_dashboard_widgets, unavailable_dashboard_widgets
from .report_document import build_report_document

_LIMITATIONS = (
    "This report renders persisted analytics results only.",
    "Recommendations are advisory and require human approval before any action.",
)


def _widget_kpi(widget: DashboardWidgetView) -> ReportKpi:
    value = None
    if widget.metrics and widget.available:
        metric = next(
            (item for item in widget.metrics if item.metric == widget.metric and item.available),
            None,
        )
        if metric is not None:
            value = metric.value
    return ReportKpi(
        metric=widget.metric,
        unit=widget.unit,
        title=widget.title,
        value=value,
        available=widget.available,
        reason_code=widget.reason_code,
        reason=widget.reason,
    )


def _presentation_kpi(card: KpiCard) -> ReportKpi:
    return ReportKpi(
        metric=card.metric,
        unit=card.unit,
        title=card.label,
        value=card.value if card.available else None,
        available=card.available,
        reason_code=card.reason_code,
        reason=card.reason,
    )


def _merge_warnings(widgets: list[DashboardWidgetView]) -> list[MetricWarning]:
    merged: dict[str, MetricWarning] = {}
    for widget in widgets:
        for warning in widget.warnings:
            key = f"{warning.code}-{warning.message}"
            existing = merged.get(key)
            if existing is None:
                merged[key] = warning.model_copy()
            else:
                existing.count += warning.count
    return list(merged.values())


def _merge_assumptions(widgets: list[DashboardWidgetView]) -> list[str]:
    assumptions: list[str] = []
    for widget in widgets:
        for assumption in widget.assumptions:
            if assumption not in assumptions:
                assumptions.append(assumption)
    return assumptions


def _unique_versions(widgets: list[DashboardWidgetView]) -> tuple[list[int], list[str]]:
    dataset_versions = sorted(
        {widget.dataset_version for widget in widgets if widget.dataset_version is not None}
    )
    metric_versions = sorted(
        {widget.metric_version for widget in widgets if widget.metric_version is not None}
    )
    return dataset_versions, metric_versions


def _quality_notes(
    *,
    widgets: list[DashboardWidgetView],
    profile: DatasetProfile | None,
) -> ReportQualityNotes:
    warnings = _merge_warnings(widgets)
    assumptions = _merge_assumptions(widgets)
    if profile is None:
        return ReportQualityNotes(
            status="unavailable",
            reason="No stored quality profile was available for this dataset.",
            warnings=warnings,
            assumptions=assumptions,
        )
    return ReportQualityNotes(
        status="available",
        row_count=profile.row_count,
        column_count=profile.column_count,
        missing_value_count=profile.missing_value_count,
        missing_value_percent=profile.missing_value_percent,
        duplicate_row_count=profile.duplicate_row_count,
        anomalies=profile.anomalies,
        warnings=warnings,
        assumptions=assumptions,
    )


def _findings(run: Run | None) -> ReportFindings:
    """Use only the latest completed analysis's already-validated recommendations."""

    if run is None or not isinstance(run.summary_json, dict):
        return ReportFindings(
            status="unavailable",
            recommendations=unavailable_recommendations(),
        )
    try:
        envelope = AnalysisEnvelope.model_validate(run.summary_json)
    except ValidationError:
        envelope = None
    answer = envelope.answer if envelope is not None else None
    if answer is None:
        return ReportFindings(
            status="unavailable",
            recommendations=unavailable_recommendations(),
        )
    return ReportFindings(
        status="available" if answer.recommendations.status == "available" else "unavailable",
        analysis_id=run.id,
        analysis_request=run.request_text,
        analysis_finished_at=run.finished_at or run.created_at,
        recommendations=answer.recommendations,
    )


def build_report(
    *,
    dashboard: Dashboard,
    dataset: Dataset,
    widgets: list[DashboardWidgetView],
    profile: DatasetProfile | None,
    findings: ReportFindings,
    generated_at: datetime,
    presentation: DashboardPresentation | None = None,
    document: ReportDocument | None = None,
) -> Report:
    """Compose one report from persisted widgets and stored quality signals."""

    kpis = (
        [_presentation_kpi(card) for card in presentation.kpis]
        if presentation is not None
        else [_widget_kpi(widget) for widget in widgets if widget.widget_type == "kpi"]
    )
    dataset_versions, metric_versions = _unique_versions(widgets)

    return Report(
        report_generated_at=generated_at,
        project_id=dashboard.project_id,
        dashboard_id=dashboard.id,
        dataset_id=dashboard.dataset_id,
        dataset_name=dataset.name,
        dashboard_title=dashboard.title,
        dataset_versions=dataset_versions,
        metric_versions=metric_versions,
        kpis=kpis,
        quality_notes=_quality_notes(
            widgets=widgets,
            profile=profile,
        ),
        findings=findings,
        limitations=list(_LIMITATIONS),
        document=document,
    )


def build_owned_report(
    session: Session,
    *,
    dashboard_id: UUID,
    owner_id: UUID,
    generated_at: datetime,
) -> Report:
    """Load one owned dashboard and compose its persisted-data report."""

    row = DashboardRepository.get_for_owner(
        session,
        dashboard_id=dashboard_id,
        owner_id=owner_id,
    )
    if row is None:
        raise DashboardNotFoundError()
    dashboard, dataset = row

    try:
        spec = DashboardSpec.model_validate(dashboard.spec_json)
    except ValidationError:
        raise DashboardSpecInvalidError() from None

    try:
        _validation, widgets = resolve_dashboard_widgets(
            session,
            dataset_id=dashboard.dataset_id,
            owner_id=owner_id,
            spec=spec,
        )
    except AnalysisResultNotFoundError:
        widgets = unavailable_dashboard_widgets(spec)

    run = ProfileRepository.get_latest_run(
        session,
        dataset_id=dashboard.dataset_id,
        owner_id=owner_id,
    )
    profile = None
    profile_result_id = None
    if run is not None:
        loaded = load_dataset_profile(
            session,
            dataset_id=dashboard.dataset_id,
            owner_id=owner_id,
            version_id=None,
        )
        if loaded is not None:
            profile, profile_result_id = loaded

    analysis_run = AnalysesRepository.get_latest_succeeded_for_dataset(
        session,
        dataset_id=dashboard.dataset_id,
        owner_id=owner_id,
    )
    findings = _findings(analysis_run)
    presentation = None
    document = None
    if widgets:
        presentation = build_dashboard_presentation(
            widgets,
            title=dashboard.title,
            dataset_name=dataset.name,
            generated_at=generated_at,
            profile=profile,
            profile_result_id=profile_result_id,
        )
        document = build_report_document(
            presentation,
            report_title=f"{dataset.name} analysis report",
            domain="Revenue analysis",
            generated_at=generated_at,
            mapping=dataset.column_mapping,
            findings=findings.recommendations,
            limitations=list(_LIMITATIONS),
        )

    return build_report(
        dashboard=dashboard,
        dataset=dataset,
        widgets=widgets,
        profile=profile,
        findings=findings,
        generated_at=generated_at,
        presentation=presentation,
        document=document,
    )
