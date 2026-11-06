import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { DashboardDetail, DashboardWidgetView } from "@/lib/api/dashboards";

import { DashboardDetailView } from "./DashboardDetailView";

const kpi: DashboardWidgetView = {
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
  groups: null,
  has_comparison: false,
  has_groups: false,
  has_series: false,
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
  result_id: "result-kpi",
  returns_policy: "net",
  row_count: 1200,
  series: null,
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

const line: DashboardWidgetView = {
  ...kpi,
  series: {
    buckets: [
      { end: "2026-01-31", start: "2026-01-01", value: 400 },
      { end: "2026-02-28", start: "2026-02-01", value: 465.5 },
    ],
    granularity: "month",
    metric: "revenue",
  },
  title: "Revenue over time",
  widget_id: "revenue-line",
  widget_type: "line",
};

const table: DashboardWidgetView = {
  ...kpi,
  groups: {
    dimension: "category",
    items: [
      { metric_value: 600, value: "Home" },
      { metric_value: 265.5, value: "__other__" },
    ],
    metric: "revenue",
    other_group_count: 2,
  },
  table_source: "groups",
  title: "Revenue by category",
  widget_id: "revenue-table",
  widget_type: "table",
};

const unavailable: DashboardWidgetView = {
  ...kpi,
  available: false,
  metrics: [
    {
      available: false,
      metric: "units_sold",
      reason: "The quantity column is not mapped.",
      reason_code: "MISSING_FIELDS",
      unit: "units",
      value: null,
    },
  ],
  metric: "units_sold",
  reason: "The quantity column is not mapped.",
  reason_code: "MISSING_FIELDS",
  title: "Units sold",
  unit: "units",
  widget_id: "units-kpi",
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
  widgets: [kpi, line, table, unavailable],
};

function render(
  overrides: Partial<DashboardDetail> = {},
  viewProps: Partial<React.ComponentProps<typeof DashboardDetailView>> = {},
) {
  return renderToStaticMarkup(
    React.createElement(DashboardDetailView, {
      detail: { ...detail, ...overrides },
      ...viewProps,
    }),
  );
}

describe("DashboardDetailView", () => {
  it("renders stored KPI values, units, and the persisted metadata", () => {
    const markup = render();

    expect(markup).toContain("Executive revenue");
    expect(markup).toContain("Stored results");
    expect(markup).toContain("$865.50");
    expect(markup).toContain("Dataset v2");
    expect(markup).toContain("Mar 1, 2026 – Mar 31, 2026");
    expect(markup).toContain("Mar 31, 2026");
    expect(markup).toContain("Net of returns");
    expect(markup).toContain("1,200");
    expect(markup).toContain("Region: North");
    expect(markup).toContain("Returns are net-included.");
    expect(markup).toContain("NEGATIVE_VALUES");
    expect(markup).toContain("Revenue");
  });

  it("shows a stored unavailable reason instead of a fabricated number", () => {
    const markup = render({ widgets: [unavailable] });

    expect(markup).toContain("MISSING_FIELDS");
    expect(markup).toContain("The quantity column is not mapped.");
    expect(markup).toContain("1 unavailable");
    expect(markup).not.toContain("$0.00");
    expect(markup).not.toContain("0 units");
  });

  it("offers a chart view and a table alternative with the same stored values", () => {
    const markup = render({ widgets: [line, table] });

    expect(markup).toContain("Chart view");
    expect(markup).toContain("View as table");
    expect(markup).toContain("Jan 1, 2026");
    expect(markup).toContain("$400");
    expect(markup).toContain("$465.50");
    expect(markup).toContain("Home");
    expect(markup).toContain("$600");
    expect(markup).toContain("2 further groups are stored in the other bucket.");
    expect(markup).toContain("Stored result result-kpi");
  });

  it("links back to the dashboard list and into chat", () => {
    const markup = render();

    expect(markup).toContain('href="/dashboards"');
    expect(markup).toContain('href="/chat"');
    expect(markup).toContain("Continue in chat");
  });

  it("renders an explicit empty state when no widgets are stored", () => {
    const markup = render({ widgets: [] });

    expect(markup).toContain("This dashboard has no widgets");
    expect(markup).toContain("Continue in chat");
    expect(markup).not.toContain("Key indicators");
  });
});

it("renders a regenerate action when provided", () => {
  const markup = render({}, { onRegenerate: () => undefined });

  expect(markup).toContain("Regenerate");
  expect(markup).toContain("refresh");
});

it("shows regenerating state and action errors", () => {
  const loading = render({}, { onRegenerate: () => undefined, isRegenerating: true });
  expect(loading).toContain("Regenerating…");

  const errored = render(
    {},
    {
      actionError: { message: "Could not regenerate.", nextStep: "Try again." },
      onRegenerate: () => undefined,
    },
  );
  expect(errored).toContain("Could not regenerate.");
  expect(errored).toContain("Try again.");
});
