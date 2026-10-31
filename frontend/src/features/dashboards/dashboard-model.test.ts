import { describe, expect, it } from "vitest";

import type { DashboardDetail } from "@/lib/api/dashboards";
import type { MetricsQueryResponse } from "@/lib/api/metrics";

import {
  MissingWidgetDataError,
  buildWidgetQuery,
  defaultWidgetTitle,
  draftsFromDetail,
  formatMetricValue,
  moveWidget,
  nextWidgetId,
  previewFromQuery,
  specFromDrafts,
  validateBuilderDraft,
  type WidgetDraft,
} from "./dashboard-model";

const response: MetricsQueryResponse = {
  anchor_date: "2026-03-31",
  assumptions: ["Returns are net-included."],
  comparison: {
    contribution: null,
    metrics: [
      {
        change_percent: 16.4,
        change_reason: null,
        delta: 65.5,
        metric: "revenue",
        period_a: 400,
        period_b: 465.5,
        unit: "currency",
      },
    ],
    period_a: {
      count: 1,
      end: "2026-02-28",
      kind: "relative",
      offset: 1,
      start: "2026-02-01",
      unit: "month",
    },
    period_b: {
      count: 1,
      end: "2026-03-31",
      kind: "relative",
      offset: 0,
      start: "2026-03-01",
      unit: "month",
    },
  },
  computed_at: "2026-10-31T10:00:00Z",
  dataset_id: "dataset-1",
  dataset_version: 1,
  dataset_version_id: "version-1",
  date_range: null,
  filters: [],
  groups: [
    {
      dimension: "category",
      items: [
        { metric_value: 600, value: "Home" },
        { metric_value: 265.5, value: "__other__" },
      ],
      metric: "revenue",
      other_group_count: 2,
    },
  ],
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
    {
      available: false,
      metric: "units_sold",
      reason: "The quantity column is not mapped.",
      reason_code: "MISSING_FIELDS",
      unit: "units",
      value: null,
    },
  ],
  missing_fields: [],
  result_id: "result-1",
  returns_policy: "net",
  row_count: 12,
  series: [
    {
      buckets: [
        { end: "2026-01-31", start: "2026-01-01", value: 400 },
        { end: "2026-02-28", start: "2026-02-01", value: 465.5 },
      ],
      granularity: "month",
      metric: "revenue",
    },
    {
      buckets: [],
      granularity: "month",
      metric: "units_sold",
    },
  ],
  version_kind: "raw",
  warnings: [
    { code: "NEGATIVE_VALUES", count: 2, message: "2 negative values were kept." },
  ],
};

const widget: WidgetDraft = {
  id: "revenue-kpi",
  metric: "revenue",
  preview: previewFromQuery(response, { metric: "revenue", type: "kpi" }),
  resultId: "result-1",
  title: "Revenue",
  type: "kpi",
};

