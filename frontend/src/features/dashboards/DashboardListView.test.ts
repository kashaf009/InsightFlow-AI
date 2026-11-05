import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { DashboardSummary } from "@/lib/api/dashboards";

import { DashboardListView } from "./DashboardListView";

const dashboard: DashboardSummary = {
  created_at: "2026-10-30T09:00:00Z",
  dataset_id: "dataset-1",
  dataset_name: "Sales data",
  id: "dashboard-1",
  project_id: "project-1",
  title: "Executive revenue",
  updated_at: "2026-10-31T10:15:00Z",
  widget_count: 4,
};

function render(overrides: Partial<React.ComponentProps<typeof DashboardListView>> = {}) {
  return renderToStaticMarkup(
    React.createElement(DashboardListView, {
      dashboards: [],
      failure: null,
      loading: false,
      onCreate: () => undefined,
      onOpen: () => undefined,
      onRetry: () => undefined,
      total: 0,
      ...overrides,
    }),
  );
}

describe("DashboardListView", () => {
  it("renders a skeleton with no primary action while loading", () => {
    const markup = render({ loading: true });

    expect(markup).toContain('aria-busy="true"');
    expect(markup).toContain("Loading dashboards");
    expect(markup).not.toContain("Create with chat");
  });

  it("offers one primary action in the empty state", () => {
    const markup = render();

    expect(markup).toContain("No dashboards yet");
    expect(markup).toContain("Create with chat");
    expect(markup.match(/Create with chat/g)).toHaveLength(1);
  });

  it("lists saved dashboards with real metadata", () => {
    const markup = render({ dashboards: [dashboard], total: 1 });

    expect(markup).toContain("Executive revenue");
    expect(markup).toContain("4 widgets");
    expect(markup).toContain("Source: Sales data");
    expect(markup).toContain("Open dashboard");
    expect(markup).not.toContain("No dashboards yet");
  });

  it("shows the next step and request ID on a failure", () => {
    const markup = render({
      failure: {
        code: "PROJECT_NOT_FOUND",
        message: "Project not found.",
        nextStep: "Check the project ID and try again.",
        requestId: "req_123",
      },
    });

    expect(markup).toContain("Project not found.");
    expect(markup).toContain("Check the project ID and try again.");
    expect(markup).toContain("Request ID: req_123");
    expect(markup).toContain("Try again");
  });
});
