"use client";

import Link from "next/link";
import React from "react";

import { ReportView } from "@/features/reports/ReportView";
import type { ReportDetail } from "@/lib/api/reports";

import { ErrorState, SkeletonBlock } from "./States";
import type { RequestFailure } from "./States";

export function ReportPreviewSurface({
  reportId,
  report,
  isLoading,
  failure,
  accessToken,
  onClose,
  onRegenerated,
  onRetry,
  onSessionExpired,
}: {
  reportId: string;
  report: ReportDetail | null;
  isLoading: boolean;
  failure: RequestFailure | null;
  accessToken: string;
  onClose: () => void;
  onRegenerated: (report: ReportDetail) => void;
  onRetry: () => void;
  onSessionExpired: () => void;
}) {
  return (
    <section
      aria-label="Report preview"
      className="fixed inset-x-2 bottom-2 top-[78px] z-40 flex justify-end lg:left-auto lg:right-4 lg:top-[86px] lg:w-[min(64rem,calc(100vw-2rem))]"
      data-report-preview
      data-ws-reveal
    >
      <div className="flex h-full w-full flex-col overflow-hidden rounded-2xl border border-[#1b3d6b] bg-[#020a1a]/95 shadow-[0_18px_60px_rgba(0,8,14,0.6)] backdrop-blur-xl">
        <header className="flex shrink-0 items-center justify-between gap-3 border-b border-[#1b3d6b] px-4 py-3">
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#7dd3fc]">
              Report preview
            </p>
            <p className="truncate text-[13px] text-[#b6c9e2]">
              {report?.title ?? "Loading your report…"}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <Link
              className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] px-3 py-1.5 text-[12px] font-medium text-[#b6c9e2] transition-colors hover:bg-[#10294f] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
              href={`/reports/${encodeURIComponent(reportId)}`}
            >
              <span aria-hidden="true" className="ws-icon text-[15px]">
                open_in_new
              </span>
              Open full report
            </Link>
            <button
              aria-label="Close report preview"
              className="ws-btn3d ws-btn3d--ghost inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#2a5486] text-[#b6c9e2] transition-colors hover:bg-[#10294f] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
              onClick={onClose}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[17px]">
                close
              </span>
            </button>
          </div>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6">
          {isLoading ? (
            <ReportPreviewLoading />
          ) : failure ? (
            <ErrorState failure={failure} onRetry={onRetry} title="Preview unavailable" />
          ) : report ? (
            <ReportView
              accessToken={accessToken}
              onRegenerated={onRegenerated}
              onSessionExpired={onSessionExpired}
              report={report}
            />
          ) : null}
        </div>
      </div>
    </section>
  );
}

export function ReportPreviewLoading() {
  return (
    <div aria-busy="true" className="flex flex-col gap-4" role="status">
      <span className="text-[12px] text-[#7dd3fc]">Loading report preview…</span>
      <SkeletonBlock className="h-10 w-2/3" />
      <SkeletonBlock className="h-24 w-full" />
      <SkeletonBlock className="h-40 w-full" />
    </div>
  );
}
