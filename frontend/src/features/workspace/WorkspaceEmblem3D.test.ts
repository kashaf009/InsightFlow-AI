import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { WorkspaceEmblem3D } from "./WorkspaceEmblem3D";

function render(variant: "chat" | "dashboard" | "report" | "blog", className?: string) {
  return renderToStaticMarkup(
    React.createElement(WorkspaceEmblem3D, { className, variant }),
  );
}

describe("WorkspaceEmblem3D", () => {
  it("renders a decorative host tagged with the requested variant", () => {
    const markup = render("blog", "ws-emblem--header");

    expect(markup).toContain('aria-hidden="true"');
    expect(markup).toContain('data-variant="blog"');
    expect(markup).toContain("ws-emblem ws-emblem--header");
  });

  it("supports every workspace section variant", () => {
    for (const variant of ["chat", "dashboard", "report", "blog"] as const) {
      expect(render(variant)).toContain(`data-variant="${variant}"`);
    }
  });

  it("does not attach a fallback marker during static rendering", () => {
    expect(render("blog")).not.toContain("data-fallback");
  });
});
