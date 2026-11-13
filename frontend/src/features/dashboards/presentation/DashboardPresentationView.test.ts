import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type {
  DashboardDetail,
  DashboardPresentation,
  DashboardWidgetView,
} from "@/lib/api/dashboards";

import { DashboardDetailView } from "../DashboardDetailView";
import { ChartCard } from "./ChartCard";
import { DashboardPresentationView } from "./DashboardPresentationView";
import { formatChartCompact, formatChartValue, formatPercent } from "./format";

const presentation: DashboardPresentation = {
  dataset_name: "Sales data",
  executive: {
    headline: "Home contributes 69.3% of category revenue",
    highlights: ["Revenue: ₹169,200.00 (+18.5%)"],
    narrative: [
      "Revenue is ₹169,200.00 (revenue).",
      "Revenue is concentrated in one value of the mapped dimension.",
    ],
    scope_line: "Sales data · 1,200 rows · No filters · Net of returns",
  },
  generated_at: "2026-04-01T09:30:00Z",
  insights: [
    {
      accent: "#34d399",
      action: "Protect and scale the Home contributor.",
      evidence: "Home added +₹14,300.00 of a +₹14,800.00 total change.",
      explanation: "Home is the largest positive contributor to the period change.",
      headline: "Home accounts for 96.6% of the revenue increase",
      id: "top-contributor",
      impact: 73,
      implication: "The increase is concentrated, so its durability matters.",
      kind: "top_contributor",
      result_ids: ["result-1"],
      severity: "positive",
      widget_ids: ["revenue-kpi"],
    },
    {
      accent: "#fcd34d",
      action: "Check price and product-mix effects before forecasting.",
      evidence: "Revenue +18.5%, units sold -6.0%.",
      explanation: "Value and volume moved in opposite directions in the same periods.",
      headline: "Revenue rose while units sold fell, pointing to price or mix",
      id: "volume-value-divergence",
      impact: 45,
      implication:
        "The change is likely driven by price or product mix rather than volume.",
      kind: "volume_value",
      result_ids: ["result-1"],
      severity: "caution",
      widget_ids: ["revenue-kpi"],
    },
  ],
  kpis: [
    {
      accent: "#38bdf8",
      available: true,
      comparison: {
        change_percent: 18.5,
        delta: 14800,
        direction: "improved",
        label_a: "1 Jan 2026 – 31 Jan 2026",
        label_b: "1 Feb 2026 – 28 Feb 2026",
        period_a: 80000,
        period_b: 94800,
      },
      direction: "improved",
      explanation: "Revenue is 18.5% higher than the previous period.",
      id: "kpi-revenue",
      label: "Revenue",
      metric: "revenue",
      reason: null,
      reason_code: null,
      result_id: "result-1",
      unit: "currency",
      unit_label: "Currency",
      value: 169200,
      value_text: "₹169,200.00",
      widget_ids: ["revenue-kpi"],
    },
    {
      accent: "#c4b5fd",
      available: false,
      comparison: null,
      direction: "unknown",
      explanation: "The quantity column is not mapped.",
      id: "kpi-units_sold",
      label: "Units sold",
      metric: "units_sold",
      reason: "The quantity column is not mapped.",
      reason_code: "MISSING_FIELDS",
      result_id: "result-1",
      unit: "units",
      unit_label: "Units",
      value: null,
      value_text: "Unavailable",
      widget_ids: ["units-kpi"],
    },
  ],
  method: {
    assumptions: ["One currency token was detected: ₹. No conversion is applied."],
    excluded_charts: ["Funnel (no persisted stage data)"],
    notes: ["Charts, KPIs and insights read only persisted analysis results."],
    result_ids: ["result-1"],
  },
  mode: "stored",
  presentation_version: "1.0",
  quality: {
    anomaly_count: 4,
    column_count: 6,
    duplicate_row_count: 3,
    missing_value_percent: 2,
    note: "Metric results are filter-scoped; the distribution chart uses the full dataset.",
    row_count: 1200,
    unavailable_metrics: 1,
    warnings: ["NEGATIVE_VALUES: 2 negative values were kept."],
  },
  recommendations: [
    {
      accent: "#fb7185",
      detail: "This segment is the largest negative contributor to the change.",
      id: "rec-largest-drag",
      next_step: "Left unaddressed, the same drag is likely to repeat.",
      priority: "high",
      rationale: "Garden fell from ₹32,000.00 to ₹20,000.00.",
      title: "Review pricing and availability for Garden",
      widget_ids: ["revenue-kpi"],
    },
  ],
  scope: {
    anchor_date: "2026-03-31",
    computed_at: "2026-03-31T12:00:00Z",
    currency: "₹",
    dataset_name: "Sales data",
    dataset_versions: [1],
    date_ranges: ["1 Jan 2026 – 31 Mar 2026"],
    filters: [{ field: "region", values: ["North"] }],
    metric_versions: ["1.0"],
    mode: "stored",
    note: "Sales data · 1,200 rows · 1 Jan 2026 – 31 Mar 2026 · Filtered · Net of returns",
    returns_policy: "net",
    row_count: 1200,
  },
  sections: [
    {
      accent: "#38bdf8",
      charts: [
        {
          accent: "#38bdf8",
          annotation: {
            detail: "₹94,800.00",
            kind: "peak",
            label: "Peak Feb 2026",
          },
          categories: ["Jan 2026", "Feb 2026", "Mar 2026"],
          distribution: null,
          id: "chart-revenue-trend",
          legend: { items: [], position: "bottom", visible: false },
          orientation: "vertical",
          result_ids: ["result-1"],
          section: "trend",
          series: [
            {
              color: "#38bdf8",
              dash: "solid",
              key: "revenue",
              label: "Revenue",
              values: [80000, 94800, 91200],
            },
          ],
          subtitle: "Monthly revenue · 1 Jan 2026 – 31 Mar 2026",
          table: {
            columns: ["Month", "Revenue"],
            rows: [
              ["Jan 2026", "80,000.00"],
              ["Feb 2026", "94,800.00"],
              ["Mar 2026", "91,200.00"],
            ],
          },
          title: "Revenue trend",
          type: "line",
          unit: "currency",
          value_format: "currency",
          widget_ids: ["revenue-trend"],
          x_axis: { label: "Month", ticks: ["Jan 2026", "Feb 2026", "Mar 2026"] },
          y_axis: { label: "Revenue", ticks: ["₹0", "₹24K", "₹48K", "₹72K", "₹96K"] },
        },
      ],
      key: "trend",
      subtitle: "How the selected metric moved over the persisted period.",
      title: "Trend analysis",
    },
    {
      accent: "#a5b4fc",
      charts: [
        {
          accent: "#a5b4fc",
          annotation: null,
          categories: ["Home", "Garden"],
          distribution: null,
          id: "chart-revenue-category",
          legend: {
            items: [
              { color: "#a5b4fc", key: "home", label: "Home" },
              { color: "#b6c2fd", key: "garden", label: "Garden" },
            ],
            position: "bottom",
            visible: true,
          },
          orientation: "horizontal",
          result_ids: ["result-1"],
          section: "category",
          series: [
            {
              color: "#a5b4fc",
              dash: "solid",
              key: "revenue",
              label: "Revenue",
              values: [62300, 21400],
            },
          ],
          subtitle: "Category ranking · 2 values",
          table: {
            columns: ["Category", "Revenue"],
            rows: [
              ["Home", "62,300.00"],
              ["Garden", "21,400.00"],
            ],
          },
          title: "Revenue by category",
          type: "bar",
          unit: "currency",
          value_format: "currency",
          widget_ids: ["revenue-category"],
          x_axis: { label: "Revenue", ticks: ["₹0", "₹62K"] },
          y_axis: { label: "Category", ticks: ["Home", "Garden"] },
        },
      ],
      key: "category",
      subtitle: "Ranked contribution across the mapped dimension.",
      title: "Category analysis",
    },
  ],
  title: "Sales performance",
};

