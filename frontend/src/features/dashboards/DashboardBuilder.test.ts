import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { DashboardBuilder } from "./DashboardBuilder";

function render(overrides: Partial<React.ComponentProps<typeof DashboardBuilder>> = {}) {
  return renderToStaticMarkup(
    React.createElement(DashboardBuilder, {
      accessToken: "token",
      datasets: [],
      datasetsFailure: null,
      onCancel: () => undefined,
      onRetryDatasets: () => undefined,
      onSaved: () => undefined,
      onSessionExpired: () => undefined,
      projectId: "project-1",
      ...overrides,
    }),
  );
}

describe("DashboardBuilder", () => {
  it("renders the clean canvas for a new dashboard", () => {
    const markup = render();

    expect(markup).toContain("New dashboard");
    expect(markup).toContain("Add a widget");
    expect(markup).toContain("Your canvas is empty");
    expect(markup).toContain("Save dashboard");
    expect(markup).toContain("Choose a dataset");
    expect(markup).toContain("No widgets yet");
  });

  it("shows a loading state while restoring a saved dashboard", () => {
    const markup = render({ dashboardId: "dashboard-1" });

    expect(markup).toContain('aria-busy="true"');
    expect(markup).toContain("Loading dashboard builder");
    expect(markup).not.toContain("Your canvas is empty");
  });

  it("surfaces dataset loading failures with a retry action", () => {
    const markup = render({
      datasetsFailure: {
        message: "Datasets unavailable.",
        nextStep: "Retry the request.",
        requestId: "req_dataset",
      },
    });

    expect(markup).toContain("Datasets could not be loaded.");
    expect(markup).toContain("Try again");
  });

  it("keeps labelled inputs for title, dataset, widget type, and metric", () => {
    const markup = render();

    expect(markup).toContain('for="dashboard-title"');
    expect(markup).toContain('for="dashboard-dataset"');
    expect(markup).toContain('for="widget-type"');
    expect(markup).toContain('for="widget-metric"');
    expect(markup).toContain('for="widget-title"');
  });
});
