import { apiRequest } from "./client";

export type MetricName = "revenue" | "units_sold" | "order_count" | "average_order_value";

export type DimensionName = "category" | "product" | "region";

export type Granularity = "day" | "week" | "month";

export type MetricUnit = "currency" | "units" | "orders" | "currency_per_order";

export type ReasonCode =
  | "MISSING_FIELDS"
  | "MIXED_CURRENCY"
  | "ZERO_ORDERS"
  | "INVALID_VALUES";

export type MetricFilter = {
  field: DimensionName;
  values: string[];
};

export type RelativeDateRange = {
  kind: "relative";
  unit: "day" | "week" | "month" | "quarter" | "year";
  count: number;
  offset?: number;
};

export type AbsoluteDateRange = {
  kind: "absolute";
  start: string;
  end: string;
};

export type DateRange = RelativeDateRange | AbsoluteDateRange;

export type ComparisonRequest = {
  period_a: DateRange;
  period_b: DateRange;
  allow_overlap?: boolean;
};

export type MetricQueryRequest = {
  metrics: MetricName[];
  group_by?: DimensionName | null;
  granularity?: Granularity | null;
  compare?: ComparisonRequest | null;
  contribution_metric?: MetricName | null;
  returns_policy?: "net" | "exclude";
};

export type MetricResult = {
  metric: MetricName;
  value: number | null;
  unit: MetricUnit;
  available: boolean;
  reason_code: ReasonCode | null;
  reason: string | null;
};

export type MetricWarning = {
  code: string;
  count: number;
  message: string;
};

export type ResolvedRange = {
  kind: "absolute" | "relative" | "full";
  start: string | null;
  end: string | null;
  unit: string | null;
  count: number | null;
  offset: number | null;
};

export type GroupItem = {
  value: string;
  metric_value: number | null;
};

export type MetricGroups = {
  metric: MetricName;
  dimension: DimensionName;
  items: GroupItem[];
  other_group_count: number;
};

export type TimeBucket = {
  start: string;
  end: string;
  value: number | null;
};

export type MetricSeries = {
  metric: MetricName;
  granularity: Granularity;
  buckets: TimeBucket[];
};

export type ComparisonMetric = {
  metric: MetricName;
  unit: MetricUnit;
  period_a: number | null;
  period_b: number | null;
  delta: number | null;
  change_percent: number | null;
  change_reason: string | null;
};

export type ComparisonGroupItem = {
  value: string;
  period_a: number;
  period_b: number;
  delta: number;
  change_percent: number | null;
  change_reason: string | null;
  contribution_percent: number | null;
  status: "existing" | "new" | "vanished";
};

export type ContributionBlock = {
  metric: MetricName;
  dimension: DimensionName;
  period_a_total: number;
  period_b_total: number;
  total_delta: number;
  suppressed: boolean;
  threshold: number;
  items: ComparisonGroupItem[];
  other_group_count: number;
};

export type ComparisonResult = {
  period_a: ResolvedRange;
  period_b: ResolvedRange;
  metrics: ComparisonMetric[];
  contribution: ContributionBlock | null;
};

export type MetricsQueryResponse = {
  result_id: string | null;
  dataset_id: string;
  dataset_version_id: string;
  dataset_version: number;
  version_kind: string;
  row_count: number;
  metric_version: string;
  computed_at: string | null;
  anchor_date: string | null;
  date_range: ResolvedRange | null;
  filters: MetricFilter[];
  returns_policy: "net" | "exclude";
  metrics: MetricResult[];
  groups: MetricGroups[] | null;
  series: MetricSeries[] | null;
  comparison: ComparisonResult | null;
  assumptions: string[];
  warnings: MetricWarning[];
  missing_fields: string[];
};

export function queryMetrics(
  accessToken: string,
  datasetId: string,
  request: MetricQueryRequest,
): Promise<MetricsQueryResponse> {
  return apiRequest<MetricsQueryResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/metrics/query`,
    accessToken,
    { body: JSON.stringify(request), method: "POST" },
  );
}
