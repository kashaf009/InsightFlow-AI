"""Deterministic, formula-safe export builders.

CSV exports are produced from an immutable Parquet artifact. HTML exports are
produced from the persisted-data report contract. Neither builder computes a
metric; both serialize values that were already persisted by the analytics
services.
"""

from __future__ import annotations

import base64
import csv
import html
import json
import math
import re
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO, StringIO
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ..config.settings import Settings
from ..core.errors import ExportTooLargeError, ExportUnavailableError
from ..schemas.reports import Report

_FORMULA_PREFIXES = ("=", "+", "-", "@")
_FILENAME_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_DASHES = re.compile(r"-{2,}")
_CSV_BATCH_SIZE = 5_000


def _formula_safe(text: str) -> str:
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _cell_text(value: Any) -> str:
    """Serialize one Arrow value deterministically and escape formula prefixes."""

    if value is None:
        return ""
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, datetime):
        text = value.isoformat(sep=" ")
    elif isinstance(value, (date, time)):
        text = value.isoformat()
    elif isinstance(value, float):
        if math.isnan(value):
            text = "nan"
        elif math.isinf(value):
            text = "inf" if value > 0 else "-inf"
        else:
            text = repr(value)
    elif isinstance(value, Decimal):
        text = str(value)
    elif isinstance(value, bytes):
        text = base64.b64encode(value).decode("ascii")
    elif isinstance(value, (dict, list, tuple)):
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    else:
        text = str(value)
    return _formula_safe(text)


def build_csv_export(parquet_bytes: bytes, settings: Settings) -> bytes:
    """Serialize one immutable Parquet artifact to RFC 4180 CSV bytes."""

    try:
        parquet_file = pq.ParquetFile(BytesIO(parquet_bytes))
        row_count = int(parquet_file.metadata.num_rows)
        if row_count > settings.export_max_rows:
            raise ExportTooLargeError()
        columns = list(parquet_file.schema_arrow.names)
        if not columns:
            raise ExportUnavailableError()

        buffer = StringIO(newline="")
        writer = csv.writer(buffer, lineterminator="\r\n")
        writer.writerow([_formula_safe(column) for column in columns])

        for batch in parquet_file.iter_batches(batch_size=_CSV_BATCH_SIZE):
            column_values = [column.to_pylist() for column in batch.columns]
            for index in range(batch.num_rows):
                writer.writerow([_cell_text(values[index]) for values in column_values])
            if buffer.tell() > settings.export_max_bytes:
                raise ExportTooLargeError()

        content = buffer.getvalue().encode("utf-8")
    except (ExportTooLargeError, ExportUnavailableError):
        raise
    except (pa.ArrowException, OSError, TypeError, ValueError) as exc:
        raise ExportUnavailableError() from exc

    if len(content) > settings.export_max_bytes:
        raise ExportTooLargeError()
    return content


def _format_number(value: float | int | None) -> str:
    if value is None:
        return "Unavailable"
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return "Unavailable"
        return str(value)
    return str(value)


def _text(value: object) -> str:
    return html.escape(str(value), quote=True)


def _list_items(items: list[str], empty_message: str) -> str:
    if not items:
        return f'<p class="muted">{_text(empty_message)}</p>'
    rendered = "".join(f"<li>{_text(item)}</li>" for item in items)
    return f"<ul>{rendered}</ul>"


def _kpi_rows(report: Report) -> str:
    if not report.kpis:
        return (
            '<p class="muted">This dashboard does not contain KPI widgets, '
            "so no persisted KPI summaries are included.</p>"
        )
    rows: list[str] = []
    for kpi in report.kpis:
        value = (
            _format_number(kpi.value) if kpi.available and kpi.value is not None else "Unavailable"
        )
        status = "Available" if kpi.available else (kpi.reason or "Unavailable")
        rows.append(
            "<tr>"
            f'<th scope="row">{_text(kpi.title)}</th>'
            f"<td>{_text(kpi.metric)}</td>"
            f"<td>{_text(kpi.unit)}</td>"
            f'<td class="numeric">{_text(value)}</td>'
            f"<td>{_text(status)}</td>"
            "</tr>"
        )
    return (
        "<table>"
        "<thead><tr>"
        '<th scope="col">Indicator</th>'
        '<th scope="col">Metric</th>'
        '<th scope="col">Unit</th>'
        '<th scope="col" class="numeric">Persisted value</th>'
        '<th scope="col">Status</th>'
        "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
    )


