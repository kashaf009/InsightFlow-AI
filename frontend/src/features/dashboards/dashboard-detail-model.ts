import type { DashboardDetail, DashboardWidgetView } from "@/lib/api/dashboards";
import type {
  MetricFilter,
  MetricUnit,
  MetricWarning,
  ResolvedRange,
} from "@/lib/api/metrics";

import {
  dimensionLabel,
  formatBucketLabel,
  metricLabel,
  unitLabel,
} from "./dashboard-model";

export type DashboardWarning = MetricWarning & {
  widgets: string[];
};

export type DashboardMetadata = {
  anchorDateText: string;
  assumptions: string[];
  computedAtText: string;
  datasetVersionText: string;
  dateRangeText: string;
  filters: MetricFilter[];
  kpiWidgets: DashboardWidgetView[];
  metricVersionText: string;
  otherWidgets: DashboardWidgetView[];
  returnsPolicyText: string;
  rowCountText: string;
  unavailableCount: number;
  warnings: DashboardWarning[];
};

export function formatDashboardDate(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value.length === 10 ? `${value}T00:00:00Z` : value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
    year: "numeric",
  }).format(date);
}

export function formatDashboardTimestamp(value: string | null): string {
  if (!value) return "—";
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

export function formatDashboardCount(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

export function formatResolvedRange(range: ResolvedRange | null): string {
  if (!range) return "—";
  if (range.kind === "full") return "Full dataset";
  if (range.start && range.end) {
    return `${formatDashboardDate(range.start)} – ${formatDashboardDate(range.end)}`;
  }
  if (range.start) return `From ${formatDashboardDate(range.start)}`;
  if (range.end) return `Through ${formatDashboardDate(range.end)}`;
  return "—";
}

export function describeValues(values: Array<string | number>): string {
  const unique = Array.from(new Set(values.filter((value) => value !== "")));
  if (unique.length === 0) return "—";
  if (unique.length === 1) return String(unique[0]);
  return `Mixed (${unique.map(String).join(", ")})`;
}

export function mergeFilters(filters: MetricFilter[][]): MetricFilter[] {
  const order: string[] = [];
  const values = new Map<string, string[]>();

  for (const group of filters) {
    for (const filter of group) {
      if (!values.has(filter.field)) {
        order.push(filter.field);
        values.set(filter.field, []);
      }
      const existing = values.get(filter.field) ?? [];
      for (const value of filter.values) {
        if (!existing.includes(value)) existing.push(value);
      }
      values.set(filter.field, existing);
    }
  }

  return order.map((field) => ({
    field: field as MetricFilter["field"],
    values: values.get(field) ?? [],
  }));
}

export function collectWarnings(widgets: DashboardWidgetView[]): DashboardWarning[] {
  const collected = new Map<string, DashboardWarning>();

  for (const widget of widgets) {
    for (const warning of widget.warnings) {
      const key = `${warning.code}::${warning.message}`;
      const existing = collected.get(key);
      if (existing) {
        existing.count += warning.count;
        if (!existing.widgets.includes(widget.title)) existing.widgets.push(widget.title);
      } else {
        collected.set(key, {
          ...warning,
          widgets: [widget.title],
        });
      }
    }
  }

  return Array.from(collected.values());
}

export function collectAssumptions(widgets: DashboardWidgetView[]): string[] {
  const assumptions: string[] = [];
  for (const widget of widgets) {
    for (const assumption of widget.assumptions) {
      if (!assumptions.includes(assumption)) assumptions.push(assumption);
    }
  }
  return assumptions;
}

export function summarizeDashboard(detail: DashboardDetail): DashboardMetadata {
  const widgets = detail.widgets;
  const versions = widgets
    .map((widget) => widget.dataset_version)
    .filter((value): value is number => value !== null);
  const metricVersions = widgets
    .map((widget) => widget.metric_version)
    .filter((value): value is string => value !== null);
  const anchors = widgets
    .map((widget) => widget.anchor_date)
    .filter((value): value is string => value !== null);
  const ranges = widgets
    .map((widget) => widget.date_range)
    .filter((value): value is ResolvedRange => value !== null)
    .map((value) => formatResolvedRange(value));
  const rowCounts = widgets
    .map((widget) => widget.row_count)
    .filter((value, index, list) => list.indexOf(value) === index);
  const returnPolicies = widgets
    .map((widget) => widget.returns_policy)
    .filter((value, index, list) => list.indexOf(value) === index);
  const computed = widgets
    .map((widget) => widget.computed_at)
    .filter((value): value is string => value !== null);

  return {
    anchorDateText: describeValues(anchors.map(formatDashboardDate)),
    assumptions: collectAssumptions(widgets),
    computedAtText:
      computed.length === 0
        ? "—"
        : describeValues(computed.map((value) => formatDashboardTimestamp(value))),
    datasetVersionText: describeValues(versions.map((value) => `v${value}`)),
    dateRangeText: describeValues(ranges),
    filters: mergeFilters(widgets.map((widget) => widget.filters)),
    kpiWidgets: widgets.filter((widget) => widget.widget_type === "kpi"),
    metricVersionText: describeValues(metricVersions),
    otherWidgets: widgets.filter((widget) => widget.widget_type !== "kpi"),
    returnsPolicyText: describeValues(
      returnPolicies.map((value) =>
        value === "net" ? "Net of returns" : "Returns excluded",
      ),
    ),
    rowCountText: describeValues(rowCounts.map(formatDashboardCount)),
    unavailableCount: widgets.filter((widget) => !widget.available).length,
    warnings: collectWarnings(widgets),
  };
}

export function filterSummary(filter: MetricFilter): string {
  return `${dimensionLabel(filter.field)}: ${filter.values.join(", ")}`;
}

export function widgetUnitText(widget: DashboardWidgetView): string {
  return `${metricLabel(widget.metric)} · ${unitLabel(widget.unit)}`;
}

export function seriesChartData(widget: DashboardWidgetView): Array<{
  label: string;
  tick: string;
  value: number | null;
}> {
  return (widget.series?.buckets ?? []).map((bucket) => ({
    label: formatBucketLabel(bucket.start),
    tick: formatBucketLabel(bucket.start),
    value: bucket.value,
  }));
}

export function barChartData(widget: DashboardWidgetView): Array<{
  label: string;
  tick: string;
  value: number;
}> {
  return (widget.groups?.items ?? [])
    .filter((item) => item.metric_value !== null)
    .map((item) => ({
      label: item.value === "__other__" ? "Other groups" : item.value,
      tick: item.value === "__other__" ? "Other groups" : item.value,
      value: item.metric_value as number,
    }));
}

export function formatCompactValue(value: number, unit: MetricUnit): string {
  const isCurrency = unit === "currency" || unit === "currency_per_order";
  return new Intl.NumberFormat("en-US", {
    currency: isCurrency ? "USD" : undefined,
    maximumFractionDigits: 1,
    notation: "compact",
    style: isCurrency ? "currency" : "decimal",
  }).format(value);
}
