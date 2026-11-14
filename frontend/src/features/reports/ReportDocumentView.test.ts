import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type {
  ReportContent,
  ReportDetail,
  ReportDocument,
  ReportKpiItem,
} from "@/lib/api/reports";

import { ReportDocumentView } from "./ReportDocumentView";
import { ReportView } from "./ReportView";

const document: ReportDocument = {
  appendix: {
    assumptions: ["One currency token was detected: ₹. No conversion is applied."],
    excluded_charts: ["Funnel (no persisted stage data)"],
    limitations: [
      "This report renders persisted analysis results only.",
      "Recommendations are advisory and require human review before any action.",
    ],
    mapping: [
      { column: "order_date", field: "Date" },
      { column: "amount", field: "Revenue" },
    ],
    methodology: ["Charts, KPIs and insights read only persisted analysis results."],
    metric_definitions: [
      {
        definition: "Sum of the persisted revenue values for the selected scope.",
        term: "Revenue",
      },
      {
        definition: "(latest period − previous period) ÷ |previous period| × 100.",
        term: "Change %",
      },
    ],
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
  },
  conclusion: {
    paragraphs: [
      "Revenue is concentrated in one category.",
      "1 risk signal should be reviewed before the next planning cycle.",
      "No financial outcome is promised.",
    ],
  },
  cover: {
    accent: "#38bdf8",
    confidentiality_note:
      "Confidential · prepared for the dashboard owner · not for redistribution.",
    dataset_name: "Sales data",
    domain: "Revenue analysis",
    generated_at: "2026-04-01T09:30:00Z",
    period: "1 Jan 2026 – 31 Mar 2026",
    prepared_by: "InsightFlow AI",
    subtitle: "Sales data · Revenue analysis",
    title: "Sales data analysis report",
  },
  dataset: {
    column_count: 6,
    currency: "₹",
    dataset_versions: [1],
    date_range: "1 Jan 2026 – 31 Mar 2026",
    mapping: [
      { column: "order_date", field: "Date" },
      { column: "amount", field: "Revenue" },
    ],
    metric_versions: ["1.0"],
    name: "Sales data",
    quality: {
      anomaly_count: 4,
      column_count: 6,
      duplicate_row_count: 3,
      missing_value_percent: 2,
      note: "Metric results are filter-scoped.",
      row_count: 1200,
      unavailable_metrics: 1,
      warnings: [],
    },
    row_count: 1200,
  },
  document_version: "2.0",
  domain: "Revenue analysis",
  executive_summary: {
    kpi_highlights: ["Revenue: ₹169,200.00 (+18.5%)"],
    narrative: [
      "Revenue is ₹169,200.00 (revenue).",
      "Revenue is concentrated in one value of the mapped dimension.",
    ],
    negatives: ["Revenue rose while units sold fell"],
    observations: ["Home added +₹14,300.00 of a +₹14,800.00 total change."],
    positives: ["Home accounts for 96.6% of the revenue increase"],
    recommendations_summary: [
      "Review pricing and availability for Garden — Check the segment before the next cycle.",
    ],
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
  opportunities: [
    {
      detail: "The increase is concentrated, so its durability matters.",
      evidence: "Home added +₹14,300.00 of a +₹14,800.00 total change.",
      id: "top-contributor",
      severity: "positive",
      title: "Home accounts for 96.6% of the revenue increase",
    },
  ],
  provenance: {
    currency: "₹",
    dataset_versions: [1],
    filters: [{ field: "region", values: ["North"] }],
    metric_versions: ["1.0"],
    mode: "stored",
    result_ids: ["result-1"],
    scope_note: "Sales data · 1,200 rows · 1 Jan 2026 – 31 Mar 2026 · Filtered",
  },
  recommendations: [
    {
      accent: "#fb7185",
      detail: "This segment is the largest negative contributor to the change.",
      id: "rec-largest-drag",
      next_step: "Review pricing and availability before the next cycle.",
      priority: "high",
      rationale: "Garden fell from ₹32,000.00 to ₹20,000.00.",
      source: "insight_rule",
      title: "Review pricing and availability for Garden",
    },
  ],
  risks: [
    {
      detail: "The change is likely driven by price or product mix rather than volume.",
      evidence: "Revenue +18.5%, units sold -6.0%.",
      id: "volume-value-divergence",
      severity: "caution",
      title: "Revenue rose while units sold fell, pointing to price or mix",
    },
  ],
  sections: [
    {
      bullets: [],
      charts: [
        {
          chart: {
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
            y_axis: {
              label: "Revenue",
              ticks: ["₹0", "₹24K", "₹48K", "₹72K", "₹96K"],
            },
          },
          interpretation: "Peak Feb 2026 · ₹94,800.00",
        },
      ],
      interpretation: "Peak Feb 2026 · ₹94,800.00",
      key: "trend_analysis",
      paragraphs: ["How the selected metric moved over the persisted period."],
      subtitle: "How the selected metric moved over the persisted period.",
      title: "Trend analysis",
    },
    {
      bullets: [],
      charts: [
        {
          chart: {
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
          interpretation: "The table below lists the stored values behind this chart.",
        },
      ],
      interpretation: "The table below lists the stored values behind this chart.",
      key: "category_analysis",
      paragraphs: ["Ranked contribution across the mapped dimension."],
      subtitle: "Ranked contribution across the mapped dimension.",
      title: "Category analysis",
    },
  ],
  subtitle: "Sales data · Revenue analysis",
  title: "Sales data analysis report",
};

const legacyKpis: ReportKpiItem[] = [
  {
    available: true,
    comparison_label: "vs 1 Jan 2026 – 31 Jan 2026",
    delta_percent: 18.5,
    direction: "improved",
    explanation: "Revenue is 18.5% higher than the previous period.",
    formatted: "₹169,200.00",
    label: "Revenue",
    metric: "revenue",
    reason: null,
    unit: "currency",
    value: 169200,
  },
];

const legacyContent: ReportContent = {
  analysis_run_id: null,
  content_version: "1.0",
  conversation_id: null,
  dashboard_id: null,
  dataset_id: "dataset-1",
  dataset_name: "Sales data",
  document: null,
  executive_summary: "Sales data was analyzed successfully.",
  generated_at: "2026-04-01T09:30:00Z",
  kpis: legacyKpis,
  limitations: ["This report renders persisted analysis results only."],
  metadata: {},
  observations: ["Revenue is ₹169,200.00."],
  project_id: "project-1",
  recommendations: ["Review the dashboard for the dimensions that matter most."],
  sections: [
    {
      bullets: ["Revenue is ₹169,200.00."],
      key: "exploratory_analysis",
      paragraphs: ["The analysis was computed from persisted results."],
      title: "Exploratory Data Analysis",
    },
  ],
  title: "Sales data analysis report",
  visualizations: [],
};

const detail: ReportDetail = {
  analysis_run_id: null,
  content: { ...legacyContent, content_version: "2.0", document },
  conversation_id: null,
  created_at: "2026-04-01T09:30:00Z",
  dashboard_id: "dashboard-1",
  dataset_id: "dataset-1",
  id: "report-1",
  project_id: "project-1",
  title: "Sales data analysis report",
  updated_at: "2026-04-01T09:30:00Z",
};

function renderDocument(): string {
  return renderToStaticMarkup(React.createElement(ReportDocumentView, { document }));
}

function renderReport(report: ReportDetail): string {
  return renderToStaticMarkup(
    React.createElement(ReportView, {
      accessToken: "access-token",
      onRegenerated: () => undefined,
      onSessionExpired: () => undefined,
      report,
    }),
  );
}

describe("ReportDocumentView", () => {
  it("renders the cover with provenance metadata and the confidentiality note", () => {
    const markup = renderDocument();

    expect(markup).toContain("Report cover");
    expect(markup).toContain("Document v2.0");
    expect(markup).toContain("Sales data analysis report");
    expect(markup).toContain("Prepared by");
    expect(markup).toContain("InsightFlow AI");
    expect(markup).toContain("1 Jan 2026 – 31 Mar 2026");
    expect(markup).toContain("Revenue analysis");
    expect(markup).toContain("Confidential · prepared for the dashboard owner");
  });

  it("renders the executive summary with improvements and attention items", () => {
    const markup = renderDocument();

    expect(markup).toContain("Executive summary");
    expect(markup).toContain("Revenue is ₹169,200.00 (revenue).");
    expect(markup).toContain("Revenue: ₹169,200.00 (+18.5%)");
    expect(markup).toContain("What improved");
    expect(markup).toContain("Home accounts for 96.6% of the revenue increase");
    expect(markup).toContain("What needs attention");
    expect(markup).toContain("Revenue rose while units sold fell");
  });

  it("renders the dataset overview, mapping and quality signals", () => {
    const markup = renderDocument();

    expect(markup).toContain("Dataset overview");
    expect(markup).toContain("Field mapping");
    expect(markup).toContain("order_date");
    expect(markup).toContain("amount");
    expect(markup).toContain("1,200");
    expect(markup).toContain("NEGATIVE_VALUES: 2 negative values were kept.");
  });

  it("renders persisted KPI values and deltas without inventing a currency", () => {
    const markup = renderDocument();

    expect(markup).toContain("Key indicators");
    expect(markup).toContain("₹169,200.00");
    expect(markup).toContain("+18.5%");
    expect(markup).toContain("vs 1 Jan 2026 – 31 Jan 2026");
    expect(markup).toContain("Unavailable");
    expect(markup).toContain("MISSING_FIELDS");
    expect(markup).not.toContain("$");
  });

  it("renders analysis sections in document order with a reading for each chart", () => {
    const markup = renderDocument();

    expect(markup.indexOf("Trend analysis")).toBeLessThan(
      markup.indexOf("Category analysis"),
    );
    expect(markup).toContain("Revenue trend");
    expect(markup).toContain("Peak Feb 2026 · ₹94,800.00");
    expect(markup).toContain("Revenue by category");
    expect(markup.match(/Reading:/g)).toHaveLength(2);
    expect(markup.match(/View as table/g)).toHaveLength(2);
  });

  it("renders insights, risks, opportunities and prioritised recommendations", () => {
    const markup = renderDocument();

    expect(markup).toContain("Insights");
    expect(markup).toContain("Home added +₹14,300.00 of a +₹14,800.00 total change.");
    expect(markup).toContain("Risks");
    expect(markup).toContain("Opportunities");
    expect(markup).toContain("Review pricing and availability for Garden");
    expect(markup).toContain(
      "Next: Review pricing and availability before the next cycle.",
    );
    expect(markup).toContain("Source: insight rule");
    expect(markup).toContain("No financial outcome is promised.");
  });

  it("renders the conclusion, appendix and provenance", () => {
    const markup = renderDocument();

    expect(markup).toContain("Conclusion");
    expect(markup).toContain("Revenue is concentrated in one category.");
    expect(markup).toContain("Appendix");
    expect(markup).toContain("Metric definitions");
    expect(markup).toContain(
      "Sum of the persisted revenue values for the selected scope.",
    );
    expect(markup).toContain("Funnel (no persisted stage data)");
    expect(markup).toContain("Provenance");
    expect(markup).toContain("Region: North");
    expect(markup).toContain("Stored results");
    expect(markup).toContain("report document v2.0");
  });
});

describe("ReportView document wiring", () => {
  it("renders the v2 document body instead of the legacy sections", () => {
    const markup = renderReport(detail);

    expect(markup).toContain("Report cover");
    expect(markup).toContain("Executive summary");
    expect(markup).toContain("Download Excel");
    expect(markup).toContain("Download PDF");
    expect(markup).not.toContain("Report sections");
  });

  it("keeps the legacy renderer for reports saved before the document existed", () => {
    const markup = renderReport({ ...detail, content: legacyContent });

    expect(markup).toContain("Key indicators");
    expect(markup).toContain("Exploratory Data Analysis");
    expect(markup).toContain("Limitations");
    expect(markup).toContain("18.5%");
    expect(markup).not.toContain("$");
    expect(markup).not.toContain("Report cover");
  });
});
