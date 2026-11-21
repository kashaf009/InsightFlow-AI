import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { BlogAtmosphere } from "./BlogAtmosphere";

describe("BlogAtmosphere", () => {
  it("renders a decorative Tailwind backdrop without a server-side canvas", () => {
    const markup = renderToStaticMarkup(React.createElement(BlogAtmosphere));

    expect(markup).toContain('aria-hidden="true"');
    expect(markup).toContain("pointer-events-none");
    expect(markup).toContain("fixed");
    expect(markup).toContain("inset-0");
    expect(markup).not.toContain("<canvas");
    expect(markup).not.toContain('data-fallback="true"');
  });
});