def _quality_section(report: Report) -> str:
    notes = report.quality_notes
    if notes.status == "available":
        summary = (
            "<dl>"
            f"<div><dt>Rows profiled</dt><dd>{_text(notes.row_count)}</dd></div>"
            f"<div><dt>Columns profiled</dt><dd>{_text(notes.column_count)}</dd></div>"
            f"<div><dt>Missing values</dt><dd>{_text(notes.missing_value_count)}"
            f" ({_text(notes.missing_value_percent)}%)</dd></div>"
            f"<div><dt>Duplicate rows</dt><dd>{_text(notes.duplicate_row_count)}</dd></div>"
            "</dl>"
        )
    else:
        reason = notes.reason or "No stored quality profile was available."
        summary = f'<p class="muted">{_text(reason)}</p>'

    anomalies = [
        f"{anomaly.column + ': ' if anomaly.column else ''}{anomaly.message} ({anomaly.count})"
        for anomaly in notes.anomalies
    ]
    warnings = [
        f"{warning.code}: {warning.message} ({warning.count})" for warning in notes.warnings
    ]
    return (
        f"{summary}"
        "<h3>Profile anomalies</h3>"
        f"{_list_items(anomalies, 'No profile anomalies were stored for this dataset.')}"
        "<h3>Stored metric warnings</h3>"
        f"{_list_items(warnings, 'No metric warnings were stored with these results.')}"
        "<h3>Stored assumptions</h3>"
        f"{_list_items(notes.assumptions, 'No assumptions were stored with these results.')}"
    )


def _findings_section(report: Report) -> str:
    findings = report.findings
    recommendations = findings.recommendations
    if findings.status != "available":
        reason = (
            recommendations.limitations[0]
            if recommendations.limitations
            else "No verified recommendations are available for this report."
        )
        return f'<p><strong>Status:</strong> Unavailable</p><p class="muted">{_text(reason)}</p>'

    finished = (
        findings.analysis_finished_at.isoformat()
        if findings.analysis_finished_at is not None
        else ""
    )
    provenance = (
        "<p><strong>Status:</strong> Available · advisory only · requires human approval</p>"
        f'<p class="muted">From analysis {_text(findings.analysis_id)}'
        f"{' · ' + _text(findings.analysis_request) if findings.analysis_request else ''}"
        f"{' · ' + _text(finished) if finished else ''}"
        "</p>"
    )
    if recommendations.withheld_count:
        withheld_reason = recommendations.limitations[0] if recommendations.limitations else ""
        provenance += (
            f'<p class="muted">{_text(withheld_reason)}'
            f" Withheld: {_text(recommendations.withheld_count)}.</p>"
        )

    blocks: list[str] = []
    for item in recommendations.items:
        evidence = ", ".join(str(reference.result_id) for reference in item.finding.evidence)
        limitations = "".join(f"<li>{_text(value)}</li>" for value in item.limitations)
        blocks.append(
            "<article>"
            f"<h3>{_text(item.title)}</h3>"
            f"<p><strong>Measured finding:</strong> {_text(item.finding.text)}</p>"
            f'<p class="muted">Evidence: {_text(evidence)}</p>'
            f"<p><strong>Interpretation (hypothesis):</strong> "
            f"{_text(item.interpretation.text)}</p>"
            f"<p><strong>Suggested action (advisory only):</strong> "
            f"{_text(item.action.text)}</p>"
            f"<p><strong>Confidence:</strong> {_text(item.confidence)}</p>"
            f"<p><strong>Limitations:</strong></p><ul>{limitations}</ul>"
            "</article>"
        )
    return provenance + "".join(blocks)


def _html_document(report: Report) -> str:
    dataset_versions = (
        ", ".join(f"v{version}" for version in report.dataset_versions)
        if report.dataset_versions
        else "Not stored"
    )
    metric_versions = ", ".join(report.metric_versions) if report.metric_versions else "Not stored"
    findings = _findings_section(report)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="InsightFlow AI">
