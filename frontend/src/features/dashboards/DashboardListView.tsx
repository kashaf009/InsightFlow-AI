"use client";

import React from "react";

import type { DashboardSummary } from "@/lib/api/dashboards";
import type { RequestFailure } from "@/features/workspace/States";

import { EmptyState, ErrorState, SkeletonBlock } from "@/features/workspace/States";

export function DashboardListView({
  dashboards,
  failure,
  loading,
  onCreate,
  onOpen,
  onRetry,
  total,
}: {
  dashboards: DashboardSummary[];
  failure: RequestFailure | null;
  loading: boolean;
  onCreate: () => void;
  onOpen: (dashboardId: string) => void;
  onRetry: () => void;
  total: number;
}) {
  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
        <div className="max-w-2xl">
          <h1 className="font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#1b1c19] sm:text-[38px] sm:leading-[46px]">
            Dashboards
          </h1>
          <p className="mt-1 text-[16px] leading-[26px] text-[#4f6356]">
            Dashboards created by your analyst from persisted metric results. Every widget
            references a stored query, so reloaded values match the analysis.
          </p>
        </div>
        {!loading && !failure && dashboards.length > 0 ? (
          <button
            className="inline-flex items-center gap-2 self-start rounded-lg bg-[#47715b] px-4 py-2.5 text-[14px] font-semibold leading-[22px] text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 md:self-auto"
            onClick={onCreate}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              forum
            </span>
            Create with chat
          </button>
        ) : null}
      </header>

      {loading ? (
        <div
          aria-busy="true"
          aria-label="Loading dashboards"
          className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3"
          role="status"
        >
          {["one", "two", "three"].map((key) => (
            <SkeletonBlock className="h-[210px]" key={key} />
          ))}
        </div>
      ) : null}

      {!loading && failure ? (
        <ErrorState failure={failure} onRetry={onRetry} title="Dashboards unavailable" />
      ) : null}

      {!loading && !failure && dashboards.length === 0 ? (
        <div className="flex flex-col items-center gap-5">
          <EmptyState
            icon="dashboard"
            message="Ask the analyst to create a dashboard after an analysis. The agent builds it from persisted metric results and saves it here."
            title="No dashboards yet"
          />
          <button
            className="inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-4 py-2.5 text-[14px] font-semibold leading-[22px] text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            onClick={onCreate}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              forum
            </span>
            Create with chat
          </button>
        </div>
      ) : null}

      {!loading && !failure && dashboards.length > 0 ? (
        <section aria-label="Saved dashboards" className="flex flex-col gap-4">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
              Saved dashboards
            </h2>
            <span className="rounded bg-[#efeee8] px-2 py-1 text-[12px] text-[#4f6356]">
              {total} {total === 1 ? "dashboard" : "dashboards"}
            </span>
          </div>
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3">
            {dashboards.map((dashboard) => (
              <DashboardCard
                dashboard={dashboard}
                key={dashboard.id}
                onOpen={() => onOpen(dashboard.id)}
              />
            ))}
          </div>
          {total > dashboards.length ? (
            <p className="text-[12px] text-[#717973]">
              Showing {dashboards.length} of {total} dashboards.
            </p>
          ) : null}
        </section>
      ) : null}

      <p className="rounded-xl border border-[#e3e3dd] bg-white/60 p-4 text-[12px] leading-5 text-[#717973]">
        Dashboard widgets never recompute in the browser. Values, units, warnings, and
        unavailable reasons are resolved from persisted analysis results by FastAPI.
      </p>
    </div>
  );
}

function DashboardCard({
  dashboard,
  onOpen,
}: {
  dashboard: DashboardSummary;
  onOpen: () => void;
}) {
  return (
    <article className="flex min-h-[210px] flex-col justify-between rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] transition-shadow hover:shadow-md">
      <div>
        <div className="flex items-start justify-between gap-3">
          <span className="rounded bg-[#d2e8d8] px-2 py-0.5 text-[12px] font-medium text-[#2f5844]">
            {dashboard.widget_count} {dashboard.widget_count === 1 ? "widget" : "widgets"}
          </span>
          <span className="text-[12px] text-[#717973]">
            Updated {formatUpdated(dashboard.updated_at)}
          </span>
        </div>
        <h3 className="mt-3 break-words font-display text-[20px] leading-7 text-[#1b1c19]">
          {dashboard.title}
        </h3>
        <p className="mt-1 text-[12px] leading-4 text-[#717973]">
          Source: {dashboard.dataset_name}
        </p>
      </div>
      <div className="mt-5 flex items-center justify-between border-t border-[#e3e3dd] pt-4">
        <span className="text-[12px] text-[#717973]">Spec v1</span>
        <button
          className="inline-flex items-center gap-1 text-[14px] font-semibold text-[#2f5844] transition-colors hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
          onClick={onOpen}
          type="button"
        >
          Open dashboard
          <span aria-hidden="true" className="home-icon text-[16px]">
            arrow_forward
          </span>
        </button>
      </div>
    </article>
  );
}

function formatUpdated(value: string): string {
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    month: "short",
    year: "numeric",
  }).format(new Date(value));
}
