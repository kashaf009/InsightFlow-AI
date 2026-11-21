import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { BlogShell } from "./BlogShell";

// Widen children to optional so createElement can pass it as a third argument,
// which keeps both TypeScript and react/no-children-prop happy.
const Shell = BlogShell as React.ComponentType<{
  onSignOut?: () => void;
  children?: React.ReactNode;
}>;

function render(withSignOut = false) {
  return renderToStaticMarkup(
    React.createElement(
      Shell,
      { onSignOut: withSignOut ? () => undefined : undefined },
      React.createElement("div", null, "workspace content"),
    ),
  );
}

describe("BlogShell", () => {
  it("brands itself as a separate article studio", () => {
    const markup = render();

    expect(markup).toContain("InsightFlow");
    expect(markup).toContain("Blog");
    expect(markup).toContain("Article studio");
    expect(markup).toContain("workspace content");
    expect(markup).toContain('aria-label="Back to home"');
  });

  it("never renders the data-analysis workspace navigation", () => {
    const markup = render();

    expect(markup).not.toContain('href="/chat"');
    expect(markup).not.toContain('href="/dashboards"');
    expect(markup).not.toContain('href="/reports"');
    expect(markup).not.toContain("Workspace navigation");
    expect(markup).not.toContain("Analysis agent ready");
  });

  it("shows sign out only when a handler is supplied", () => {
    expect(render()).not.toContain("Sign out");
    expect(render(true)).toContain("Sign out");
  });

  it("exposes the GSAP motion roots", () => {
    const markup = render();

    expect(markup).toContain("data-blog-shell");
    expect(markup).toContain("data-blog-header");
    expect(markup).toContain("data-blog-page");
  });

  it("keeps button icons centered with their labels", () => {
    const markup = render();

    expect(markup).toContain("ws-btn3d]:!inline-flex");
    expect(markup).toContain("ws-btn3d]:!items-center");
    expect(markup).toContain("ws-icon]:!leading-none");
  });
});
