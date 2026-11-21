"use client";

import Link from "next/link";
import React, { useRef } from "react";

import { BlogAtmosphere } from "./BlogAtmosphere";
import { useBlogMotion } from "./useBlogMotion";

/**
 * The article studio's own shell. It deliberately shares no navigation with
 * the data-analysis workspace: there is no Chat/Dashboards/Reports rail here.
 * Only auth plumbing is reused; the Three.js atmosphere is article-specific.
 */
export function BlogShell({
  onSignOut,
  children,
}: {
  onSignOut?: () => void;
  children: React.ReactNode;
}) {
  const rootRef = useRef<HTMLDivElement | null>(null);
  useBlogMotion(rootRef);

  return (
    <div
      className="blog-shell relative isolate min-h-screen overflow-x-clip bg-blog-abyss bg-[radial-gradient(100%_64%_at_50%_-14%,rgba(13,42,94,0.95)_0%,transparent_62%),radial-gradient(68%_52%_at_88%_84%,rgba(30,64,175,0.18)_0%,transparent_70%),linear-gradient(180deg,#030f24_0%,#071733_40%,#06142b_72%,#020a1a_100%)] font-sans text-blog-foam [&_.ws-blog-actions-row_.ws-btn3d]:!min-w-0 [&_.ws-blog-actions-row_.ws-btn3d]:!flex-1 [&_.ws-blog-composer-wrap]:!border-blog-glow/15 [&_.ws-blog-composer-wrap]:!bg-[linear-gradient(180deg,rgba(2,10,26,0)_0%,rgba(2,10,26,0.82)_26%,rgba(2,10,26,0.96)_100%)] [&_.ws-blog-composer-wrap]:!backdrop-blur-xl [&_.ws-blog-preview]:!border-blog-glow/15 [&_.ws-blog-preview]:!bg-[linear-gradient(180deg,rgba(9,28,59,0.9)_0%,rgba(5,17,38,0.94)_100%)] [&_.ws-blog-preview]:!backdrop-blur-2xl [&_.ws-blog-preview-bar]:!border-b [&_.ws-blog-preview-bar]:!border-blog-glow/15 [&_.ws-blog-preview-bar]:!bg-blog-deep/40 [&_.ws-blog-preview-bar]:!backdrop-blur [&_.ws-blog-preview-bar_.ws-btn3d]:!min-h-8 [&_.ws-blog-preview-bar_.ws-btn3d]:!w-8 [&_.ws-blog-preview-bar_.ws-btn3d]:!rounded-lg [&_.ws-blog-preview-bar_.ws-btn3d]:!p-0 [&_.ws-blog-preview-bar-title]:font-display [&_.ws-blog-preview-bar-title]:!text-[17px] [&_.ws-blog-preview-bar-title]:!font-medium [&_.ws-blog-preview-bar-title]:!text-[#f4faff] [&_.ws-blog-toc-summary]:text-[12px] [&_.ws-blog-toc-summary]:!font-semibold [&_.ws-blog-toc-summary]:!text-[#c7d8ec] [&_.ws-blog-warnings]:!rounded-xl [&_.ws-blog-warnings]:!border-amber-300/25 [&_.ws-blog-warnings]:!bg-amber-300/5 [&_.ws-btn3d]:!inline-flex [&_.ws-btn3d]:!items-center [&_.ws-btn3d]:!justify-center [&_.ws-btn3d_.ws-icon]:!m-0 [&_.ws-btn3d_.ws-icon]:!shrink-0 [&_.ws-btn3d_.ws-icon]:!align-middle [&_.ws-btn3d_.ws-icon]:!leading-none"
      data-blog-shell
      ref={rootRef}
    >
      <BlogAtmosphere />
      <span aria-hidden="true" className="ws-route-sweep" />
      <header
        className="sticky top-0 z-30 flex h-[70px] items-center justify-between border-b border-blog-glow/15 bg-blog-abyss/90 px-5 shadow-[inset_0_1px_0_rgba(186,230,253,0.08),0_12px_40px_rgba(2,10,26,0.34)] backdrop-blur-xl lg:px-8"
        data-blog-header
      >
        <div className="flex min-w-0 items-center gap-3">
          <Link
            aria-label="Back to home"
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-transparent text-blog-mist transition-all duration-200 hover:-translate-x-0.5 hover:border-blog-glow/30 hover:bg-blog-aqua/10 hover:text-blog-foam focus:outline-none focus:ring-2 focus:ring-blog-aqua"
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
            className="shrink-0 font-display text-[21px] font-medium tracking-[-0.02em] text-blog-foam transition-colors hover:text-blog-glow focus:outline-none focus:ring-2 focus:ring-blog-aqua"
            href="/blog"
          >
            InsightFlow <span className="text-blog-glow">Blog</span>
          </Link>
          <span className="hidden items-center gap-2 rounded-full border border-blog-glow/25 bg-blog-aqua/10 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-blog-glow shadow-[inset_0_1px_0_rgba(238,247,255,0.08)] lg:flex">
            <span
              aria-hidden="true"
              className="h-1.5 w-1.5 rounded-full bg-blog-glow shadow-[0_0_10px_rgba(125,211,252,0.9)]"
            />
            Article studio
          </span>
        </div>
        <div className="flex items-center gap-3 text-sm text-[#b6c9e2] lg:gap-4">
          {onSignOut ? (
            <button
              className="rounded-lg border border-transparent px-3 py-1.5 text-[13px] font-medium text-blog-mist transition-colors hover:border-blog-glow/20 hover:bg-blog-ocean/70 hover:text-blog-foam focus:outline-none focus:ring-2 focus:ring-blog-aqua"
              onClick={onSignOut}
              type="button"
            >
              Sign out
            </button>
          ) : null}
          <span aria-hidden="true" className="h-8 w-px bg-blog-glow/15" />
          <span
            aria-label="Signed-in workspace"
            className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-blog-glow text-blog-abyss ring-4 ring-blog-aqua/10 shadow-[0_0_22px_rgba(56,189,248,0.24)]"
            role="img"
          >
            <span aria-hidden="true" className="ws-icon text-[18px]">
              person
            </span>
          </span>
        </div>
      </header>
      <main className="relative z-10" data-blog-page key="blog-workspace">
        <div className="ws-page">{children}</div>
      </main>
    </div>
  );
}
