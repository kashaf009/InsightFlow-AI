import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectOverview } from "./ProjectOverview";

describe("ProjectOverview", () => {
  it("renders the authenticated shell and loading state before project data arrives", () => {
    const markup = renderToStaticMarkup(
      React.createElement(ProjectOverview, {
        accessToken: "access-token",
        email: "owner@example.com",
        onSessionExpired: () => undefined,
        projectId: "project-1",
      }),
    );

    expect(markup).toContain("InsightFlow AI");
    expect(markup).toContain("Workspace");
    expect(markup).toContain('aria-label="Loading project overview"');
  });
});
