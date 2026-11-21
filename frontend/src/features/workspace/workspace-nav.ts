export type WorkspaceSection = "chat" | "dashboards" | "reports" | "blog";

export type WorkspaceNavItem = {
  label: string;
  icon: string;
  section: WorkspaceSection;
  href: string;
};

export const workspaceNavigation: WorkspaceNavItem[] = [
  { label: "Chat", icon: "forum", section: "chat", href: "/chat" },
  {
    label: "Dashboards",
    icon: "dashboard",
    section: "dashboards",
    href: "/dashboards",
  },
  { label: "Reports", icon: "description", section: "reports", href: "/reports" },
  { label: "Blog", icon: "article", section: "blog", href: "/blog" },
];

export function isWorkspaceNavActive(
  item: WorkspaceNavItem,
  activeSection: WorkspaceSection,
): boolean {
  return item.section === activeSection;
}

export function workspaceNavItemClass(isActive: boolean, mobile: boolean): string {
  const active = isActive
    ? "bg-[#0f3a63]/70 font-semibold text-[#7dd3fc] shadow-[inset_2px_0_0_#38bdf8]"
    : "text-[#b6c9e2] hover:bg-[#12305c] hover:text-[#eef7ff]";
  const alignment = mobile ? "justify-start" : "justify-center lg:justify-start";
  return `flex items-center gap-3 rounded-lg px-3 py-2.5 text-[14px] transition-colors focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 lg:px-2.5 ${active} ${alignment}`;
}
