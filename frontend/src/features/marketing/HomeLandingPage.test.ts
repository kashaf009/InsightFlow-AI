import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

const authState = vi.hoisted(() => ({
  session: null as unknown,
  status: "signed-out" as string,
}));

vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({
    session: authState.session,
    status: authState.status,
    signOut: () => undefined,
  }),
}));

import { HomeLandingPage } from "./HomeLandingPage";

// Vitest's esbuild uses the classic JSX transform while Next uses the automatic
// runtime; expose React so the component's JSX resolves during static render.
(globalThis as typeof globalThis & { React: typeof React }).React = React;

function render() {
  return renderToStaticMarkup(React.createElement(HomeLandingPage));
}

describe("HomeLandingPage agent cards", () => {
  it("links the Blog card to /blog and marks it available when signed in", () => {
    authState.status = "signed-in";
    authState.session = { user: { email: "editor@example.com", user_metadata: {} } };

    const markup = render();

    expect(markup).toContain('href="/blog"');
    expect(markup).toContain("Open the Blog Generation workspace");
    expect(markup).toContain("Available");
    expect(markup).not.toContain("Coming soon");
    expect(markup).not.toContain("In development");
  });

  it("routes signed-out visitors through signup with /blog as the return path", () => {
    authState.status = "signed-out";
    authState.session = null;

    const markup = render();

    expect(markup).toContain('href="/signup?next=%2Fblog"');
    expect(markup).not.toContain("Coming soon");
  });
});
