import { apiRequest } from "./client";
import type {
  ComparisonResult,
  DimensionName,
  Granularity,
  MetricFilter,
  MetricGroups,
  MetricName,
  MetricResult,
  MetricSeries,
  MetricUnit,
  MetricWarning,
  ResolvedRange,
} from "./metrics";

export type WidgetType = "kpi" | "line" | "bar" | "table";

export type TableSource = "metrics" | "groups" | "series" | "comparison";

export type DashboardWidgetSpec = {
  id: string;
  type: WidgetType;
  title: string;
  result_id: string;
  metric: MetricName;
  table_source?: TableSource;
};

export type DashboardSpec = {
  spec_version: 1;
  widgets: DashboardWidgetSpec[];
};

export type DashboardSummary = {
  id: string;
  project_id: string;
  dataset_id: string;
  dataset_name: string;
  title: string;
  widget_count: number;
  created_at: string;
  updated_at: string;
};

export type DashboardListResponse = {
  items: DashboardSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type DashboardWidgetView = {
  widget_id: string;
  widget_type: WidgetType;
  title: string;
  result_id: string;
  metric: MetricName;
  unit: MetricUnit;
  available: boolean;
  reason_code: string | null;
  reason: string | null;
  dataset_version_id: string | null;
  dataset_version: number | null;
  metric_version: string | null;
  anchor_date: string | null;
  computed_at: string | null;
  has_groups: boolean;
  has_series: boolean;
  has_comparison: boolean;
  table_source: TableSource | null;
  version_kind: string | null;
  row_count: number;
  date_range: ResolvedRange | null;
  filters: MetricFilter[];
  returns_policy: "net" | "exclude";
  warnings: MetricWarning[];
  assumptions: string[];
  metrics: MetricResult[] | null;
  groups: MetricGroups | null;
  series: MetricSeries | null;
  comparison: ComparisonResult | null;
};

export type DashboardDetail = {
  id: string;
  project_id: string;
  dataset_id: string;
  dataset_name: string;
  title: string;
  spec: DashboardSpec;
  widgets: DashboardWidgetView[];
  created_at: string;
  updated_at: string;
};

export type DashboardCreateRequest = {
  title: string;
  dataset_id: string;
  spec: DashboardSpec;
};

export type DashboardUpdateRequest = {
  title?: string;
  spec?: DashboardSpec;
};

export function listProjectDashboards(
  accessToken: string,
  projectId: string,
  limit = 20,
  offset = 0,
): Promise<DashboardListResponse> {
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  return apiRequest<DashboardListResponse>(
    `/projects/${encodeURIComponent(projectId)}/dashboards?${query.toString()}`,
    accessToken,
  );
}

export function createDashboard(
  accessToken: string,
  projectId: string,
  request: DashboardCreateRequest,
): Promise<DashboardDetail> {
  return apiRequest<DashboardDetail>(
    `/projects/${encodeURIComponent(projectId)}/dashboards`,
    accessToken,
    { body: JSON.stringify(request), method: "POST" },
  );
}

export function getDashboard(
  accessToken: string,
  dashboardId: string,
): Promise<DashboardDetail> {
  return apiRequest<DashboardDetail>(
    `/dashboards/${encodeURIComponent(dashboardId)}`,
    accessToken,
  );
}

export function updateDashboard(
  accessToken: string,
  dashboardId: string,
  request: DashboardUpdateRequest,
): Promise<DashboardDetail> {
  return apiRequest<DashboardDetail>(
    `/dashboards/${encodeURIComponent(dashboardId)}`,
    accessToken,
    { body: JSON.stringify(request), method: "PUT" },
  );
}

export function regenerateDashboard(
  accessToken: string,
  dashboardId: string,
): Promise<DashboardDetail> {
  return apiRequest<DashboardDetail>(
    `/dashboards/${encodeURIComponent(dashboardId)}/regenerate`,
    accessToken,
    {
      method: "POST",
    },
  );
}

export function deleteDashboard(accessToken: string, dashboardId: string): Promise<void> {
  return apiRequest<void>(`/dashboards/${encodeURIComponent(dashboardId)}`, accessToken, {
    method: "DELETE",
  });
}

export const DIMENSIONS: DimensionName[] = ["category", "product", "region"];
export const GRANULARITIES: Granularity[] = ["day", "week", "month"];
export const METRICS: MetricName[] = [
  "revenue",
  "units_sold",
  "order_count",
  "average_order_value",
];
export const WIDGET_TYPES: WidgetType[] = ["kpi", "line", "bar", "table"];
export const TABLE_SOURCES: TableSource[] = ["metrics", "groups", "series", "comparison"];
