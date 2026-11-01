import type { DashboardSummary } from "@/lib/api/dashboards";
import type { Report, ReportKpi } from "@/lib/api/reports";

import {
  formatMetricValue,
  metricLabel,
  unitLabel,
} from "@/features/dashboards/dashboard-model";

export type ReportKpiCard = {
  metric: string;
  title: string;
  unit: string;
  valueText: string;
  available: boolean;
  reasonCode: string | null;
  reason: string | null;
};

export type ReportSummary = {
  datasetVersionText: string;
  metricVersionText: string;
  generatedAtText: string;
  kpiCards: ReportKpiCard[];
  availableKpiCount: number;
  unavailableKpiCount: number;
  qualityStatusText: string;
  warningCount: number;
  anomalyCount: number;
  assumptionCount: number;
  hasStoredNotes: boolean;
};

export function formatReportTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}

export function formatVersionList(values: Array<string | number>, prefix = "v"): string {
  if (values.length === 0) return "Not stored";
  const labels = values.map((value) => `${prefix}${value}`);
  if (labels.length === 1) return labels[0];
  return `Mixed (${labels.join(", ")})`;
}

export function formatKpiValue(kpi: ReportKpi): string {
  if (!kpi.available || kpi.value === null) return "Unavailable";
  return formatMetricValue(kpi.value, kpi.unit);
}

export function kpiCard(kpi: ReportKpi): ReportKpiCard {
  return {
    metric: metricLabel(kpi.metric),
    title: kpi.title,
    unit: unitLabel(kpi.unit),
    valueText: formatKpiValue(kpi),
    available: kpi.available,
    reasonCode: kpi.reason_code,
    reason: kpi.reason,
  };
}

export function selectDashboardId(
  dashboards: DashboardSummary[],
  requestedId?: string | null,
): string | null {
  if (requestedId && dashboards.some((dashboard) => dashboard.id === requestedId)) {
    return requestedId;
  }
  return dashboards[0]?.id ?? null;
}

export function summarizeReport(report: Report): ReportSummary {
  const kpiCards = report.kpis.map(kpiCard);
  const availableKpiCount = kpiCards.filter((card) => card.available).length;
  const notes = report.quality_notes;

  return {
    datasetVersionText: formatVersionList(report.dataset_versions),
    metricVersionText: formatVersionList(report.metric_versions),
    generatedAtText: formatReportTimestamp(report.report_generated_at),
    kpiCards,
    availableKpiCount,
    unavailableKpiCount: kpiCards.length - availableKpiCount,
    qualityStatusText:
      notes.status === "available"
        ? "Stored quality profile"
        : "Quality profile unavailable",
    warningCount: notes.warnings.length,
    anomalyCount: notes.anomalies.length,
    assumptionCount: notes.assumptions.length,
    hasStoredNotes:
      notes.warnings.length > 0 ||
      notes.anomalies.length > 0 ||
      notes.assumptions.length > 0,
  };
}
