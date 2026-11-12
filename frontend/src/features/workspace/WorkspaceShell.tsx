"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import React, { useRef, useState } from "react";

import { WorkspaceOcean } from "./WorkspaceOcean";
import { useWorkspaceMotion } from "./useWorkspaceMotion";

export type WorkspaceSection = "chat" | "dashboards" | "reports";

const navigation: Array<{
  label: string;
  icon: string;
  section: WorkspaceSection;
  href: string;
}> = [
  { label: "Chat", icon: "forum", section: "chat", href: "/chat" },
  {
    label: "Dashboards",
    icon: "dashboard",
    section: "dashboards",
    href: "/dashboards",
  },
  { label: "Reports", icon: "description", section: "reports", href: "/reports" },
];

export function WorkspaceShell({
  activeSection,
  children,
  onSignOut,
}: {
  activeSection: WorkspaceSection;
  children: React.ReactNode;
  onSignOut?: () => void;
}) {
  const [isMobileNavigationOpen, setIsMobileNavigationOpen] = useState(false);
  const pathname = usePathname();
  const shellRef = useRef<HTMLDivElement | null>(null);
  useWorkspaceMotion(shellRef);

  return (
    <div
      className="workspace-shell relative min-h-screen bg-[#020a1a] font-sans text-[#eef7ff]"
      ref={shellRef}
    >
      <WorkspaceOcean />
      <span aria-hidden="true" className="ws-route-sweep" />
      <header
        className="sticky top-0 z-30 flex h-[70px] items-center justify-between border-b border-[#1b3d6b] bg-[#020a1a]/95 px-5 backdrop-blur lg:pr-8"
        data-ws-header
      >
        <div className="flex min-w-0 items-center gap-3">
          <button
            aria-expanded={isMobileNavigationOpen}
            aria-label="Toggle workspace navigation"
            className="inline-flex h-9 w-9 items-center justify-center rounded-md text-[#93aac8] hover:bg-[#10294f] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 md:hidden"
            onClick={() => setIsMobileNavigationOpen((current) => !current)}
            type="button"
          >
            <span aria-hidden="true" className="ws-icon text-[20px]">
              menu
            </span>
          </button>
          <span aria-hidden="true" className="ws-brand-orb">
            <span className="ws-brand-orb-core" />
          </span>
          <Link
            className="shrink-0 font-display text-[20px] font-medium tracking-[-0.01em] text-[#eef7ff] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
            href="/chat"
          >
            InsightFlow AI
          </Link>
          <div className="hidden items-center gap-2 text-[13px] text-[#93aac8] lg:flex">
            <span aria-hidden="true" className="h-2 w-2 rounded-full bg-[#7dd3fc]" />
            Analysis agent ready
          </div>
        </div>

        <div className="flex items-center gap-3 text-[14px] text-[#b6c9e2] lg:gap-4">
          <Link
            className="hidden rounded-md px-3 py-1.5 text-[13px] font-medium text-[#93aac8] transition-colors hover:bg-[#10294f] hover:text-[#eef7ff] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 lg:inline-flex"
            href="/chat"
          >
            New analysis
          </Link>
          {onSignOut ? (
            <button
              className="rounded-md px-3 py-1.5 text-[13px] font-medium text-[#93aac8] transition-colors hover:bg-[#10294f] hover:text-[#eef7ff] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
              onClick={onSignOut}
              type="button"
            >
              Sign out
            </button>
          ) : null}
          <span aria-hidden="true" className="h-8 w-px bg-[#1b3d6b]" />
          <span
            aria-label="Signed-in workspace"
            className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-[#7dd3fc] text-[#03202a]"
            role="img"
          >
            <span aria-hidden="true" className="ws-icon text-[18px]">
              person
            </span>
          </span>
        </div>
      </header>

      <aside
        className="fixed inset-y-[70px] left-0 z-20 hidden w-16 flex-col border-r border-[#1b3d6b] bg-[#06142b]/90 backdrop-blur md:flex lg:w-60"
        data-ws-rail
      >
        <WorkspaceNavigation activeSection={activeSection} mobile={false} />
        <div className="mt-auto border-t border-[#1b3d6b] px-4 py-4 text-[12px] text-[#7f9ab9] lg:px-5">
          <span className="hidden lg:inline">Unified workspace</span>
          <span className="flex items-center gap-2 lg:mt-1">
            <span
              aria-hidden="true"
              className="h-1.5 w-1.5 rounded-full bg-[#7dd3fc] shadow-[0_0_8px_rgba(125,211,252,0.8)]"
            />
            <span className="hidden lg:inline">PostgreSQL synced</span>
          </span>
        </div>
      </aside>

      {isMobileNavigationOpen ? (
        <div className="relative z-10 border-b border-[#1b3d6b] bg-[#06142b]/95 px-5 py-4 md:hidden">
          <WorkspaceNavigation
            activeSection={activeSection}
            mobile
            onNavigate={() => setIsMobileNavigationOpen(false)}
          />
        </div>
      ) : null}

      <main className="relative z-10 md:pl-16 lg:pl-60">
        <div className="ws-page" data-ws-page key={pathname}>
          {children}
        </div>
      </main>
    </div>
  );
}

function WorkspaceNavigation({
  activeSection,
  mobile,
  onNavigate,
}: {
  activeSection: WorkspaceSection;
  mobile: boolean;
  onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Workspace navigation" className="flex flex-col gap-1 p-3 lg:p-5">
      <Link
        className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-[14px] text-[#b6c9e2] transition-colors hover:bg-[#12305c] hover:text-[#eef7ff] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 lg:px-2.5 ${
          mobile ? "justify-start" : "justify-center lg:justify-start"
        }`}
        data-ws-nav-item
        href="/"
        onClick={onNavigate}
      >
        <span aria-hidden="true" className="ws-icon shrink-0 text-[19px]">
          arrow_back
        </span>
        <span className={mobile ? "inline" : "hidden lg:inline"}>Back to home</span>
      </Link>
      <span aria-hidden="true" className="my-2 h-px bg-[#1b3d6b]" />
      <p className="mb-3 hidden px-2 text-[13px] font-medium uppercase tracking-[0.12em] text-[#7f9ab9] lg:block">
        Workspace
      </p>
      {navigation.map((item) => {
        const isActive = item.section === activeSection;
        const className = `flex items-center gap-3 rounded-lg px-3 py-2.5 text-[14px] transition-colors focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 lg:px-2.5 ${
          isActive
            ? "bg-[#0f3a63]/70 font-semibold text-[#7dd3fc] shadow-[inset_2px_0_0_#38bdf8]"
            : "text-[#b6c9e2] hover:bg-[#12305c] hover:text-[#eef7ff]"
        } ${mobile ? "justify-start" : "justify-center lg:justify-start"}`;

        return (
          <Link
            aria-current={isActive ? "page" : undefined}
            className={className}
            data-ws-nav-item
            href={item.href}
            key={item.section}
            onClick={onNavigate}
          >
            <span aria-hidden="true" className="ws-icon shrink-0 text-[19px]">
              {item.icon}
            </span>
            <span className={mobile ? "inline" : "hidden lg:inline"}>{item.label}</span>
            {isActive ? (
              <span
                aria-hidden="true"
                className="ml-auto h-1.5 w-1.5 rounded-full bg-[#7dd3fc]"
              />
            ) : null}
          </Link>
        );
      })}
    </nav>
  );
}