function renderPresentation(): string {
  return renderToStaticMarkup(
    React.createElement(DashboardPresentationView, { presentation }),
  );
}

describe("DashboardPresentationView", () => {
  it("renders the executive headline, KPI values and deltas from the payload", () => {
    const markup = renderPresentation();

    expect(markup).toContain("Executive summary");
    expect(markup).toContain("Home contributes 69.3% of category revenue");
    expect(markup).toContain("₹169,200.00");
    expect(markup).toContain("+18.5%");
    expect(markup).toContain("vs 1 Jan 2026 – 31 Jan 2026");
    expect(markup).toContain("Revenue is 18.5% higher than the previous period.");
    expect(markup).toContain("Region: North");
    expect(markup).toContain("Net of returns");
  });

  it("uses the persisted currency and never falls back to a dollar sign", () => {
    const markup = renderPresentation();

    expect(markup).toContain("₹");
    expect(markup).not.toContain("$");
  });

  it("shows a stored unavailable reason instead of a fabricated value", () => {
    const markup = renderPresentation();

    expect(markup).toContain("Unavailable");
    expect(markup).toContain("MISSING_FIELDS");
    expect(markup).toContain("The quantity column is not mapped.");
  });

  it("renders evidence-backed insights in order", () => {
    const markup = renderPresentation();
    const first = markup.indexOf("Home accounts for 96.6% of the revenue increase");
    const second = markup.indexOf(
      "Revenue rose while units sold fell, pointing to price or mix",
    );

    expect(first).toBeGreaterThan(-1);
    expect(second).toBeGreaterThan(first);
    expect(markup).toContain("Home added +₹14,300.00 of a +₹14,800.00 total change.");
    expect(markup).toContain("2 of 8");
  });

  it("renders sections in the payload order with a table alternative per chart", () => {
    const markup = renderPresentation();

    expect(markup.indexOf("Trend analysis")).toBeLessThan(
      markup.indexOf("Category analysis"),
    );
    expect(markup).toContain("Revenue trend");
    expect(markup).toContain("Monthly revenue");
    expect(markup).toContain("Peak Feb 2026");
    expect(markup).toContain("Revenue by category");
    expect(markup.match(/View as table/g)).toHaveLength(2);
    expect(markup).toContain("View as table");
  });

  it("renders recommendations, quality and method without promising outcomes", () => {
    const markup = renderPresentation();

    expect(markup).toContain("Recommended actions");
    expect(markup).toContain("Review pricing and availability for Garden");
    expect(markup).toContain("Data quality");
    expect(markup).toContain("2.0%");
    expect(markup).toContain("NEGATIVE_VALUES: 2 negative values were kept.");
    expect(markup).toContain("Method and assumptions");
    expect(markup).toContain("One currency token was detected: ₹.");
    expect(markup).toContain("Funnel (no persisted stage data)");
    expect(markup).toContain("No financial outcome is promised.");
  });

  it("marks the decorative 3D field as aria-hidden", () => {
    const markup = renderPresentation();

    expect(markup).toContain("ws-exec-depth");
    expect(markup).toContain('aria-hidden="true"');
  });
});

