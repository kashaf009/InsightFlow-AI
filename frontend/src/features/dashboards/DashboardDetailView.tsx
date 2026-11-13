"use client";

import Link from "next/link";
import React from "react";

import type { DashboardDetail } from "@/lib/api/dashboards";
import { WorkspaceEmblem3D } from "@/features/workspace/WorkspaceEmblem3D";
import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";
import type { RequestFailure } from "@/features/workspace/States";

import {
  DashboardChartCard,
  DashboardKpiCard,
  DashboardTableCard,
} from "./DashboardSavedWidget";
import {
  filterSummary,
  formatDashboardCount,
  formatDashboardTimestamp,
  summarizeDashboard,
} from "./dashboard-detail-model";
import type { DashboardMetadata } from "./dashboard-detail-model";
import { DashboardPresentationView } from "./presentation/DashboardPresentationView";

export function DashboardDetailView({
  actionError,
  detail,
  isRegenerating = false,
  onDismissActionError,
  onRegenerate,
}: {
  actionError?: RequestFailure | null;
  detail: DashboardDetail;
  isRegenerating?: boolean;
  onDismissActionError?: () => void;
  onRegenerate?: () => void;
}) {
  const metadata = summarizeDashboard(detail);
  const dashboardsHref = "/dashboards";
  const chatHref = "/chat";

  return (
    <WorkspaceShell activeSection="dashboards">
      <div className="mx-auto flex w-full max-w-[1180px] flex-col gap-8 px-5 py-8 sm:px-6 lg:gap-10 lg:px-10 lg:py-12">
        <header
          className="flex flex-col gap-6 border-b border-[#1b3d6b] pb-8"
          data-ws-reveal
        >
          <nav
            aria-label="Breadcrumb"
            className="flex flex-wrap items-center gap-2 text-[12px] text-[#7f9ab9]"
          >
            <Link
              className="transition-colors hover:text-[#eef7ff]"
              href={dashboardsHref}
            >
              Dashboards
            </Link>
            <span aria-hidden="true" className="text-[#2a5486]">
              /
            </span>
            <span className="font-medium text-[#eef7ff]">{detail.title}</span>
          </nav>

          <div className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
            <div className="flex min-w-0 items-start gap-4">
              <WorkspaceEmblem3D className="ws-emblem--header" variant="dashboard" />
              <div className="flex min-w-0 flex-col gap-2">
                <div className="flex flex-wrap items-center gap-3">
                  <h1 className="break-words font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#eef7ff] sm:text-[38px] sm:leading-[46px]">
                    {detail.title}
                  </h1>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#0f3a63] px-2 py-0.5 text-[12px] font-medium text-[#7dd3fc]">
                    <span
                      aria-hidden="true"
                      className="h-1.5 w-1.5 rounded-full bg-[#7dd3fc]"
                    />
                    Stored results
                  </span>
                  {metadata.unavailableCount > 0 ? (
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#2a1119] px-2 py-0.5 text-[12px] font-medium text-[#fca5a5]">
                      {metadata.unavailableCount} unavailable
                    </span>
                  ) : null}
                </div>
                <p className="text-[13px] leading-5 text-[#93aac8]">
                  {detail.dataset_name} · Dataset {metadata.datasetVersionText} ·{" "}
                  {metadata.dateRangeText} · Updated{" "}
                  {formatDashboardTimestamp(detail.updated_at)}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Link
                className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium leading-5 text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                href={dashboardsHref}
              >
                <span aria-hidden="true" className="ws-icon text-[17px]">
                  arrow_back
                </span>
                All dashboards
              </Link>
              <Link
                className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium leading-5 text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                href={chatHref}
              >
                <span aria-hidden="true" className="ws-icon text-[17px]">
                  forum
                </span>
                Ask follow-up
              </Link>
              {onRegenerate ? (
                <button
                  className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium leading-5 text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={isRegenerating}
                  onClick={onRegenerate}
                  type="button"
                >
                  <span aria-hidden="true" className="ws-icon text-[17px]">
                    refresh
                  </span>
                  {isRegenerating ? "Regenerating…" : "Regenerate"}
                </button>
              ) : null}
              <Link
                className="ws-btn3d ws-btn3d--primary inline-flex items-center gap-1.5 rounded-lg bg-[#38bdf8] px-4 py-2 text-[13px] font-semibold leading-5 text-[#03202a] shadow-sm transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                href={chatHref}
              >
                <span aria-hidden="true" className="ws-icon text-[17px]">
                  forum
                </span>
                Continue in chat
              </Link>
            </div>
          </div>
        </header>

        {actionError ? (
          <div
            aria-live="assertive"
            className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-[#3a1620] bg-[#071733]/85 px-4 py-3 text-[13px] text-[#fca5a5]"
            role="alert"
          >
            <div>
              <p className="font-medium">{actionError.message}</p>
              {actionError.nextStep ? (
                <p className="mt-1 text-[#b6c9e2]">{actionError.nextStep}</p>
              ) : null}
            </div>
            {onDismissActionError ? (
              <button
                aria-label="Dismiss error"
                className="rounded p-1 text-[#fca5a5] hover:bg-[#2a1119] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                onClick={onDismissActionError}
                type="button"
              >
                <span aria-hidden="true" className="ws-icon text-[18px]">
                  close
                </span>
              </button>
            ) : null}
          </div>
        ) : null}

        <section
          aria-label="Dashboard details"
          className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 shadow-[0_1px_3px_rgba(0,8,14,0.35)] sm:p-6"
          data-ws-reveal
        >
          <dl className="grid grid-cols-2 gap-x-6 gap-y-5 text-[12px] sm:grid-cols-3 lg:grid-cols-4">
            <Detail label="Dataset" value={detail.dataset_name} />
            <Detail label="Dataset version" value={metadata.datasetVersionText} />
            <Detail label="Metric version" value={metadata.metricVersionText} />
            <Detail label="Anchor date" value={metadata.anchorDateText} />
            <Detail label="Date range" value={metadata.dateRangeText} />
            <Detail label="Rows analysed" value={metadata.rowCountText} />
            <Detail label="Returns policy" value={metadata.returnsPolicyText} />
            <Detail label="Computed at" value={metadata.computedAtText} />
          </dl>
          <p className="mt-5 border-t border-[#1b3d6b] pt-4 text-[12px] leading-5 text-[#7f9ab9]">
            {formatDashboardCount(detail.widgets.length)}{" "}
            {detail.widgets.length === 1 ? "widget" : "widgets"} resolved from persisted
            analysis results. Reloading cannot change these values.
          </p>
        </section>

        {detail.presentation && detail.widgets.length > 0 ? (
          <DashboardPresentationView presentation={detail.presentation} />
        ) : (
          <LegacyDashboardBody detail={detail} metadata={metadata} />
        )}
      </div>
    </WorkspaceShell>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
        {label}
      </dt>
      <dd className="mt-1 leading-5 text-[#eef7ff]">{value}</dd>
    </div>
  );
}

function LegacyDashboardBody({
  detail,
  metadata,
}: {
  detail: DashboardDetail;
  metadata: DashboardMetadata;
}) {
  const chatHref = "/chat";
  const hasNotes =
    metadata.filters.length > 0 ||
    metadata.warnings.length > 0 ||
    metadata.assumptions.length > 0;

  return (
    <div className="flex flex-col gap-8">
      {hasNotes ? (
        <section
          aria-label="Filters and stored notes"
          className="grid grid-cols-1 gap-6 lg:grid-cols-2"
          data-ws-reveal
        >
          <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
            <h2 className="font-display text-[19px] leading-6 text-[#eef7ff]">
              Active filters
            </h2>
            {metadata.filters.length === 0 ? (
              <p className="mt-2 text-[13px] leading-5 text-[#7f9ab9]">
                No filters were stored with these results.
              </p>
            ) : (
              <ul className="mt-3 flex flex-wrap gap-2">
                {metadata.filters.map((filter) => (
                  <li
                    className="rounded-full bg-[#0a1e3e] px-3 py-1 text-[12px] text-[#b6c9e2]"
                    key={filter.field}
                  >
                    {filterSummary(filter)}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
            <h2 className="font-display text-[19px] leading-6 text-[#eef7ff]">
              Stored notes
            </h2>
            {metadata.warnings.length > 0 ? (
              <ul className="mt-3 flex flex-col gap-2">
                {metadata.warnings.map((warning) => (
                  <li
                    className="rounded-lg bg-[#0a1e3e] p-3 text-[12px] leading-5 text-[#b6c9e2]"
                    key={`${warning.code}-${warning.message}`}
                  >
                    <span className="font-mono text-[11px] text-[#fca5a5]">
                      {warning.code}
                    </span>{" "}
                    {warning.message} ({warning.count} occurrences across{" "}
                    {warning.widgets.join(", ")})
                  </li>
                ))}
              </ul>
            ) : null}
            {metadata.assumptions.length > 0 ? (
              <ul className="mt-3 flex list-disc flex-col gap-1 pl-4 text-[12px] leading-5 text-[#b6c9e2]">
                {metadata.assumptions.map((assumption) => (
                  <li key={assumption}>{assumption}</li>
                ))}
              </ul>
            ) : null}
            {metadata.warnings.length === 0 && metadata.assumptions.length === 0 ? (
              <p className="mt-2 text-[13px] leading-5 text-[#7f9ab9]">
                No warnings or assumptions were stored with these results.
              </p>
            ) : null}
          </div>
        </section>
      ) : null}

      {detail.widgets.length === 0 ? (
        <section
          className="rounded-xl border border-dashed border-[#2a5486] bg-[#071733]/85 px-6 py-12 text-center"
          data-ws-reveal
        >
          <h2 className="font-display text-[22px] leading-7 text-[#eef7ff]">
            This dashboard has no widgets
          </h2>
          <p className="mx-auto mt-1 max-w-md text-[13px] leading-5 text-[#b6c9e2]">
            Ask the analyst to rebuild this dashboard from stored metric results.
          </p>
          <Link
            className="ws-btn3d ws-btn3d--primary mt-4 inline-flex items-center gap-1.5 rounded-lg bg-[#38bdf8] px-4 py-2 text-[13px] font-semibold leading-5 text-[#03202a] shadow-sm transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
            href={chatHref}
          >
            Continue in chat
          </Link>
        </section>
      ) : null}

      {metadata.kpiWidgets.length > 0 ? (
        <section
          aria-label="Key indicators"
          className="flex flex-col gap-4"
          data-ws-reveal
        >
          <h2 className="font-display text-[22px] leading-7 text-[#eef7ff]">
            Key indicators
          </h2>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
            {metadata.kpiWidgets.map((widget) => (
              <DashboardKpiCard key={widget.widget_id} widget={widget} />
            ))}
          </div>
        </section>
      ) : null}

      {metadata.otherWidgets.length > 0 ? (
        <section
          aria-label="Dashboard widgets"
          className="flex flex-col gap-4"
          data-ws-reveal
        >
          <h2 className="font-display text-[22px] leading-7 text-[#eef7ff]">
            Trends and detail
          </h2>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {metadata.otherWidgets.map((widget) =>
              widget.widget_type === "table" ? (
                <div className="lg:col-span-2" key={widget.widget_id}>
                  <DashboardTableCard widget={widget} />
                </div>
              ) : (
                <DashboardChartCard key={widget.widget_id} widget={widget} />
              ),
            )}
          </div>
        </section>
      ) : null}

      <p className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-4 text-[12px] leading-5 text-[#7f9ab9]">
        Charts and tables are views over persisted analysis results only. A missing metric
        shows its stored reason, never a replacement value.
      </p>
    </div>
  );
}
