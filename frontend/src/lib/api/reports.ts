import { apiBaseUrl, apiRequest } from "./client";
import type {
  DashboardChartSpec,
  DashboardInsight,
  DashboardKpiCard,
} from "./dashboards";
import type { MetricFilter } from "./metrics";

export type ReportSection = {
  key: string;
  title: string;
  paragraphs: string[];
  bullets: string[];
};

export type ReportKpiItem = {
  metric: string;
  label: string;
  value: number | null;
  unit: string;
  available: boolean;
  reason: string | null;
  delta_percent: number | null;
  direction: "improved" | "declined" | "flat" | "unknown" | null;
  comparison_label: string | null;
  formatted: string | null;
  explanation: string | null;
};

export type ReportQuality = {
  row_count: number;
  column_count: number | null;
  missing_value_percent: number | null;
  duplicate_row_count: number | null;
  anomaly_count: number;
  unavailable_metrics: number;
  warnings: string[];
  note: string;
};

export type ReportMapping = {
  field: string;
  column: string;
};

export type ReportCover = {
  title: string;
  subtitle: string;
  dataset_name: string;
  domain: string;
  period: string;
  generated_at: string;
  prepared_by: string;
  confidentiality_note: string;
  accent: string;
};

export type ReportDataset = {
  name: string;
  row_count: number;
  column_count: number | null;
  date_range: string;
  dataset_versions: number[];
  metric_versions: string[];
  currency: string | null;
  mapping: ReportMapping[];
  quality: ReportQuality;
};

export type ReportExecutiveSummary = {
  narrative: string[];
  kpi_highlights: string[];
  positives: string[];
  negatives: string[];
  observations: string[];
  recommendations_summary: string[];
};

export type ReportChart = {
  chart: DashboardChartSpec;
  interpretation: string;
};

export type ReportSectionContent = {
  key: string;
  title: string;
  subtitle: string;
  paragraphs: string[];
  bullets: string[];
  charts: ReportChart[];
  interpretation: string | null;
};

export type ReportSignal = {
  id: string;
  title: string;
  detail: string;
  evidence: string;
  severity: string;
};

export type ReportConclusion = {
  paragraphs: string[];
};

export type ReportDefinition = {
  term: string;
  definition: string;
};

export type ReportAppendix = {
  metric_definitions: ReportDefinition[];
  methodology: string[];
  assumptions: string[];
  limitations: string[];
  excluded_charts: string[];
  quality: ReportQuality;
  mapping: ReportMapping[];
};

export type ReportProvenance = {
  result_ids: string[];
  dataset_versions: number[];
  metric_versions: string[];
  filters: MetricFilter[];
  currency: string | null;
  scope_note: string;
  mode: "stored" | "live";
};

export type ReportRecommendation = {
  id: string;
  priority: "high" | "medium" | "low";
  title: string;
  detail: string;
  rationale: string;
  next_step: string;
  source: "insight_rule" | "analysis_run";
  accent: string;
};

/**
 * The v2 professional report body. Every figure is copied from the same
 * deterministic presentation the dashboard renders, so the two can never
 * disagree. Older reports have `document: null` and use the legacy sections.
 */
export type ReportDocument = {
  document_version: "2.0";
  generated_at: string;
  title: string;
  subtitle: string;
  domain: string;
  cover: ReportCover;
  executive_summary: ReportExecutiveSummary;
  dataset: ReportDataset;
  kpis: DashboardKpiCard[];
  sections: ReportSectionContent[];
  insights: DashboardInsight[];
  risks: ReportSignal[];
  opportunities: ReportSignal[];
  recommendations: ReportRecommendation[];
  conclusion: ReportConclusion;
  appendix: ReportAppendix;
  provenance: ReportProvenance;
};

export type ReportVisualization = {
  widget_id: string;
  widget_type: string;
  title: string;
  metric: string;
  available: boolean;
};

export type ReportContent = {
  content_version: string;
  title: string;
  generated_at: string;
  project_id: string;
  dataset_id: string;
  dataset_name: string;
  conversation_id: string | null;
  analysis_run_id: string | null;
  dashboard_id: string | null;
  executive_summary: string;
  sections: ReportSection[];
  kpis: ReportKpiItem[];
  visualizations: ReportVisualization[];
  observations: string[];
  recommendations: string[];
  limitations: string[];
  metadata: Record<string, unknown>;
  document: ReportDocument | null;
};

export type ReportSummary = {
  id: string;
  project_id: string;
  dataset_id: string;
  dataset_name: string | null;
  conversation_id: string | null;
  analysis_run_id: string | null;
  dashboard_id: string | null;
  title: string;
  created_at: string;
  updated_at: string;
};

export type ReportListResponse = {
  items: ReportSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type ReportDetail = {
  id: string;
  project_id: string;
  dataset_id: string;
  conversation_id: string | null;
  analysis_run_id: string | null;
  dashboard_id: string | null;
  title: string;
  content: ReportContent;
  created_at: string;
  updated_at: string;
};

export function listProjectReports(
  accessToken: string,
  projectId: string,
  limit = 20,
  offset = 0,
): Promise<ReportListResponse> {
  return apiRequest<ReportListResponse>(
    `/projects/${encodeURIComponent(projectId)}/reports?limit=${limit}&offset=${offset}`,
    accessToken,
  );
}

export function getReport(accessToken: string, reportId: string): Promise<ReportDetail> {
  return apiRequest<ReportDetail>(
    `/reports/${encodeURIComponent(reportId)}`,
    accessToken,
  );
}

export function regenerateReport(
  accessToken: string,
  reportId: string,
): Promise<ReportDetail> {
  return apiRequest<ReportDetail>(
    `/reports/${encodeURIComponent(reportId)}/regenerate`,
    accessToken,
    { method: "POST" },
  );
}

export async function downloadReportPdf(
  accessToken: string,
  reportId: string,
  title: string,
): Promise<void> {
  await downloadReportFile(accessToken, reportId, "pdf", title, "The report PDF");
}

export async function downloadReportXlsx(
  accessToken: string,
  reportId: string,
  title: string,
): Promise<void> {
  await downloadReportFile(accessToken, reportId, "xlsx", title, "The report workbook");
}

async function downloadReportFile(
  accessToken: string,
  reportId: string,
  extension: "pdf" | "xlsx",
  title: string,
  label: string,
): Promise<void> {
  const response = await fetch(
    `${apiBaseUrl}/reports/${encodeURIComponent(reportId)}/${extension}`,
    { headers: { Authorization: `Bearer ${accessToken}` } },
  );
  if (!response.ok) {
    throw new Error(`${label} could not be generated.`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug(title)}.${extension}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function slug(value: string): string {
  return (
    value
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "report"
  );
}
