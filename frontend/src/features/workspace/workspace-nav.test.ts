import { describe, expect, it } from "vitest";

import {
  isWorkspaceNavActive,
  workspaceNavItemClass,
  workspaceNavigation,
} from "./workspace-nav";

describe("workspace navigation", () => {
  it("exposes a blog item pointing at /blog", () => {
    const blog = workspaceNavigation.find((item) => item.section === "blog");

    expect(blog).toEqual({
      label: "Blog",
      icon: "article",
      section: "blog",
      href: "/blog",
    });
  });

  it("keeps every section unique with an absolute in-app href", () => {
    const sections = workspaceNavigation.map((item) => item.section);
    expect(new Set(sections).size).toBe(sections.length);
    for (const item of workspaceNavigation) {
      expect(item.href).toMatch(/^\/[a-z-]+$/);
    }
  });

  it("marks only the matching section active", () => {
    const blog = workspaceNavigation.find((item) => item.section === "blog");
    const chat = workspaceNavigation.find((item) => item.section === "chat");
    expect(blog && isWorkspaceNavActive(blog, "blog")).toBe(true);
    expect(chat && isWorkspaceNavActive(chat, "blog")).toBe(false);
    expect(blog && isWorkspaceNavActive(blog, "reports")).toBe(false);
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
