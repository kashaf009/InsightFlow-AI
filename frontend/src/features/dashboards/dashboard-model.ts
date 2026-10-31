import type {
  DashboardDetail,
  DashboardSpec,
  DashboardWidgetSpec,
  DashboardWidgetView,
  TableSource,
  WidgetType,
} from "@/lib/api/dashboards";
import type {
  ComparisonRequest,
  ComparisonResult,
  DimensionName,
  Granularity,
  MetricGroups,
  MetricName,
  MetricQueryRequest,
  MetricResult,
  MetricsQueryResponse,
  MetricSeries,
  MetricUnit,
  MetricWarning,
} from "@/lib/api/metrics";

export type WidgetSelector = {
  type: WidgetType;
  metric: MetricName;
  tableSource?: TableSource;
};

export type WidgetPreview = {
  available: boolean;
  reasonCode: string | null;
  reason: string | null;
  unit: MetricUnit;
  metrics: MetricResult[] | null;
  groups: MetricGroups | null;
  series: MetricSeries | null;
  comparison: ComparisonResult | null;
  warnings: MetricWarning[];
  assumptions: string[];
};

export type WidgetDraft = {
  id: string;
  type: WidgetType;
  title: string;
  resultId: string;
  metric: MetricName;
  tableSource?: TableSource;
  preview: WidgetPreview;
};

export type BuilderDraft = {
  title: string;
  datasetId: string;
  widgets: WidgetDraft[];
};

export type BuilderErrors = {
  title?: string;
  dataset?: string;
  widgets?: string;
  contribution?: string;
};

const METRIC_LABELS: Record<MetricName, string> = {
  revenue: "Revenue",
  units_sold: "Units sold",
  order_count: "Orders",
  average_order_value: "Average order value",
};

const DIMENSION_LABELS: Record<DimensionName, string> = {
  category: "Category",
  product: "Product",
  region: "Region",
};

const GRANULARITY_LABELS: Record<Granularity, string> = {
  day: "Day",
  week: "Week",
  month: "Month",
};

const UNIT_LABELS: Record<MetricUnit, string> = {
  currency: "Currency",
  units: "Units",
  orders: "Orders",
  currency_per_order: "Currency per order",
};

const WIDGET_TYPE_LABELS: Record<WidgetType, string> = {
  kpi: "KPI card",
  line: "Line chart",
  bar: "Bar chart",
  table: "Data table",
};

const TABLE_SOURCE_LABELS: Record<TableSource, string> = {
  metrics: "Metric totals",
  groups: "Grouped values",
  series: "Time buckets",
  comparison: "Period comparison",
};

export function metricLabel(metric: MetricName): string {
  return METRIC_LABELS[metric];
}

export function dimensionLabel(dimension: DimensionName): string {
  return DIMENSION_LABELS[dimension];
}

export function granularityLabel(granularity: Granularity): string {
  return GRANULARITY_LABELS[granularity];
}

export function unitLabel(unit: MetricUnit): string {
  return UNIT_LABELS[unit];
}

export function widgetTypeLabel(type: WidgetType): string {
  return WIDGET_TYPE_LABELS[type];
}

export function tableSourceLabel(source: TableSource): string {
  return TABLE_SOURCE_LABELS[source];
}

export function formatMetricValue(value: number | null, unit: MetricUnit): string {
  if (value === null) return "—";
  if (unit === "currency" || unit === "currency_per_order") {
    const hasFraction = Math.abs(value % 1) > 0.0001;
    return new Intl.NumberFormat("en-US", {
      currency: "USD",
      maximumFractionDigits: 2,
      minimumFractionDigits: hasFraction ? 2 : 0,
      style: "currency",
    }).format(value);
  }
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value);
}

