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

export type DeltaDirection = "improved" | "declined" | "flat" | "unknown";

export type PresentationScope = {
  dataset_name: string;
  row_count: number;
  filters: MetricFilter[];
  returns_policy: "net" | "exclude";
  date_ranges: string[];
  anchor_date: string | null;
  dataset_versions: number[];
  metric_versions: string[];
  computed_at: string | null;
  currency: string | null;
  mode: "stored" | "live";
  note: string;
};

export type DashboardKpiCard = {
  id: string;
  metric: MetricName;
  label: string;
  unit: MetricUnit;
  unit_label: string;
  available: boolean;
  value: number | null;
  value_text: string;
  direction: DeltaDirection;
  comparison: {
    label_a: string;
    label_b: string;
    period_a: number | null;
    period_b: number | null;
    delta: number | null;
    change_percent: number | null;
    direction: DeltaDirection;
  } | null;
  explanation: string;
  reason_code: string | null;
  reason: string | null;
  accent: string;
  result_id: string;
  widget_ids: string[];
};

export type DashboardInsight = {
  id: string;
  kind: string;
  severity: "positive" | "negative" | "caution" | "neutral" | "risk";
  headline: string;
  evidence: string;
  explanation: string;
  implication: string;
  action: string | null;
  accent: string;
  widget_ids: string[];
  result_ids: string[];
  impact: number;
};

export type DashboardChartSeries = {
  key: string;
  label: string;
  color: string;
  values: Array<number | null>;
  dash: "solid" | "dashed" | "dotted";
};

export type DashboardChartSpec = {
  id: string;
  section: "trend" | "category" | "distribution" | "comparative" | "advanced";
  type: "line" | "bar" | "donut" | "comparison" | "waterfall" | "box";
  accent: string;
  title: string;
  subtitle: string;
  unit: MetricUnit;
  value_format: "currency" | "number" | "percent";
  orientation: "horizontal" | "vertical";
  categories: string[];
  series: DashboardChartSeries[];
  legend: {
    visible: boolean;
    position: "bottom" | "right";
    items: Array<{ key: string; label: string; color: string }>;
  };
  x_axis: { label: string; ticks: string[] };
  y_axis: { label: string; ticks: string[] };
  annotation: {
    label: string;
    detail: string | null;
    kind: "peak" | "low" | "delta" | "scope";
  } | null;
  distribution: {
    minimum: number;
    p25: number;
    median: number;
    p75: number;
    maximum: number;
  } | null;
  table: { columns: string[]; rows: string[][] };
  widget_ids: string[];
  result_ids: string[];
};

export type DashboardPresentationSection = {
  key: "trend" | "category" | "distribution" | "comparative" | "advanced";
  title: string;
  subtitle: string;
  accent: string;
  charts: DashboardChartSpec[];
};

export type DashboardRecommendation = {
  id: string;
  priority: "high" | "medium" | "low";
  title: string;
  detail: string;
  rationale: string;
  next_step: string;
  accent: string;
  widget_ids: string[];
};

export type DashboardPresentation = {
  presentation_version: "1.0";
  mode: "stored" | "live";
  generated_at: string;
  title: string;
  dataset_name: string;
  scope: PresentationScope;
  executive: {
    headline: string;
    narrative: string[];
    highlights: string[];
    scope_line: string;
  };
  kpis: DashboardKpiCard[];
  insights: DashboardInsight[];
  sections: DashboardPresentationSection[];
  recommendations: DashboardRecommendation[];
  quality: {
    row_count: number;
    column_count: number | null;
    missing_value_percent: number | null;
    duplicate_row_count: number | null;
    anomaly_count: number;
    unavailable_metrics: number;
    warnings: string[];
    note: string;
  };
  method: {
    assumptions: string[];
    notes: string[];
    result_ids: string[];
    excluded_charts: string[];
  };
};

export type DashboardDetail = {
  id: string;
  project_id: string;
  dataset_id: string;
  dataset_name: string;
  title: string;
  spec: DashboardSpec;
  widgets: DashboardWidgetView[];
  presentation?: DashboardPresentation | null;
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
