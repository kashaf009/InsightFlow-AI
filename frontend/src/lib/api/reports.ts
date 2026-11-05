import { apiBaseUrl, apiRequest } from "./client";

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
  const response = await fetch(
    `${apiBaseUrl}/reports/${encodeURIComponent(reportId)}/pdf`,
    { headers: { Authorization: `Bearer ${accessToken}` } },
  );
  if (!response.ok) {
    throw new Error("The report PDF could not be generated.");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug(title)}.pdf`;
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