export function formatChangePercent(value: number | null): string {
  if (value === null) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 }).format(value)}%`;
}

export function formatBucketLabel(value: string): string {
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
    year: "numeric",
  }).format(new Date(`${value}T00:00:00Z`));
}

export function defaultWidgetTitle(
  type: WidgetType,
  metric: MetricName,
  tableSource?: TableSource,
): string {
  if (type === "kpi") return metricLabel(metric);
  if (type === "line") return `${metricLabel(metric)} over time`;
  if (type === "bar") return `${metricLabel(metric)} by group`;
  return `${metricLabel(metric)} · ${tableSourceLabel(tableSource ?? "metrics")}`;
}

export function defaultComparison(): ComparisonRequest {
  return {
    period_a: { count: 1, kind: "relative", offset: 1, unit: "month" },
    period_b: { count: 1, kind: "relative", offset: 0, unit: "month" },
  };
}

export function buildWidgetQuery(
  selector: WidgetSelector,
  options?: {
    contribution?: boolean;
    groupBy?: DimensionName | null;
    granularity?: Granularity;
  },
): MetricQueryRequest {
  const groupBy = options?.groupBy ?? null;
  const granularity = options?.granularity ?? "month";
  const request: MetricQueryRequest = { metrics: [selector.metric] };

  if (selector.type === "line") {
    request.granularity = granularity;
  }

  if (selector.type === "bar") {
    request.group_by = groupBy ?? "category";
  }

  if (selector.type === "table") {
    const source = selector.tableSource ?? "metrics";
    if (source === "groups") request.group_by = groupBy ?? "category";
    if (source === "series") request.granularity = granularity;
    if (source === "comparison") {
      request.compare = defaultComparison();
      if (groupBy) {
        request.group_by = groupBy;
        if (options?.contribution) {
          request.contribution_metric = selector.metric;
        }
      }
    }
  }

  return request;
}

export class MissingWidgetDataError extends Error {
  constructor(block: string) {
    super(`The query did not return the ${block} needed for this widget.`);
    this.name = "MissingWidgetDataError";
  }
}

export function previewFromQuery(
  response: MetricsQueryResponse,
  selector: WidgetSelector,
): WidgetPreview {
  const metricResult = response.metrics.find((item) => item.metric === selector.metric);
  if (!metricResult) throw new MissingWidgetDataError("metric total");

  const preview: WidgetPreview = {
    available: metricResult.available,
    reasonCode: metricResult.reason_code,
    reason: metricResult.reason,
    unit: metricResult.unit,
    metrics: null,
    groups: null,
    series: null,
    comparison: null,
    warnings: response.warnings,
    assumptions: response.assumptions,
  };

  if (selector.type === "kpi") {
    preview.metrics = [metricResult];
    return preview;
  }

  if (selector.type === "line") {
    const series = response.series?.find((item) => item.metric === selector.metric);
    if (!series) throw new MissingWidgetDataError("time series");
    preview.series = series;
    return preview;
  }

  if (selector.type === "bar") {
    const groups = response.groups?.find((item) => item.metric === selector.metric);
    if (!groups) throw new MissingWidgetDataError("grouped values");
    preview.groups = groups;
    return preview;
  }

  switch (selector.tableSource ?? "metrics") {
    case "metrics":
      preview.metrics = response.metrics;
      return preview;
    case "groups": {
      const groups = response.groups?.find((item) => item.metric === selector.metric);
      if (!groups) throw new MissingWidgetDataError("grouped values");
      preview.groups = groups;
      return preview;
    }
    case "series": {
      const series = response.series?.find((item) => item.metric === selector.metric);
      if (!series) throw new MissingWidgetDataError("time series");
      preview.series = series;
      return preview;
    }
    case "comparison": {
      if (!response.comparison) throw new MissingWidgetDataError("comparison");
      preview.comparison = response.comparison;
      return preview;
    }
    default:
      throw new MissingWidgetDataError("table data");
  }
}

export function previewFromView(view: DashboardWidgetView): WidgetPreview {
  return {
    available: view.available,
    reasonCode: view.reason_code,
    reason: view.reason,
    unit: view.unit,
    metrics: view.metrics,
    groups: view.groups,
    series: view.series,
    comparison: view.comparison,
    warnings: view.warnings,
    assumptions: view.assumptions,
  };
}

export function widgetDraftFromView(view: DashboardWidgetView): WidgetDraft {
  return {
    id: view.widget_id,
    metric: view.metric,
    preview: previewFromView(view),
    resultId: view.result_id,
    tableSource: view.table_source ?? undefined,
    title: view.title,
    type: view.widget_type,
  };
}

export function nextWidgetId(
  existing: Array<{ id: string }>,
  selector: WidgetSelector,
): string {
  const base = `${selector.metric}-${selector.type}${
    selector.type === "table" ? `-${selector.tableSource ?? "metrics"}` : ""
  }`
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .slice(0, 56);
  const ids = new Set(existing.map((widget) => widget.id));
  if (!ids.has(base)) return base;
  let counter = 2;
  while (ids.has(`${base}-${counter}`)) counter += 1;
  return `${base}-${counter}`;
}

export function moveWidget(
  widgets: WidgetDraft[],
  index: number,
  direction: -1 | 1,
): WidgetDraft[] {
  const target = index + direction;
  if (index < 0 || index >= widgets.length || target < 0 || target >= widgets.length) {
    return widgets;
  }
  const next = [...widgets];
  const [moved] = next.splice(index, 1);
  if (!moved) return widgets;
  next.splice(target, 0, moved);
  return next;
}

export function validateBuilderDraft(
  draft: BuilderDraft,
  contribution: boolean,
  groupBy: DimensionName | null,
): BuilderErrors {
  const errors: BuilderErrors = {};
  if (!draft.title.trim()) errors.title = "Enter a dashboard title.";
  if (!draft.datasetId) errors.dataset = "Choose a dataset.";
  if (draft.widgets.length === 0)
    errors.widgets = "Add at least one widget before saving.";
  if (contribution && !groupBy) {
    errors.contribution = "Contribution needs a group-by dimension.";
  }
  return errors;
}

export function specFromDrafts(widgets: WidgetDraft[]): DashboardSpec {
  return {
    spec_version: 1,
    widgets: widgets.map(
      (widget): DashboardWidgetSpec => ({
        id: widget.id,
        metric: widget.metric,
        result_id: widget.resultId,
        title: widget.title.trim(),
        type: widget.type,
        ...(widget.type === "table"
          ? { table_source: widget.tableSource ?? "metrics" }
          : {}),
      }),
    ),
  };
}

export function draftsFromDetail(detail: DashboardDetail): WidgetDraft[] {
  return detail.widgets.map(widgetDraftFromView);
}
