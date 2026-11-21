"use client";

import React from "react";

import { WorkspaceEmblem3D } from "@/features/workspace/WorkspaceEmblem3D";

export function BlogHeader({
  title,
  statusLabel,
  progressPercent,
  onToggleHistory,
  onNewDraft,
  showProgress = false,
}: {
  title: string | null;
  statusLabel: string;
  progressPercent: number;
  onToggleHistory: () => void;
  onNewDraft: () => void;
  showProgress?: boolean;
}) {
  const bounded = Math.max(0, Math.min(100, Math.round(progressPercent)));
  return (
    <header
      className="flex flex-wrap items-center gap-3 border-b border-blog-glow/10 bg-gradient-to-b from-blog-deep/80 to-blog-abyss/70 px-4 py-3 backdrop-blur-xl lg:px-8"
      data-blog-reveal
    >
      <WorkspaceEmblem3D
        className="ws-emblem--header drop-shadow-[0_0_16px_rgba(56,189,248,0.25)]"
        variant="blog"
      />
      <div className="min-w-0 flex-1">
        <h2 className="truncate font-display text-xl font-medium leading-tight text-[#f4faff] lg:text-[23px]">
          {title?.trim() || "New article"}
        </h2>
        <p
          aria-live="polite"
          className="mt-0.5 text-xs font-medium tracking-[0.02em] text-blog-mist"
        >
          {statusLabel}
          {showProgress ? ` · ${bounded}%` : ""}
        </p>
      </div>
      <div className="flex items-center gap-2">
        <button
          className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3.5 !py-2 text-[12.5px] font-semibold lg:hidden"
          data-blog-magnetic
          onClick={onToggleHistory}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[16px]">
            history
          </span>
          Drafts
        </button>
        <button
          className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3.5 !py-2 text-[12.5px] font-semibold"
          data-blog-magnetic
          onClick={onNewDraft}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[16px]">
            add
          </span>
          New
        </button>
      </div>
      {showProgress ? (
        <div
          aria-label={`Article progress ${bounded}%`}
          aria-valuemax={100}
          aria-valuemin={0}
          aria-valuenow={bounded}
          className="ws-blog-progress !h-[5px] w-full rounded-full bg-blog-glow/10 shadow-[inset_0_1px_2px_rgba(2,10,26,0.5)]"
          role="progressbar"
        >
          <span
            className="block h-full rounded-full bg-gradient-to-r from-[#1e40af] via-blog-aqua to-blog-ice shadow-[0_0_14px_rgba(56,189,248,0.55)] transition-[width] duration-500 ease-out"
            style={{ width: `${bounded}%` }}
          />
        </div>
      ) : null}
    </header>
  );
}
