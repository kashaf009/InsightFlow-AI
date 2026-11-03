import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Report } from "@/lib/api/reports";

import { ReportView } from "./ReportView";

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
    kpis: [],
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
    findings: {
      status: "available",
      analysis_id: "analysis-1",
      analysis_request: "What was total revenue?",
      analysis_finished_at: "2026-03-31T14:44:00Z",
      recommendations: {
        recommendation_version: 1,
        status: "available",
        items: [
          {
            title: "Review revenue pattern",
            finding: {
              text: "Revenue was 865.50.",
              evidence: [
                { result_id: "result-1", metric: "revenue", label: "Revenue result" },
              ],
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
      },
    },
    limitations: ["Recommendations require human approval."],
    ...overrides,
  };
}

function render(reportValue: Report) {
  return renderToStaticMarkup(
    React.createElement(ReportView, {
      accessToken: "token",
      onSessionExpired: () => undefined,
      projectId: "project-1",
      report: reportValue,
    }),
  );
}

describe("ReportView recommendations", () => {
  it("renders recommendation evidence, limitations, provenance, and advisory boundary", () => {
    const markup = render(report());

    expect(markup).toContain("Findings and recommendations");
    expect(markup).toContain("Verified from analysis analysis-1");
    expect(markup).toContain("What was total revenue?");
    expect(markup).toContain("Measured fact");
    expect(markup).toContain("Hypothesis");
    expect(markup).toContain("Suggested next step");
    expect(markup).toContain("result-1");
    expect(markup).toContain("The data does not establish a cause.");
    expect(markup).toContain("Advisory only — requires human approval");
    expect(markup).not.toContain("Execute recommendation");
    expect(markup).not.toContain("Approve recommendation");
  });

  it("renders an explicit unavailable state without inventing recommendations", () => {
    const markup = render(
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
            limitations: [
              "No completed analysis with verified recommendations is available.",
            ],
          },
        },
      }),
    );

    expect(markup).toContain("Recommendations unavailable");
    expect(markup).toContain(
      "No completed analysis with verified recommendations is available.",
    );
    expect(markup).not.toContain("Measured fact");
    expect(markup).not.toContain("Advisory only — requires human approval");
  });
});