<title>{_text(report.dashboard_title)} · InsightFlow AI report</title>
<style>
:root {{ color-scheme: light; }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  background: #faf9f3;
  color: #1b1c19;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  line-height: 1.55;
}}
main {{ max-width: 960px; margin: 0 auto; padding: 48px 24px 64px; }}
h1, h2, h3 {{ font-family: Georgia, "Times New Roman", serif; font-weight: 500; line-height: 1.2; }}
h1 {{ margin: 8px 0 12px; font-size: 34px; }}
h2 {{ margin: 36px 0 12px; font-size: 24px; }}
h3 {{ margin: 22px 0 8px; font-size: 16px; }}
p {{ margin: 8px 0; }}
.eyebrow {{
  color: #4f6356;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: .08em;
  text-transform: uppercase;
}}
.meta, .muted {{ color: #717973; font-size: 13px; }}
section {{ border-top: 1px solid #e3e3dd; margin-top: 28px; padding-top: 4px; }}
table {{ width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 13px; }}
th, td {{ border: 1px solid #e3e3dd; padding: 9px 11px; text-align: left; vertical-align: top; }}
thead th {{ background: #f5f4ee; }}
.numeric {{ text-align: right; font-variant-numeric: tabular-nums; }}
dl {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 14px;
  margin: 12px 0;
}}
dt {{
  color: #717973;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: .08em;
  text-transform: uppercase;
}}
dd {{ margin: 2px 0 0; font-size: 18px; font-variant-numeric: tabular-nums; }}
ul {{ margin: 8px 0; padding-left: 22px; }}
li {{ margin: 4px 0; }}
footer {{
  border-top: 1px solid #e3e3dd;
  color: #717973;
  font-size: 12px;
  margin-top: 36px;
  padding-top: 14px;
}}
</style>
</head>
<body>
<main>
<header>
<div class="eyebrow">Dashboard report · v{_text(report.report_version)}</div>
<h1>{_text(report.dashboard_title)}</h1>
<p class="meta">
Dataset: {_text(report.dataset_name)} · Dataset {_text(dataset_versions)} · Metric
{_text(metric_versions)}
</p>
<p class="meta">Compiled {_text(report.report_generated_at.isoformat())}</p>
</header>
<section>
<h2>Key indicators</h2>
{_kpi_rows(report)}
</section>
<section>
<h2>Quality notes</h2>
{_quality_section(report)}
</section>
<section>
<h2>Findings and synthesis</h2>
{findings}
</section>
<section>
<h2>Methodology and limitations</h2>
<p>This report is assembled by FastAPI from persisted dashboard results and the stored
dataset profile. It does not recompute metrics or infer causes. Recommendations come
from the latest completed analysis, are validated against persisted results before
inclusion, and are advisory only.</p>
{_list_items(report.limitations, "No additional limitations were recorded for this report.")}
</section>
<footer>Generated by InsightFlow AI. Values are read from persisted analysis results only.</footer>
</main>
</body>
</html>
"""


def build_html_export(report: Report, settings: Settings) -> bytes:
    """Serialize one persisted-data report to a standalone HTML document."""

    content = _html_document(report).encode("utf-8")
    if len(content) > settings.export_max_bytes:
        raise ExportTooLargeError()
    return content


def _filename_slug(value: str, fallback: str) -> str:
    cleaned = _FILENAME_UNSAFE.sub("-", value.strip())
    cleaned = _DASHES.sub("-", cleaned).strip("-._")
    return cleaned[:80] or fallback


def csv_export_filename(dataset_name: str, version: int) -> str:
    """Derive a safe CSV filename without using the private object key."""

    return f"{_filename_slug(dataset_name, 'dataset')}-v{int(version)}.csv"


def report_export_filename(dashboard_title: str) -> str:
    """Derive a safe HTML filename without using the private object key."""

    return f"{_filename_slug(dashboard_title, 'report')}-report.html"


def export_kind_for_filename(filename: str) -> str | None:
    lowered = filename.lower()
    if lowered.endswith(".csv"):
        return "csv"
    if lowered.endswith(".html"):
        return "report"
    return None


def export_content_type(filename: str) -> str:
    if filename.lower().endswith(".csv"):
        return "text/csv; charset=utf-8"
    if filename.lower().endswith(".html"):
        return "text/html; charset=utf-8"
    return "application/octet-stream"
