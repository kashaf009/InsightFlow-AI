import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ReportDetail } from "@/lib/api/reports";

import { ReportPreviewSurface } from "./ReportPreviewSurface";
import type { RequestFailure } from "./States";

const report: ReportDetail = {
  id: "report-1",
  project_id: "project-1",
  dataset_id: "dataset-1",
  conversation_id: "conv-1",
  analysis_run_id: null,
  dashboard_id: null,
  title: "Sales analysis report",
  created_at: "2026-01-02T03:04:00Z",
  updated_at: "2026-01-02T03:04:00Z",
  content: {
    content_version: "1.0",
    title: "Sales analysis report",
    generated_at: "2026-01-02T03:04:00Z",
    project_id: "project-1",
    dataset_id: "dataset-1",
    dataset_name: "Sales",
    conversation_id: "conv-1",
    analysis_run_id: null,
    dashboard_id: null,
    executive_summary: "Revenue grew steadily.",
    sections: [
      {
        key: "summary",
        title: "Summary",
        paragraphs: ["Revenue grew steadily."],
        bullets: [],
      },
    ],
    kpis: [],
    visualizations: [],
    observations: [],
    recommendations: [],
    limitations: [],
    metadata: {},
    document: null,
  },
};

function renderSurface(
  overrides: Partial<Parameters<typeof ReportPreviewSurface>[0]> = {},
) {
  const props = {
    accessToken: "access-token",
    failure: null,
    isLoading: false,
    onClose: () => undefined,
    onRegenerated: () => undefined,
    onRetry: () => undefined,
    onSessionExpired: () => undefined,
    report,
    reportId: "report-1",
    ...overrides,
  };
  return renderToStaticMarkup(React.createElement(ReportPreviewSurface, props));
}

describe("ReportPreviewSurface", () => {
  it("renders a dedicated preview with close and full-report actions", () => {
    const markup = renderSurface();

    expect(markup).toContain("Report preview");
    expect(markup).toContain("Sales analysis report");
    expect(markup).toContain("Open full report");
    expect(markup).toContain('href="/reports/report-1"');
    expect(markup).toContain("Close report preview");
    expect(markup).toContain('data-report-preview="true"');
  });

  it("renders loading and retry states without losing the preview surface", () => {
    const loading = renderSurface({ isLoading: true, report: null });
    const failure: RequestFailure = {
      message: "Report unavailable",
      nextStep: "Try again.",
    };
    const failed = renderSurface({ failure, report: null });

    expect(loading).toContain("Loading report preview");
    expect(loading).toContain('aria-busy="true"');
    expect(failed).toContain("Preview unavailable");
    expect(failed).toContain("Try again");
  });
});
