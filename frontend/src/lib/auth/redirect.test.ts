import { describe, expect, it } from "vitest";

import { DEFAULT_AUTH_REDIRECT, safeNext } from "./redirect";

describe("auth redirect safety", () => {
  it("keeps same-origin relative paths", () => {
    expect(safeNext("/projects?view=recent")).toBe("/projects?view=recent");
    expect(safeNext(encodeURIComponent("/projects"))).toBe("/projects");
  });

  it("rejects external and malformed paths", () => {
    expect(safeNext("https://example.com/steal")).toBe(DEFAULT_AUTH_REDIRECT);
    expect(safeNext("//example.com/steal")).toBe(DEFAULT_AUTH_REDIRECT);
    expect(safeNext("/%5C%5Cexample.com")).toBe(DEFAULT_AUTH_REDIRECT);
    expect(safeNext("%E0%A4%A")).toBe(DEFAULT_AUTH_REDIRECT);
  });
});
