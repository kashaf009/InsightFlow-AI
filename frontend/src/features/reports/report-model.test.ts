import { describe, expect, it } from "vitest";

import type { RecommendationSet } from "@/lib/api/analyses";
import type { DashboardSummary } from "@/lib/api/dashboards";
import type { Report, ReportKpi } from "@/lib/api/reports";

import {
  formatReportTimestamp,
  formatVersionList,
  kpiCard,
  selectDashboardId,
  summarizeReport,
  summarizeRecommendations,
} from "./report-model";

const availableRecommendations: RecommendationSet = {
  recommendation_version: 1,
  status: "available",
  items: [
    {
      title: "Review revenue",
      finding: {
        text: "Revenue was 865.50.",
        evidence: [{ result_id: "result-1", metric: "revenue", label: "Revenue" }],
      },
      interpretation: { text: "The result may reflect period variation." },
      action: {
        text: "Review the measured pattern.",
        execution: "advisory_only",
        requires_human_approval: true,
      },
      confidence: "medium",
      limitations: ["The data does not establish a cause."],
    },
  ],
  withheld_count: 0,
  limitations: [],
};

function dashboard(id: string, title: string): DashboardSummary {
  return {
    id,
    project_id: "project-1",
    dataset_id: "dataset-1",
    dataset_name: "Sales data",
    title,
    widget_count: 1,
    created_at: "2026-03-01T10:00:00Z",
    updated_at: "2026-03-02T10:00:00Z",
  };
}

function kpi(overrides: Partial<ReportKpi> = {}): ReportKpi {
  return {
    metric: "revenue",
    unit: "currency",
    title: "Revenue",
    value: 865.5,
    available: true,
    reason_code: null,
    reason: null,
    ...overrides,
  };
}

function report(overrides: Partial<Report> = {}): Report {
  return {
    report_version: "1.0",
    report_generated_at: "2026-03-31T14:45:00Z",
    project_id: "project-1",
    dashboard_id: "dashboard-1",
    dataset_id: "dataset-1",
    dataset_name: "Sales data",
    dashboard_title: "Executive revenue",
    dataset_versions: [1],
    metric_versions: ["1.0"],
    kpis: [kpi()],
    quality_notes: {
      status: "available",
      reason: null,
      row_count: 120,
      column_count: 3,
      missing_value_count: 7,
      missing_value_percent: 5.8,
      duplicate_row_count: 2,
      anomalies: [],
      warnings: [],
      assumptions: ["Returns are net-included."],
    },
    findings: {
      status: "available",
      analysis_id: "analysis-1",
      analysis_request: "What was total revenue?",
      analysis_finished_at: "2026-03-31T14:44:00Z",
      recommendations: availableRecommendations,
    },
    limitations: ["This report renders persisted analytics results only."],
    ...overrides,
  };
}

describe("formatVersionList", () => {
  it("marks missing and mixed versions honestly", () => {
    expect(formatVersionList([])).toBe("Not stored");
    expect(formatVersionList([1])).toBe("v1");
    expect(formatVersionList([1, 2])).toBe("Mixed (v1, v2)");
  });
});

describe("selectDashboardId", () => {
  it("uses the requested dashboard when it is available", () => {
    const dashboards = [dashboard("a", "Alpha"), dashboard("b", "Beta")];
    expect(selectDashboardId(dashboards, "b")).toBe("b");
  });

  it("falls back to the latest dashboard and handles an empty list", () => {
    const dashboards = [dashboard("a", "Alpha"), dashboard("b", "Beta")];
    expect(selectDashboardId(dashboards, "missing")).toBe("a");
    expect(selectDashboardId([], "a")).toBeNull();
  });
});

describe("kpiCard", () => {
  it("formats persisted currency values and unavailable reasons", () => {
    expect(kpiCard(kpi())).toMatchObject({
      metric: "Revenue",
      unit: "Currency",
      valueText: "$865.50",
      available: true,
    });

    expect(
      kpiCard(
        kpi({
          available: false,
          value: null,
          reason_code: "ANALYSIS_RESULT_NOT_FOUND",
          reason: "The saved analysis result is no longer available.",
        }),
      ),
    ).toMatchObject({
      valueText: "Unavailable",
      available: false,
      reason: "The saved analysis result is no longer available.",
    });
  });
});

describe("summarizeReport", () => {
  it("summarizes versions, KPI availability, and stored notes", () => {
    const summary = summarizeReport(
      report({
        dataset_versions: [1, 2],
        metric_versions: ["1.0", "1.1"],
        quality_notes: {
          ...report().quality_notes,
          anomalies: [
            {
              column: "revenue",
              kind: "outlier_values",
              count: 3,
              message: "Three revenue values sit outside the interquartile range.",
            },
          ],
          warnings: [
            {
              code: "MISSING_FIELDS",
              count: 1,
              message: "Some fields were missing.",
            },
          ],
        },
      }),
    );

    expect(summary.datasetVersionText).toBe("Mixed (v1, v2)");
    expect(summary.metricVersionText).toBe("Mixed (v1.0, v1.1)");
    expect(summary.availableKpiCount).toBe(1);
    expect(summary.unavailableKpiCount).toBe(0);
    expect(summary.qualityStatusText).toBe("Stored quality profile");
    expect(summary.anomalyCount).toBe(1);
    expect(summary.warningCount).toBe(1);
    expect(summary.assumptionCount).toBe(1);
    expect(summary.hasStoredNotes).toBe(true);
  });

  it("marks a missing profile without inventing quality figures", () => {
    const summary = summarizeReport(
      report({
        kpis: [kpi({ available: false, value: null, reason: "No result." })],
        quality_notes: {
          status: "unavailable",
          reason: "No stored quality profile was available for this dataset.",
          row_count: null,
          column_count: null,
          missing_value_count: null,
          missing_value_percent: null,
          duplicate_row_count: null,
          anomalies: [],
          warnings: [],
          assumptions: [],
        },
      }),
    );

    expect(summary.qualityStatusText).toBe("Quality profile unavailable");
    expect(summary.availableKpiCount).toBe(0);
    expect(summary.unavailableKpiCount).toBe(1);
    expect(summary.hasStoredNotes).toBe(false);
  });
});

describe("summarizeRecommendations", () => {
  it("summarizes verified recommendations with analysis provenance", () => {
    const summary = summarizeRecommendations(report());

    expect(summary.statusText).toBe("Verified recommendations");
    expect(summary.analysisId).toBe("analysis-1");
    expect(summary.analysisRequest).toBe("What was total revenue?");
    expect(summary.items).toHaveLength(1);
    expect(summary.finishedAtText).toContain("2026");
  });

  it("preserves an unavailable recommendation explanation", () => {
    const summary = summarizeRecommendations(
      report({
        findings: {
          status: "unavailable",
          analysis_id: null,
          analysis_request: null,
          analysis_finished_at: null,
          recommendations: {
            recommendation_version: 1,
            status: "unavailable",
            items: [],
            withheld_count: 0,
            limitations: ["No completed analysis is available."],
          },
        },
      }),
    );

    expect(summary.statusText).toBe("Recommendations unavailable");
    expect(summary.limitations).toEqual(["No completed analysis is available."]);
    expect(summary.items).toEqual([]);
  });
});

describe("formatReportTimestamp", () => {
  it("formats valid timestamps and rejects invalid values", () => {
    expect(formatReportTimestamp("2026-03-31T14:45:00Z")).toContain("2026");
    expect(formatReportTimestamp("not-a-date")).toBe("—");
  });
});