describe("ChartCard", () => {
  const chart = presentation.sections[0].charts[0];

  it("switches between chart and the stored table alternative", () => {
    const markup = renderToStaticMarkup(
      React.createElement(ChartCard, { chart, currency: "₹" }),
    );

    expect(markup).toContain("Revenue trend");
    expect(markup).toContain("View as table");
    expect(markup).not.toContain("Chart view");
    expect(markup).toContain("PNG");
    expect(markup).toContain("1 stored result");
    expect(markup).toContain("--chart-accent:#38bdf8");
  });
});

describe("chart formatting", () => {
  it("formats currency, negatives and compact ticks from the scope token", () => {
    expect(formatChartValue(169200, "currency", "₹")).toBe("₹169,200.00");
    expect(formatChartValue(-1234.5, "currency", "₹")).toBe("-₹1,234.50");
    expect(formatChartValue(1250, "units", null)).toBe("1,250");
    expect(formatChartCompact(1250000, "currency", "₹")).toBe("₹1.3M");
    expect(formatChartValue(null, "currency", "₹")).toBe("—");
  });

  it("formats signed percentages with one decimal", () => {
    expect(formatPercent(18.5, { signed: true })).toBe("+18.5%");
    expect(formatPercent(-6, { signed: true })).toBe("-6.0%");
    expect(formatPercent(null)).toBe("—");
  });
});

describe("DashboardDetailView presentation wiring", () => {
  const widget: DashboardWidgetView = {
    anchor_date: "2026-03-31",
    assumptions: ["One currency token was detected: ₹."],
    available: true,
    comparison: null,
    computed_at: "2026-03-31T12:00:00Z",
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
    metrics: null,
    reason: null,
    reason_code: null,
    result_id: "result-1",
    returns_policy: "net",
    row_count: 1200,
    series: null,
    table_source: null,
    title: "Revenue",
    unit: "currency",
    version_kind: "raw",
    warnings: [],
    widget_id: "revenue-kpi",
    widget_type: "kpi",
  };

  const detail: DashboardDetail = {
    created_at: "2026-04-01T09:00:00Z",
    dataset_id: "dataset-1",
    dataset_name: "Sales data",
    id: "dashboard-1",
    presentation,
    project_id: "project-1",
    spec: { spec_version: 1, widgets: [] },
    title: "Sales performance",
    updated_at: "2026-04-01T09:30:00Z",
    widgets: [widget],
  };

  it("renders the presentation body when the payload is present", () => {
    const markup = renderToStaticMarkup(
      React.createElement(DashboardDetailView, { detail }),
    );

    expect(markup).toContain("Executive summary");
    expect(markup).toContain("Home contributes 69.3% of category revenue");
    expect(markup).toContain("Recommended actions");
    expect(markup).not.toContain("Trends and detail");
  });

  it("keeps the legacy widget renderer for dashboards without a presentation", () => {
    const markup = renderToStaticMarkup(
      React.createElement(DashboardDetailView, {
        detail: { ...detail, presentation: null },
      }),
    );

    expect(markup).toContain("Charts and tables are views over persisted analysis");
    expect(markup).toContain("Active filters");
    expect(markup).not.toContain("Executive summary");
  });
});
