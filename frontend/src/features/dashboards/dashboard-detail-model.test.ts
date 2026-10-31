import { describe, expect, it } from "vitest";

import type { DashboardDetail, DashboardWidgetView } from "@/lib/api/dashboards";

import {
  barChartData,
  collectAssumptions,
  collectWarnings,
  describeValues,
  filterSummary,
  formatCompactValue,
  formatDashboardDate,
  formatResolvedRange,
  mergeFilters,
  seriesChartData,
  summarizeDashboard,
} from "./dashboard-detail-model";

const widget: DashboardWidgetView = {
  anchor_date: "2026-03-31",
  assumptions: ["Returns are net-included."],
  available: true,
  comparison: null,
  computed_at: "2026-10-31T10:00:00Z",
  dataset_version: 2,
  dataset_version_id: "version-1",
  date_range: {
    count: 1,
    end: "2026-03-31",
    kind: "relative",
    offset: 0,
    start: "2026-03-01",
    unit: "month",
  },
  filters: [{ field: "region", values: ["North"] }],
  groups: {
    dimension: "category",
    items: [
      { metric_value: 600, value: "Home" },
      { metric_value: null, value: "Garden" },
      { metric_value: 265.5, value: "__other__" },
    ],
    metric: "revenue",
    other_group_count: 2,
  },
  has_comparison: false,
  has_groups: true,
  has_series: true,
  metric: "revenue",
  metric_version: "1.0",
  metrics: [
    {
      available: true,
      metric: "revenue",
      reason: null,
      reason_code: null,
      unit: "currency",
      value: 865.5,
    },
  ],
  reason: null,
  reason_code: null,
  result_id: "result-1",
  returns_policy: "net",
  row_count: 1200,
  series: {
    buckets: [
      { end: "2026-01-31", start: "2026-01-01", value: 400 },
      { end: "2026-02-28", start: "2026-02-01", value: null },
      { end: "2026-03-31", start: "2026-03-01", value: 465.5 },
    ],
    granularity: "month",
    metric: "revenue",
  },
  table_source: null,
  title: "Revenue",
  unit: "currency",
  version_kind: "raw",
  warnings: [
    { code: "NEGATIVE_VALUES", count: 2, message: "2 negative values were kept." },
  ],
  widget_id: "revenue-kpi",
  widget_type: "kpi",
};

const detail: DashboardDetail = {
  created_at: "2026-10-31T09:00:00Z",
  dataset_id: "dataset-1",
  dataset_name: "Sales data",
  id: "dashboard-1",
  project_id: "project-1",
  spec: { spec_version: 1, widgets: [] },
  title: "Executive revenue",
  updated_at: "2026-10-31T10:15:00Z",
  widgets: [widget],
};

describe("dashboard detail model", () => {
  it("formats stored dates, ranges, and compact values deterministically", () => {
    expect(formatDashboardDate("2026-03-31")).toBe("Mar 31, 2026");
    expect(formatDashboardDate(null)).toBe("—");
    expect(
      formatResolvedRange({
        count: 1,
        end: "2026-03-31",
        kind: "relative",
        offset: 0,
        start: "2026-03-01",
        unit: "month",
      }),
    ).toBe("Mar 1, 2026 – Mar 31, 2026");
    expect(
      formatResolvedRange({
        count: null,
        end: null,
        kind: "full",
        offset: null,
        start: null,
        unit: null,
      }),
    ).toBe("Full dataset");
    expect(formatCompactValue(1200000, "currency")).toBe("$1.2M");
    expect(formatCompactValue(1234, "units")).toBe("1.2K");
  });

  it("describes single and mixed metadata without inventing a value", () => {
    expect(describeValues(["v2", "v2"])).toBe("v2");
    expect(describeValues(["v1", "v2"])).toBe("Mixed (v1, v2)");
    expect(describeValues([])).toBe("—");
  });

  it("merges filters by dimension and preserves first-seen order", () => {
    expect(
      mergeFilters([
        [{ field: "region", values: ["North"] }],
        [
          { field: "category", values: ["Home"] },
          { field: "region", values: ["South", "North"] },
        ],
      ]),
    ).toEqual([
      { field: "region", values: ["North", "South"] },
      { field: "category", values: ["Home"] },
    ]);
    expect(filterSummary({ field: "region", values: ["North", "South"] })).toBe(
      "Region: North, South",
    );
  });

  it("deduplicates warnings and assumptions while naming their widgets", () => {
    const second = {
      ...widget,
      title: "Revenue trend",
      warnings: [
        { code: "NEGATIVE_VALUES", count: 3, message: "2 negative values were kept." },
      ],
    };
    expect(collectWarnings([widget, second])).toEqual([
      {
        code: "NEGATIVE_VALUES",
        count: 5,
        message: "2 negative values were kept.",
        widgets: ["Revenue", "Revenue trend"],
      },
    ]);
    expect(collectAssumptions([widget, second])).toEqual(["Returns are net-included."]);
  });

  it("summarizes the header, KPI split, and unavailable count from stored fields", () => {
    const unavailable = {
      ...widget,
      available: false,
      reason: "The quantity column is not mapped.",
      reason_code: "MISSING_FIELDS" as const,
      title: "Units",
      widget_id: "units-kpi",
    };

    const metadata = summarizeDashboard({ ...detail, widgets: [widget, unavailable] });

    expect(metadata.datasetVersionText).toBe("v2");
    expect(metadata.metricVersionText).toBe("1.0");
    expect(metadata.anchorDateText).toBe("Mar 31, 2026");
    expect(metadata.dateRangeText).toBe("Mar 1, 2026 – Mar 31, 2026");
    expect(metadata.returnsPolicyText).toBe("Net of returns");
    expect(metadata.rowCountText).toBe("1,200");
    expect(metadata.kpiWidgets.map((item) => item.widget_id)).toEqual([
      "revenue-kpi",
      "units-kpi",
    ]);
    expect(metadata.otherWidgets).toEqual([]);
    expect(metadata.unavailableCount).toBe(1);
    expect(metadata.warnings).toHaveLength(1);
  });

  it("maps only stored chart points and drops null bars", () => {
    expect(seriesChartData(widget)).toEqual([
      { label: "Jan 1, 2026", tick: "Jan 1, 2026", value: 400 },
      { label: "Feb 1, 2026", tick: "Feb 1, 2026", value: null },
      { label: "Mar 1, 2026", tick: "Mar 1, 2026", value: 465.5 },
    ]);
    expect(barChartData(widget)).toEqual([
      { label: "Home", tick: "Home", value: 600 },
      { label: "Other groups", tick: "Other groups", value: 265.5 },
    ]);
  });
});
