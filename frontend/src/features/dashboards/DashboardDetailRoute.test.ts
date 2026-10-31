import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { DashboardLoadState } from "./DashboardDetailRoute";

function render(
  overrides: Partial<React.ComponentProps<typeof DashboardLoadState>> = {},
) {
  return renderToStaticMarkup(
    React.createElement(DashboardLoadState, {
      failure: null,
      isLoading: false,
      onRetry: () => undefined,
      ...overrides,
    }),
  );
}

describe("DashboardLoadState", () => {
  it("renders a skeleton while the saved dashboard loads", () => {
    const markup = render({ isLoading: true });

    expect(markup).toContain('aria-busy="true"');
    expect(markup).toContain("Loading dashboard");
  });

  it("shows the API message, next step, request ID, and retry action on failure", () => {
    const markup = render({
      failure: {
        code: "DASHBOARD_NOT_FOUND",
        message: "Dashboard not found.",
        nextStep: "Return to your dashboards and choose a saved view.",
        requestId: "req_dashboard",
      },
    });

    expect(markup).toContain("Dashboard not found.");
    expect(markup).toContain("Return to your dashboards and choose a saved view.");
    expect(markup).toContain("Request ID: req_dashboard");
    expect(markup).toContain("Try again");
    expect(markup).not.toContain("Loading dashboard");
  });

  it("renders nothing once the dashboard is available", () => {
    expect(render()).toBe("");
  });
});
