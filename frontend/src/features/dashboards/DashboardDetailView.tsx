"use client";

import Link from "next/link";
import React from "react";

import type { DashboardDetail } from "@/lib/api/dashboards";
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
  const hasNotes =
    metadata.filters.length > 0 ||
    metadata.warnings.length > 0 ||
    metadata.assumptions.length > 0;

  return (
    <WorkspaceShell activeSection="dashboards">
      <div className="mx-auto flex w-full max-w-[1180px] flex-col gap-8 px-5 py-8 sm:px-6 lg:gap-10 lg:px-10 lg:py-12">
        <header className="flex flex-col gap-6 border-b border-[#e3e3dd] pb-8">
          <nav
            aria-label="Breadcrumb"
            className="flex flex-wrap items-center gap-2 text-[12px] text-[#717973]"
          >
            <Link
              className="transition-colors hover:text-[#1b1c19]"
              href={dashboardsHref}
            >
              Dashboards
            </Link>
            <span aria-hidden="true" className="text-[#c1c8c1]">
              /
            </span>
            <span className="font-medium text-[#1b1c19]">{detail.title}</span>
          </nav>

          <div className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
            <div className="flex min-w-0 flex-col gap-2">
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="break-words font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#1b1c19] sm:text-[38px] sm:leading-[46px]">
                  {detail.title}
                </h1>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#d2e8d8] px-2 py-0.5 text-[12px] font-medium text-[#2f5844]">
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-1.5 rounded-full bg-[#2f5844]"
                  />
                  Stored results
                </span>
                {metadata.unavailableCount > 0 ? (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#fdf0ee] px-2 py-0.5 text-[12px] font-medium text-[#932a22]">
                    {metadata.unavailableCount} unavailable
                  </span>
                ) : null}
              </div>
              <p className="text-[13px] leading-5 text-[#4f6356]">
                {detail.dataset_name} · Dataset {metadata.datasetVersionText} ·{" "}
                {metadata.dateRangeText} · Updated{" "}
                {formatDashboardTimestamp(detail.updated_at)}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Link
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-medium leading-5 text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                href={dashboardsHref}
              >
                <span aria-hidden="true" className="home-icon text-[17px]">
                  arrow_back
                </span>
                All dashboards
              </Link>
              <Link
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-medium leading-5 text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                href={chatHref}
              >
                <span aria-hidden="true" className="home-icon text-[17px]">
                  forum
                </span>
                Ask follow-up
              </Link>
              {onRegenerate ? (
                <button
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-medium leading-5 text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={isRegenerating}
                  onClick={onRegenerate}
                  type="button"
                >
                  <span aria-hidden="true" className="home-icon text-[17px]">
                    refresh
                  </span>
                  {isRegenerating ? "Regenerating…" : "Regenerate"}
                </button>
              ) : null}
              <Link
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#47715b] px-4 py-2 text-[13px] font-semibold leading-5 text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                href={chatHref}
              >
                <span aria-hidden="true" className="home-icon text-[17px]">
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
            className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-[#ffdad6] bg-white px-4 py-3 text-[13px] text-[#932a22]"
            role="alert"
          >
            <div>
              <p className="font-medium">{actionError.message}</p>
              {actionError.nextStep ? (
                <p className="mt-1 text-[#414943]">{actionError.nextStep}</p>
              ) : null}
            </div>
            {onDismissActionError ? (
              <button
                aria-label="Dismiss error"
                className="rounded p-1 text-[#932a22] hover:bg-[#fdf0ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                onClick={onDismissActionError}
                type="button"
              >
                <span aria-hidden="true" className="home-icon text-[18px]">
                  close
                </span>
              </button>
            ) : null}
          </div>
        ) : null}

        <section
          aria-label="Dashboard details"
          className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6"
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
          <p className="mt-5 border-t border-[#e3e3dd] pt-4 text-[12px] leading-5 text-[#717973]">
            {formatDashboardCount(detail.widgets.length)}{" "}
            {detail.widgets.length === 1 ? "widget" : "widgets"} resolved from persisted
            analysis results. Reloading cannot change these values.
          </p>
        </section>

        {hasNotes ? (
          <section
            aria-label="Filters and stored notes"
            className="grid grid-cols-1 gap-6 lg:grid-cols-2"
          >
            <div className="rounded-xl border border-[#e3e3dd] bg-white p-5 sm:p-6">
              <h2 className="font-display text-[19px] leading-6 text-[#1b1c19]">
                Active filters
              </h2>
              {metadata.filters.length === 0 ? (
                <p className="mt-2 text-[13px] leading-5 text-[#717973]">
                  No filters were stored with these results.
                </p>
              ) : (
                <ul className="mt-3 flex flex-wrap gap-2">
                  {metadata.filters.map((filter) => (
                    <li
                      className="rounded-full bg-[#f5f4ee] px-3 py-1 text-[12px] text-[#414943]"
                      key={filter.field}
                    >
                      {filterSummary(filter)}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-xl border border-[#e3e3dd] bg-white p-5 sm:p-6">
              <h2 className="font-display text-[19px] leading-6 text-[#1b1c19]">
                Stored notes
              </h2>
              {metadata.warnings.length > 0 ? (
                <ul className="mt-3 flex flex-col gap-2">
                  {metadata.warnings.map((warning) => (
                    <li
                      className="rounded-lg bg-[#f5f4ee] p-3 text-[12px] leading-5 text-[#414943]"
                      key={`${warning.code}-${warning.message}`}
                    >
                      <span className="font-mono text-[11px] text-[#932a22]">
                        {warning.code}
                      </span>{" "}
                      {warning.message} ({warning.count} occurrences across{" "}
                      {warning.widgets.join(", ")})
                    </li>
                  ))}
                </ul>
              ) : null}
              {metadata.assumptions.length > 0 ? (
                <ul className="mt-3 flex list-disc flex-col gap-1 pl-4 text-[12px] leading-5 text-[#414943]">
                  {metadata.assumptions.map((assumption) => (
                    <li key={assumption}>{assumption}</li>
                  ))}
                </ul>
              ) : null}
              {metadata.warnings.length === 0 && metadata.assumptions.length === 0 ? (
                <p className="mt-2 text-[13px] leading-5 text-[#717973]">
                  No warnings or assumptions were stored with these results.
                </p>
              ) : null}
            </div>
          </section>
        ) : null}

        {detail.widgets.length === 0 ? (
          <section className="rounded-xl border border-dashed border-[#c1c8c1] bg-white/60 px-6 py-12 text-center">
            <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
              This dashboard has no widgets
            </h2>
            <p className="mx-auto mt-1 max-w-md text-[13px] leading-5 text-[#414943]">
              Ask the analyst to rebuild this dashboard from stored metric results.
            </p>
            <Link
              className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-[#47715b] px-4 py-2 text-[13px] font-semibold leading-5 text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              href={chatHref}
            >
              Continue in chat
            </Link>
          </section>
        ) : null}

        {metadata.kpiWidgets.length > 0 ? (
          <section aria-label="Key indicators" className="flex flex-col gap-4">
            <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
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
          <section aria-label="Dashboard widgets" className="flex flex-col gap-4">
            <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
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

        <p className="rounded-xl border border-[#e3e3dd] bg-white/60 p-4 text-[12px] leading-5 text-[#717973]">
          Charts and tables are views over persisted analysis results only. A missing
          metric shows its stored reason, never a replacement value.
        </p>
      </div>
    </WorkspaceShell>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#717973]">
        {label}
      </dt>
      <dd className="mt-1 leading-5 text-[#1b1c19]">{value}</dd>
    </div>
  );
}