describe("dashboard model", () => {
  it("builds one bounded metrics query for each widget type", () => {
    expect(buildWidgetQuery({ metric: "revenue", type: "kpi" })).toEqual({
      metrics: ["revenue"],
    });
    expect(
      buildWidgetQuery({ metric: "revenue", type: "line" }, { granularity: "week" }),
    ).toEqual({ granularity: "week", metrics: ["revenue"] });
    expect(
      buildWidgetQuery({ metric: "revenue", type: "bar" }, { groupBy: "region" }),
    ).toEqual({ group_by: "region", metrics: ["revenue"] });
    expect(
      buildWidgetQuery(
        { metric: "revenue", tableSource: "comparison", type: "table" },
        {
          contribution: true,
          groupBy: "product",
        },
      ),
    ).toEqual({
      compare: {
        period_a: { count: 1, kind: "relative", offset: 1, unit: "month" },
        period_b: { count: 1, kind: "relative", offset: 0, unit: "month" },
      },
      contribution_metric: "revenue",
      group_by: "product",
      metrics: ["revenue"],
    });
  });

  it("selects only the stored data block the widget renders", () => {
    expect(
      previewFromQuery(response, { metric: "revenue", type: "kpi" }).metrics,
    ).toHaveLength(1);
    expect(
      previewFromQuery(response, { metric: "revenue", type: "line" }).series?.buckets,
    ).toHaveLength(2);
    expect(
      previewFromQuery(response, { metric: "revenue", type: "bar" }).groups?.items[0]
        ?.value,
    ).toBe("Home");
    expect(
      previewFromQuery(response, {
        metric: "revenue",
        tableSource: "comparison",
        type: "table",
      }).comparison?.metrics[0]?.change_percent,
    ).toBe(16.4);
  });

  it("keeps stored unavailable reasons instead of inventing a value", () => {
    const preview = previewFromQuery(response, { metric: "units_sold", type: "kpi" });

    expect(preview.available).toBe(false);
    expect(preview.reasonCode).toBe("MISSING_FIELDS");
    expect(preview.reason).toBe("The quantity column is not mapped.");
    expect(formatMetricValue(preview.metrics?.[0]?.value ?? null, preview.unit)).toBe(
      "—",
    );
  });

  it("rejects a widget when its required block is absent", () => {
    expect(() =>
      previewFromQuery(
        { ...response, comparison: null },
        { metric: "revenue", tableSource: "comparison", type: "table" },
      ),
    ).toThrow(MissingWidgetDataError);
  });

  it("creates unique valid widget IDs and stable default titles", () => {
    const selector = { metric: "revenue" as const, type: "bar" as const };
    expect(nextWidgetId([], selector)).toBe("revenue-bar");
    expect(nextWidgetId([{ id: "revenue-bar" }], selector)).toBe("revenue-bar-2");
    expect(defaultWidgetTitle("line", "revenue")).toBe("Revenue over time");
  });

  it("moves widgets with keyboard-equivalent controls and keeps bounds", () => {
    const second: WidgetDraft = { ...widget, id: "orders", title: "Orders" };
    const third: WidgetDraft = { ...widget, id: "aov", title: "Average order value" };
    const widgets = [widget, second, third];

    expect(moveWidget(widgets, 0, 1).map((item) => item.id)).toEqual([
      "orders",
      "revenue-kpi",
      "aov",
    ]);
    expect(moveWidget(widgets, 2, 1).map((item) => item.id)).toEqual([
      "revenue-kpi",
      "orders",
      "aov",
    ]);
    expect(moveWidget(widgets, 0, -1)).toBe(widgets);
  });

  it("validates titles, datasets, widgets, and contribution requirements", () => {
    expect(
      validateBuilderDraft({ datasetId: "", title: " ", widgets: [] }, false, null),
    ).toEqual({
      dataset: "Choose a dataset.",
      title: "Enter a dashboard title.",
      widgets: "Add at least one widget before saving.",
    });
    expect(
      validateBuilderDraft(
        { datasetId: "dataset-1", title: "Sales", widgets: [widget] },
        true,
        null,
      ),
    ).toEqual({ contribution: "Contribution needs a group-by dimension." });
    expect(
      validateBuilderDraft(
        { datasetId: "dataset-1", title: "Sales", widgets: [widget] },
        false,
        null,
      ),
    ).toEqual({});
  });

  it("serializes only the stored spec fields", () => {
    const spec = specFromDrafts([
      widget,
      {
        ...widget,
        id: "category-table",
        metric: "revenue",
        tableSource: "groups",
        title: "  Category detail  ",
        type: "table",
      },
    ]);

    expect(spec).toEqual({
      spec_version: 1,
      widgets: [
        {
          id: "revenue-kpi",
          metric: "revenue",
          result_id: "result-1",
          title: "Revenue",
          type: "kpi",
        },
        {
          id: "category-table",
          metric: "revenue",
          result_id: "result-1",
          table_source: "groups",
          title: "Category detail",
          type: "table",
        },
      ],
    });
  });

  it("restores drafts from a reloaded dashboard without recomputing", () => {
    const detail: DashboardDetail = {
      created_at: "2026-10-31T10:00:00Z",
      dataset_id: "dataset-1",
      dataset_name: "Sales data",
      id: "dashboard-1",
      project_id: "project-1",
      spec: { spec_version: 1, widgets: [] },
      title: "Executive revenue",
      updated_at: "2026-10-31T10:00:00Z",
      widgets: [
        {
          anchor_date: "2026-03-31",
          assumptions: [],
          available: true,
          computed_at: null,
          comparison: null,
          dataset_version: 1,
          dataset_version_id: "version-1",
          date_range: null,
          filters: [],
          groups: null,
          has_comparison: false,
          has_groups: false,
          has_series: false,
          metric: "revenue",
          metric_version: "1.0",
          metrics: response.metrics.slice(0, 1),
          reason: null,
          reason_code: null,
          result_id: "result-1",
          returns_policy: "net",
          row_count: 12,
          series: null,
          table_source: null,
          title: "Revenue",
          unit: "currency",
          version_kind: "raw",
          warnings: [],
          widget_id: "revenue-kpi",
          widget_type: "kpi",
        },
      ],
    };

    const drafts = draftsFromDetail(detail);
    expect(drafts).toHaveLength(1);
    expect(drafts[0]).toMatchObject({
      id: "revenue-kpi",
      resultId: "result-1",
      title: "Revenue",
      type: "kpi",
    });
    expect(drafts[0]?.preview.metrics?.[0]?.value).toBe(865.5);
  });
});
