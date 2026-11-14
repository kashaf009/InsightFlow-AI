"use client";

import Link from "next/link";
import React, { useState } from "react";

import {
  downloadReportPdf,
  downloadReportXlsx,
  regenerateReport,
  type ReportDetail,
  type ReportKpiItem,
} from "@/lib/api/reports";
import { WorkspaceEmblem3D } from "@/features/workspace/WorkspaceEmblem3D";

import { ReportDocumentView } from "./ReportDocumentView";

export function ReportView({
  accessToken,
  onSessionExpired,
  report,
  onRegenerated,
}: {
  accessToken: string;
  onSessionExpired: () => void;
  report: ReportDetail;
  onRegenerated: (report: ReportDetail) => void;
}) {
  const [isBusy, setIsBusy] = useState<"pdf" | "xlsx" | "regenerate" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const content = report.content;
  const document = content.document;

  async function handlePdf() {
    setIsBusy("pdf");
    setError(null);
    try {
      await downloadReportPdf(accessToken, report.id, content.title);
    } catch (caught) {
      if (caught instanceof Error && caught.message.includes("401")) {
        onSessionExpired();
        return;
      }
      setError("The PDF could not be downloaded. Try again.");
    } finally {
      setIsBusy(null);
    }
  }

  async function handleXlsx() {
    setIsBusy("xlsx");
    setError(null);
    try {
      await downloadReportXlsx(accessToken, report.id, content.title);
    } catch (caught) {
      if (caught instanceof Error && caught.message.includes("401")) {
        onSessionExpired();
        return;
      }
      setError("The workbook could not be downloaded. Try again.");
    } finally {
      setIsBusy(null);
    }
  }

  async function handleRegenerate() {
    setIsBusy("regenerate");
    setError(null);
    try {
      const next = await regenerateReport(accessToken, report.id);
      onRegenerated(next);
    } catch (caught) {
      if (caught instanceof Error && caught.message.includes("401")) {
        onSessionExpired();
        return;
      }
      setError("The report could not be regenerated. Try again.");
    } finally {
      setIsBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-8 lg:gap-10">
      <header
        className="flex flex-col gap-6 border-b border-[#1b3d6b] pb-8"
        data-ws-reveal
      >
        <div className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
          <div className="flex min-w-0 items-start gap-4">
            <WorkspaceEmblem3D className="ws-emblem--header" variant="report" />
            <div className="flex min-w-0 flex-col gap-2">
              <div className="flex flex-wrap items-center gap-2 text-[12px] font-medium uppercase tracking-[0.08em] text-[#93aac8]">
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 rounded-full bg-[#7dd3fc]"
                />
                Persisted analysis report · v{content.content_version}
              </div>
              {document ? (
                <>
                  <h1 className="sr-only">{content.title}</h1>
                  <p className="max-w-2xl text-[14px] leading-6 text-[#b6c9e2]">
                    Professional report with cover, dataset overview, KPI performance,
                    evidence-backed insights, risks, recommendations and an appendix.
                    Every figure is identical to the dashboard.
                  </p>
                </>
              ) : (
                <>
                  <h1 className="break-words font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#eef7ff] sm:text-[38px] sm:leading-[46px]">
                    {content.title}
                  </h1>
                  <p className="max-w-2xl text-[16px] leading-[26px] text-[#93aac8]">
                    {content.executive_summary}
                  </p>
                  <p className="flex flex-wrap items-center gap-2 text-[12px] leading-4 text-[#7f9ab9]">
                    <span>Generated {formatTimestamp(content.generated_at)}</span>
                    <span aria-hidden="true" className="text-[#2a5486]">
                      ·
                    </span>
                    <span>Dataset {content.dataset_name}</span>
                  </p>
                </>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium leading-5 text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
              href="/reports"
            >
              <span aria-hidden="true" className="ws-icon text-[17px]">
                arrow_back
              </span>
              All reports
            </Link>
            {content.dashboard_id ? (
              <Link
                className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium leading-5 text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                href={`/dashboards/${encodeURIComponent(content.dashboard_id)}`}
              >
                <span aria-hidden="true" className="ws-icon text-[17px]">
                  dashboard
                </span>
                Open dashboard
              </Link>
            ) : null}
            <button
              className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium leading-5 text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:opacity-60"
              disabled={isBusy !== null}
              onClick={() => void handleRegenerate()}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[17px]">
                refresh
              </span>
              {isBusy === "regenerate" ? "Regenerating…" : "Regenerate"}
            </button>
            <button
              className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium leading-5 text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:opacity-60"
              disabled={isBusy !== null}
              onClick={() => void handleXlsx()}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[17px]">
                table_view
              </span>
              {isBusy === "xlsx" ? "Preparing…" : "Download Excel"}
            </button>
            <button
              className="ws-btn3d ws-btn3d--primary inline-flex items-center gap-1.5 rounded-lg bg-[#38bdf8] px-4 py-2 text-[13px] font-semibold leading-5 text-[#03202a] shadow-sm transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:opacity-60"
              disabled={isBusy !== null}
              onClick={() => void handlePdf()}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[17px]">
                download
              </span>
              {isBusy === "pdf" ? "Preparing…" : "Download PDF"}
            </button>
          </div>
        </div>
        {error ? (
          <p
            aria-live="assertive"
            className="rounded-lg border border-[#3a1620] bg-[#071733]/85 px-4 py-3 text-[13px] text-[#fca5a5]"
            role="alert"
          >
            {error}
          </p>
        ) : null}
      </header>

      {document ? (
        <ReportDocumentView document={document} />
      ) : (
        <>
          {content.kpis.length > 0 ? (
            <section
              aria-label="Report key indicators"
              className="flex flex-col gap-4"
              data-ws-reveal
            >
              <h2 className="font-display text-[22px] leading-7 text-[#eef7ff]">
                Key indicators
              </h2>
              <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
                {content.kpis.map((kpi) => (
                  <KpiCard key={`${kpi.metric}-${kpi.label}`} kpi={kpi} />
                ))}
              </div>
            </section>
          ) : null}

          <section aria-label="Report sections" className="flex flex-col gap-5">
            {content.sections.map((section) => (
              <article
                className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 shadow-[0_1px_3px_rgba(0,8,14,0.35)] sm:p-6"
                data-ws-reveal
                key={section.key}
              >
                <h2 className="font-display text-[21px] leading-7 text-[#eef7ff]">
                  {section.title}
                </h2>
                {section.paragraphs.map((paragraph) => (
                  <p
                    className="mt-2 text-[14px] leading-6 text-[#b6c9e2]"
                    key={paragraph}
                  >
                    {paragraph}
                  </p>
                ))}
                {section.bullets.length > 0 ? (
                  <ul className="mt-3 flex flex-col gap-2">
                    {section.bullets.map((bullet) => (
                      <li
                        className="flex items-start gap-2 text-[14px] leading-6 text-[#b6c9e2]"
                        key={bullet}
                      >
                        <span
                          aria-hidden="true"
                          className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#38bdf8]"
                        />
                        <span>{bullet}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </article>
            ))}
          </section>

          {content.limitations.length > 0 ? (
            <section
              aria-label="Limitations"
              className="rounded-xl border border-[#1b3d6b] bg-[#0a1e3e] p-5 sm:p-6"
              data-ws-reveal
            >
              <h2 className="font-display text-[20px] leading-7 text-[#eef7ff]">
                Limitations
              </h2>
              <ul className="mt-2 flex flex-col gap-2">
                {content.limitations.map((limitation) => (
                  <li
                    className="flex items-start gap-2 text-[13px] leading-5 text-[#93aac8]"
                    key={limitation}
                  >
                    <span
                      aria-hidden="true"
                      className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#7f9ab9]"
                    />
                    <span>{limitation}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      )}
    </div>
  );
}

function KpiCard({ kpi }: { kpi: ReportKpiItem }) {
  return (
    <article
      className="ws-card rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 shadow-[0_1px_3px_rgba(0,8,14,0.35)]"
      data-ws-reveal
      data-ws-tilt
    >
      <p className="text-[12px] font-medium uppercase tracking-[0.08em] text-[#7f9ab9]">
        {kpi.label}
      </p>
      <p className="mt-2 font-display text-[28px] leading-9 text-[#eef7ff]">
        {kpi.available ? formatKpi(kpi) : "Unavailable"}
      </p>
      {kpi.available && kpi.comparison_label ? (
        <p className="mt-1 text-[12px] leading-4 text-[#93aac8]">
          {kpi.delta_percent === null
            ? kpi.comparison_label
            : `${kpi.delta_percent > 0 ? "+" : ""}${kpi.delta_percent.toFixed(1)}% · ${kpi.comparison_label}`}
        </p>
      ) : null}
      {kpi.available && kpi.explanation ? (
        <p className="mt-2 text-[12px] leading-5 text-[#b6c9e2]">{kpi.explanation}</p>
      ) : null}
      {!kpi.available && kpi.reason ? (
        <p className="mt-1 text-[12px] leading-4 text-[#7f9ab9]">{kpi.reason}</p>
      ) : null}
    </article>
  );
}

function formatKpi(kpi: ReportKpiItem): string {
  if (kpi.formatted) return kpi.formatted;
  if (kpi.value === null) return "Unavailable";
  if (kpi.unit === "currency") {
    return kpi.value.toLocaleString("en-US", {
      maximumFractionDigits: 2,
      minimumFractionDigits: 2,
    });
  }
  if (kpi.unit === "currency_per_order") {
    return `${kpi.value.toLocaleString("en-US", {
      maximumFractionDigits: 2,
      minimumFractionDigits: 2,
    })} per order`;
  }
  if (kpi.unit === "units") {
    return `${kpi.value.toLocaleString("en-US", { maximumFractionDigits: 0 })} units`;
  }
  if (kpi.unit === "orders") {
    return `${kpi.value.toLocaleString("en-US", { maximumFractionDigits: 0 })} orders`;
  }
  return kpi.value.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}
