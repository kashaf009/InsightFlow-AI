"use client";

import Link from "next/link";
import React, { useState } from "react";

type WorkspaceSection = "projects" | "datasets" | "analysis" | "dashboards" | "reports";

const navigation: Array<{
  label: string;
  icon: string;
  section: WorkspaceSection;
}> = [
  { label: "Projects", icon: "folder", section: "projects" },
  { label: "Datasets", icon: "database", section: "datasets" },
  { label: "Analysis", icon: "analytics", section: "analysis" },
  { label: "Dashboards", icon: "dashboard", section: "dashboards" },
  { label: "Reports", icon: "description", section: "reports" },
];

export function WorkspaceShell({
  activeSection,
  children,
  datasetsHref,
  projectId,
}: {
  activeSection: WorkspaceSection;
  children: React.ReactNode;
  datasetsHref?: string;
  projectId?: string;
}) {
  const [isMobileNavigationOpen, setIsMobileNavigationOpen] = useState(false);

  return (
    <div className="workspace-shell min-h-screen bg-[#faf9f3] font-sans text-[#1b1c19]">
      <header className="sticky top-0 z-30 flex h-[70px] items-center justify-between border-b border-[#e3e3dd] bg-[#faf9f3]/95 px-5 backdrop-blur md:pl-24 lg:pl-72 lg:pr-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            aria-expanded={isMobileNavigationOpen}
            aria-label="Toggle workspace navigation"
            className="inline-flex h-9 w-9 items-center justify-center rounded-md text-[#4f6356] hover:bg-[#efeee8] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 md:hidden"
            onClick={() => setIsMobileNavigationOpen((current) => !current)}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[20px]">
              menu
            </span>
          </button>
          <Link
            className="shrink-0 font-display text-[20px] font-medium tracking-[-0.01em] text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            href="/projects"
          >
            InsightFlow AI
          </Link>
          <div className="hidden items-center gap-2 text-[13px] text-[#4f6356] lg:flex">
            <span aria-hidden="true" className="h-2 w-2 rounded-full bg-[#2f5844]" />
            Operational · System Nominal
          </div>
        </div>

        <div className="flex items-center gap-3 text-[14px] text-[#414943] lg:gap-6">
          <div
            aria-label="Workspace search is not available yet"
            className="hidden h-9 w-64 items-center gap-2 rounded-md border border-[#c1c8c1] bg-white px-3 text-[13px] text-[#717973] xl:flex"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              search
            </span>
            Search projects, analysis...
          </div>
          <span className="hidden lg:inline">History</span>
          <span className="hidden lg:inline">Settings</span>
          <span aria-hidden="true" className="h-8 w-px bg-[#e3e3dd]" />
          <span
            aria-label="Signed-in workspace"
            className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-[#2f5844] text-white"
            role="img"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              person
            </span>
          </span>
        </div>
      </header>

      <aside className="fixed inset-y-[70px] left-0 z-20 hidden w-16 flex-col border-r border-[#e3e3dd] bg-[#f4f3ed] md:flex lg:w-60">
        <WorkspaceNavigation
          activeSection={activeSection}
          datasetsHref={datasetsHref}
          mobile={false}
          projectId={projectId}
        />
        <div className="mt-auto border-t border-[#e3e3dd] px-4 py-4 text-[12px] text-[#717973] lg:px-5">
          <span className="hidden lg:inline">Engine v2.4</span>
          <span className="flex items-center gap-2 lg:mt-1">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[#2f5844]" />
            <span className="hidden lg:inline">AI Synced</span>
          </span>
        </div>
      </aside>

      {isMobileNavigationOpen ? (
        <div className="border-b border-[#e3e3dd] bg-[#f4f3ed] px-5 py-4 md:hidden">
          <WorkspaceNavigation
            activeSection={activeSection}
            datasetsHref={datasetsHref}
            mobile
            onNavigate={() => setIsMobileNavigationOpen(false)}
            projectId={projectId}
          />
        </div>
      ) : null}

      <main className="md:pl-16 lg:pl-60">{children}</main>
    </div>
  );
}

function WorkspaceNavigation({
  activeSection,
  datasetsHref,
  mobile,
  onNavigate,
  projectId,
}: {
  activeSection: WorkspaceSection;
  datasetsHref?: string;
  mobile: boolean;
  onNavigate?: () => void;
  projectId?: string;
}) {
  const encodedProjectId = projectId ? encodeURIComponent(projectId) : null;

  function hrefFor(section: WorkspaceSection): string | null {
    if (section === "projects") return "/projects";
    if (section === "datasets") {
      if (datasetsHref) return datasetsHref;
      return encodedProjectId ? `/projects/${encodedProjectId}/datasets/upload` : null;
    }
    if (section === "analysis") {
      return encodedProjectId ? `/projects/${encodedProjectId}/analyses` : null;
    }
    if (section === "dashboards") {
      return encodedProjectId ? `/projects/${encodedProjectId}/dashboards` : null;
    }
    if (section === "reports") {
      return encodedProjectId ? `/projects/${encodedProjectId}/reports` : null;
    }
    return null;
  }

  return (
    <nav aria-label="Workspace navigation" className="flex flex-col gap-1 p-3 lg:p-5">
      <p className="mb-3 hidden px-2 text-[13px] font-medium uppercase tracking-[0.12em] text-[#717973] lg:block">
        Workspace
      </p>
      {navigation.map((item) => {
        const isActive = item.section === activeSection;
        const className = `flex items-center gap-3 rounded-lg px-3 py-2.5 text-[14px] transition-colors focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 lg:px-2.5 ${
          isActive
            ? "bg-white font-semibold text-[#2f5844] shadow-[0_1px_3px_rgba(20,32,25,0.04)]"
            : "text-[#414943] hover:bg-[#e9e8e2] hover:text-[#1b1c19]"
        } ${mobile ? "justify-start" : "justify-center lg:justify-start"}`;

        const content = (
          <>
            <span aria-hidden="true" className="home-icon shrink-0 text-[19px]">
              {item.icon}
            </span>
            <span className={mobile ? "inline" : "hidden lg:inline"}>{item.label}</span>
            {isActive ? (
              <span
                aria-hidden="true"
                className="ml-auto h-1.5 w-1.5 rounded-full bg-[#2f5844]"
              />
            ) : null}
          </>
        );

        const href = hrefFor(item.section);
        if (!href) {
          return (
            <span
              aria-disabled="true"
              className={`${className} cursor-default opacity-70`}
              key={item.section}
            >
              {content}
            </span>
          );
        }

        return (
          <Link className={className} href={href} key={item.section} onClick={onNavigate}>
            {content}
          </Link>
        );
      })}
    </nav>
  );
}
