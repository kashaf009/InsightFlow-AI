import { describe, expect, it } from "vitest";

import {
  isWorkspaceNavActive,
  workspaceNavItemClass,
  workspaceNavigation,
} from "./workspace-nav";

describe("workspace navigation", () => {
  it("keeps the analysis workspace sections intact", () => {
    expect(workspaceNavigation.map((item) => item.section)).toEqual([
      "chat",
      "dashboards",
      "reports",
    ]);
    expect(workspaceNavigation.map((item) => item.href)).toEqual([
      "/chat",
      "/dashboards",
      "/reports",
    ]);
  });

  it("keeps the blog workspace out of the analysis nav rail", () => {
    expect(workspaceNavigation.some((item) => item.href === "/blog")).toBe(false);
    expect(workspaceNavigation.some((item) => (item.section as string) === "blog")).toBe(
      false,
    );
  });

  it("marks only the matching section active", () => {
    const chat = workspaceNavigation.find((item) => item.section === "chat");
    const reports = workspaceNavigation.find((item) => item.section === "reports");
    expect(chat && isWorkspaceNavActive(chat, "chat")).toBe(true);
    expect(chat && isWorkspaceNavActive(chat, "reports")).toBe(false);
    expect(reports && isWorkspaceNavActive(reports, "reports")).toBe(true);
  });

  it("applies active styling and responsive alignment", () => {
    const activeDesktop = workspaceNavItemClass(true, false);
    const activeMobile = workspaceNavItemClass(true, true);
    const idleDesktop = workspaceNavItemClass(false, false);

    expect(activeDesktop).toContain("font-semibold");
    expect(activeDesktop).toContain("shadow-[inset_2px_0_0_#38bdf8]");
    expect(activeDesktop).toContain("justify-center lg:justify-start");
    expect(activeMobile).toContain("justify-start");
    expect(activeMobile).not.toContain("justify-center");
    expect(idleDesktop).toContain("text-[#b6c9e2]");
    expect(idleDesktop).not.toContain("font-semibold");
  });
});
