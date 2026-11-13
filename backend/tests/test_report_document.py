"""Report document parity, provenance, and v2 PDF layout tests."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from app.schemas.recommendations import RecommendationSet
from app.services.dashboard_presentation import build_dashboard_presentation
from app.services.pdf import build_report_pdf
from app.services.report_content import build_report_content
from app.services.report_document import build_report_document
from tests.test_dashboard_presentation import (
    GENERATED_AT,
    _profile,
    _widgets,
)
from tests.test_reports import recommendation_set

PROJECT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
PROFILE_RESULT = UUID("f9999999-9999-4999-8999-999999999999")


def _presentation():
    return build_dashboard_presentation(
        _widgets(),
        title="Sales performance",
        dataset_name="Sales data",
        generated_at=GENERATED_AT,
        profile=_profile(),
        profile_result_id=PROFILE_RESULT,
    )


def _document(*, with_findings: bool = True):
    findings = (
        RecommendationSet.model_validate(recommendation_set()) if with_findings else None
    )
    return build_report_document(
        _presentation(),
        report_title="Sales data analysis report",
        domain="Revenue analysis",
        generated_at=GENERATED_AT,
        mapping={"revenue": "total_revenue", "category": None, "region": "  "},
        findings=findings,
        limitations=["Recommendations are advisory and require human review."],
    )


def _report_content(*, widget_views: bool = True):
    return build_report_content(
        project_id=PROJECT,
        dataset_id=DATASET,
        dataset_name="Sales data",
        conversation_id=None,
        analysis_run_id=None,
        dashboard_id=None,
        analysis_summary={
            "kind": "tabular",
            "row_count": 1200,
            "column_count": 6,
            "kpis": [
                {
                    "metric": "revenue",
                    "label": "Revenue",
                    "value": 865.5,
                    "unit": "currency",
                    "available": True,
                    "reason": None,
                }
            ],
        },
        profile=_profile().model_dump(mode="json", by_alias=True),
        cleaning=None,
        dashboard_spec=None,
        widget_views=(
            [widget.model_dump(mode="json") for widget in _widgets()]
            if widget_views
            else None
        ),
        generated_at=datetime(2026, 4, 1, 9, 30, tzinfo=UTC),
        profile_result_id=PROFILE_RESULT,
        mapping={"revenue": "total_revenue"},
    )


def test_document_kpis_match_the_dashboard_presentation() -> None:
    presentation = _presentation()
    document = _document()

    assert len(document.kpis) == len(presentation.kpis)
    for card, doc_kpi in zip(presentation.kpis, document.kpis, strict=True):
        assert doc_kpi.metric == card.metric
        assert doc_kpi.value == card.value
        assert doc_kpi.available == card.available
        assert doc_kpi.value_text == card.value_text
        assert doc_kpi.direction == card.direction
        assert doc_kpi.comparison == card.comparison


def test_document_charts_are_the_same_specs_as_the_dashboard() -> None:
    presentation = _presentation()
    document = _document()

    dashboard_charts = [
        chart for section in presentation.sections for chart in section.charts
    ]
    report_charts = [
        entry.chart for section in document.sections for entry in section.charts
    ]
    assert len(report_charts) == len(dashboard_charts)
    assert [chart.id for chart in report_charts] == [
        chart.id for chart in dashboard_charts
    ]
    assert [chart.accent for chart in report_charts] == [
        chart.accent for chart in dashboard_charts
    ]
    assert [chart.model_dump() for chart in report_charts] == [
        chart.model_dump() for chart in dashboard_charts
    ]
    assert all(entry.interpretation for section in document.sections for entry in section.charts)


def test_document_provenance_cites_every_stored_source() -> None:
    presentation = _presentation()
    document = _document()

    assert set(presentation.method.result_ids).issubset(document.provenance.result_ids)
    assert PROFILE_RESULT in document.provenance.result_ids
    assert document.provenance.currency == "₹"
    assert document.provenance.mode == "stored"
    assert document.provenance.dataset_versions == [1]
    assert document.provenance.metric_versions == ["1.0"]
    assert document.provenance.scope_note
    assert document.dataset.row_count == presentation.scope.row_count
    assert document.dataset.currency == "₹"


def test_document_derives_risks_and_opportunities_from_insight_severity() -> None:
    presentation = _presentation()
    document = _document()

    risk_ids = {
        insight.id
        for insight in presentation.insights
        if insight.severity in {"negative", "risk", "caution"}
    }
    opportunity_ids = {
        insight.id
        for insight in presentation.insights
        if insight.severity == "positive"
    }
    assert {risk.id for risk in document.risks} == risk_ids
    assert {item.id for item in document.opportunities} == opportunity_ids
    for risk in document.risks:
        assert risk.evidence
        assert risk.detail


def test_document_merges_and_orders_recommendations() -> None:
    document = _document()

    assert document.recommendations
    sources = {item.source for item in document.recommendations}
    assert "insight_rule" in sources
    assert "analysis_run" in sources
    order = {"high": 0, "medium": 1, "low": 2}
    ranks = [order[item.priority] for item in document.recommendations]
    assert ranks == sorted(ranks)
    analysis_item = next(
        item for item in document.recommendations if item.source == "analysis_run"
    )
    assert "hypothesis" in analysis_item.rationale.lower()
    assert analysis_item.next_step


def test_document_mapping_omits_empty_columns() -> None:
    document = _document()

    assert [item.column for item in document.dataset.mapping] == ["total_revenue"]
    assert document.dataset.mapping[0].field == "Revenue"
    assert document.appendix.mapping == document.dataset.mapping


def test_report_content_without_widgets_keeps_the_legacy_version() -> None:
    content = _report_content(widget_views=False)

    assert content.document is None
    assert content.content_version == "1.0"
    assert content.kpis


def test_report_content_with_widgets_builds_a_document_and_enriched_kpis() -> None:
    content = _report_content()

    assert content.document is not None
    assert content.content_version == "2.0"
    assert content.kpis
    revenue = next(item for item in content.kpis if item.metric == "revenue")
    assert revenue.value == 169200.0
    assert revenue.formatted
    assert revenue.delta_percent is not None
    assert revenue.direction in {"improved", "declined", "flat", "unknown"}
    assert revenue.comparison_label
    assert revenue.explanation


def test_legacy_pdf_still_uses_the_linear_writer() -> None:
    content = _report_content(widget_views=False)

    first = build_report_pdf(content)
    second = build_report_pdf(content)

    assert first.startswith(b"%PDF-1.4")
    assert first == second
    assert b"Sales data analysis report" in first
    assert b"Page 1 of" not in first


def test_v2_pdf_is_layout_stable_and_reads_the_same_values() -> None:
    content = _report_content()
    assert content.document is not None

    first = build_report_pdf(content)
    second = build_report_pdf(content)

    assert first.startswith(b"%PDF-1.4")
    assert first == second
    assert b"Page 1 of" in first
    assert first.count(b"/Type /Page ") >= 4
    assert b"Sales data analysis report" in first
    assert b"INR 169,200.00" in first
    assert b"Page 1 of" in first
    assert b"Confidential" in first
    # The cover's decorative plates must use defined transparency resources.
    assert b"/GS1" in first and b"/GS2" in first and b"/GS3" in first
