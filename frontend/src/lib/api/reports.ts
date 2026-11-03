import { apiRequest } from "./client";
import type { RecommendationSet } from "./analyses";
import type { MetricUnit, MetricWarning } from "./metrics";

export type ReportKpi = {
  metric: "revenue" | "units_sold" | "order_count" | "average_order_value";
  unit: MetricUnit;
  title: string;
  value: number | null;
  available: boolean;
  reason_code: string | null;
  reason: string | null;
};

export type ReportQualityNotes = {
  status: "available" | "unavailable";
  reason: string | null;
  row_count: number | null;
  column_count: number | null;
  missing_value_count: number | null;
  missing_value_percent: number | null;
  duplicate_row_count: number | null;
  anomalies: Array<{
    column: string | null;
    kind: string;
    count: number;
    message: string;
  }>;
  warnings: MetricWarning[];
  assumptions: string[];
};

export type ReportFindings = {
  status: "available" | "unavailable";
  analysis_id: string | null;
  analysis_request: string | null;
  analysis_finished_at: string | null;
  recommendations: RecommendationSet;
};

export type Report = {
  report_version: string;
  report_generated_at: string;
  project_id: string;
  dashboard_id: string;
  dataset_id: string;
  dataset_name: string;
  dashboard_title: string;
  dataset_versions: number[];
  metric_versions: string[];
  kpis: ReportKpi[];
  quality_notes: ReportQualityNotes;
  findings: ReportFindings;
  limitations: string[];
};

export function getReport(accessToken: string, dashboardId: string): Promise<Report> {
  return apiRequest<Report>(
    `/dashboards/${encodeURIComponent(dashboardId)}/report`,
    accessToken,
  );
}
