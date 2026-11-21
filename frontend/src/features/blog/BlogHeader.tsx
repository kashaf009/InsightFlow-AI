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
    <header className="ws-blog-header flex flex-wrap items-center gap-3 border-b border-[#1b3d6b] px-4 py-3 lg:px-8">
      <WorkspaceEmblem3D className="ws-emblem--header" variant="blog" />
      <div className="min-w-0 flex-1">
        <h2 className="truncate font-display text-[17px] text-[#eef7ff]">
          {title?.trim() || "New article"}
        </h2>
        <p className="mt-0.5 text-[12px] text-[#93aac8]" aria-live="polite">
          {statusLabel}
          {showProgress ? ` · ${bounded}%` : ""}
        </p>
      </div>
      <div className="flex items-center gap-2">
        <button
          className="ws-btn3d ws-btn3d--ghost lg:hidden"
          onClick={onToggleHistory}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[16px]">
            history
          </span>
          Drafts
        </button>
        <button className="ws-btn3d ws-btn3d--ghost" onClick={onNewDraft} type="button">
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
          className="ws-blog-progress w-full"
          role="progressbar"
        >
          <span style={{ width: `${bounded}%` }} />
        </div>
      ) : null}
    </header>
  );
}
