"use client";

import Link from "next/link";
import React from "react";

import { WorkspaceOcean } from "@/features/workspace/WorkspaceOcean";

/**
 * The article studio's own shell. It deliberately shares no navigation with
 * the data-analysis workspace: there is no Chat/Dashboards/Reports rail here.
 * Only auth plumbing and the visual backdrop are reused.
 */
export function BlogShell({
  onSignOut,
  children,
}: {
  onSignOut?: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="blog-shell relative min-h-screen bg-[#020a1a] font-sans text-[#eef7ff]">
      <WorkspaceOcean />
      <span aria-hidden="true" className="ws-route-sweep" />
      <header className="blog-shell-header sticky top-0 z-30 flex h-[70px] items-center justify-between border-b border-[#1b3d6b] bg-[#020a1a]/95 px-5 backdrop-blur lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <Link
            aria-label="Back to home"
            className="inline-flex h-9 w-9 items-center justify-center rounded-md text-[#93aac8] transition-colors hover:bg-[#10294f] hover:text-[#eef7ff] focus:outline-none focus:ring-2 focus:ring-[#38bdf8]"
            href="/"
          >
            <span aria-hidden="true" className="ws-icon text-[19px]">
              arrow_back
            </span>
          </Link>
          <span aria-hidden="true" className="ws-brand-orb blog-shell-orb">
            <span className="ws-brand-orb-core" />
          </span>
          <Link
            className="shrink-0 font-display text-[20px] font-medium tracking-[-0.01em] text-[#eef7ff] focus:outline-none focus:ring-2 focus:ring-[#38bdf8]"
            href="/blog"
          >
            InsightFlow <span className="blog-shell-accent">Blog</span>
          </Link>
          <span className="hidden items-center gap-2 text-[13px] text-[#93aac8] lg:flex">
            <span aria-hidden="true" className="h-2 w-2 rounded-full bg-[#7dd3fc]" />
            Article studio
          </span>
        </div>
        <div className="flex items-center gap-3 text-[14px] text-[#b6c9e2] lg:gap-4">
          {onSignOut ? (
            <button
              className="rounded-md px-3 py-1.5 text-[13px] font-medium text-[#93aac8] transition-colors hover:bg-[#10294f] hover:text-[#eef7ff] focus:outline-none focus:ring-2 focus:ring-[#38bdf8]"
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
      <main className="relative z-10" key="blog-workspace">
        <div className="ws-page">{children}</div>
      </main>
    </div>
  );
}
