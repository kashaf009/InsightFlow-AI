import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ProjectsWorkspace } from "./ProjectsWorkspace";

describe("ProjectsWorkspace", () => {
  it("renders the project library with the upload action", () => {
    const markup = renderToStaticMarkup(
      React.createElement(ProjectsWorkspace, {
        accessToken: "token",
        email: "owner@example.com",
        onSessionExpired: () => undefined,
      }),
    );

    expect(markup).toContain("Project library");
    expect(markup).toContain("Create project");
    expect(markup).toContain('aria-busy="true"');
  });
});
