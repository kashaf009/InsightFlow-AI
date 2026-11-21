import { describe, expect, it } from "vitest";

import { agentHref } from "./home-agent-links";

describe("agentHref", () => {
  it("sends signed-in visitors straight to the requested workspace", () => {
    expect(agentHref("analysis", true)).toBe("/chat");
    expect(agentHref("blog", true)).toBe("/blog");
  });

  it("keeps the requested workspace as the signup return path", () => {
    expect(agentHref("analysis", false)).toBe("/signup?next=%2Fchat");
    expect(agentHref("blog", false)).toBe("/signup?next=%2Fblog");
  });
});
