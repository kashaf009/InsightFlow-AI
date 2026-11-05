"use client";

import Link from "next/link";
import React, { useState } from "react";

import {
  downloadReportPdf,
  regenerateReport,
  type ReportDetail,
  type ReportKpiItem,
} from "@/lib/api/reports";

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
  const [isBusy, setIsBusy] = useState<"pdf" | "regenerate" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const content = report.content;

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
      <header className="flex flex-col gap-6 border-b border-[#e3e3dd] pb-8">
        <div className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
          <div className="flex min-w-0 flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2 text-[12px] font-medium uppercase tracking-[0.08em] text-[#4f6356]">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-[#2f5844]"
              />
              Persisted analysis report · v{content.content_version}
            </div>
            <h1 className="break-words font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#1b1c19] sm:text-[38px] sm:leading-[46px]">
              {content.title}
            </h1>
            <p className="max-w-2xl text-[16px] leading-[26px] text-[#4f6356]">
              {content.executive_summary}
            </p>
            <p className="flex flex-wrap items-center gap-2 text-[12px] leading-4 text-[#717973]">
              <span>Generated {formatTimestamp(content.generated_at)}</span>
              <span aria-hidden="true" className="text-[#c1c8c1]">
                ·
              </span>
              <span>Dataset {content.dataset_name}</span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-medium leading-5 text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              href="/reports"
            >
              <span aria-hidden="true" className="home-icon text-[17px]">
                arrow_back
              </span>
              All reports
            </Link>
            {content.dashboard_id ? (
              <Link
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-medium leading-5 text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                href={`/dashboards/${encodeURIComponent(content.dashboard_id)}`}
              >
                <span aria-hidden="true" className="home-icon text-[17px]">
                  dashboard
                </span>
                Open dashboard
              </Link>
            ) : null}
            <button
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-medium leading-5 text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:opacity-60"
              disabled={isBusy !== null}
              onClick={() => void handleRegenerate()}
              type="button"
            >
              <span aria-hidden="true" className="home-icon text-[17px]">
                refresh
              </span>
              {isBusy === "regenerate" ? "Regenerating…" : "Regenerate"}
            </button>
            <button
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#47715b] px-4 py-2 text-[13px] font-semibold leading-5 text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:opacity-60"
              disabled={isBusy !== null}
              onClick={() => void handlePdf()}
              type="button"
            >
              <span aria-hidden="true" className="home-icon text-[17px]">
                download
              </span>
              {isBusy === "pdf" ? "Preparing…" : "Download PDF"}
            </button>
          </div>
        </div>
        {error ? (
          <p
            aria-live="assertive"
            className="rounded-lg border border-[#ffdad6] bg-white px-4 py-3 text-[13px] text-[#932a22]"
            role="alert"
          >
            {error}
          </p>
        ) : null}
      </header>

      {content.kpis.length > 0 ? (
        <section aria-label="Report key indicators" className="flex flex-col gap-4">
          <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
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
            className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6"
            key={section.key}
          >
            <h2 className="font-display text-[21px] leading-7 text-[#1b1c19]">
              {section.title}
            </h2>
            {section.paragraphs.map((paragraph) => (
              <p className="mt-2 text-[14px] leading-6 text-[#414943]" key={paragraph}>
                {paragraph}
              </p>
            ))}
            {section.bullets.length > 0 ? (
              <ul className="mt-3 flex flex-col gap-2">
                {section.bullets.map((bullet) => (
                  <li
                    className="flex items-start gap-2 text-[14px] leading-6 text-[#414943]"
                    key={bullet}
                  >
                    <span
                      aria-hidden="true"
                      className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#47715b]"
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
          className="rounded-xl border border-[#e3e3dd] bg-[#f5f4ee] p-5 sm:p-6"
        >
          <h2 className="font-display text-[20px] leading-7 text-[#1b1c19]">
            Limitations
          </h2>
          <ul className="mt-2 flex flex-col gap-2">
            {content.limitations.map((limitation) => (
              <li
                className="flex items-start gap-2 text-[13px] leading-5 text-[#4f6356]"
                key={limitation}
              >
                <span
                  aria-hidden="true"
                  className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#717973]"
                />
                <span>{limitation}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

function KpiCard({ kpi }: { kpi: ReportKpiItem }) {
  return (
    <article className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
      <p className="text-[12px] font-medium uppercase tracking-[0.08em] text-[#717973]">
        {kpi.label}
      </p>
      <p className="mt-2 font-display text-[28px] leading-9 text-[#1b1c19]">
        {kpi.available ? formatKpi(kpi) : "Unavailable"}
      </p>
      {!kpi.available && kpi.reason ? (
        <p className="mt-1 text-[12px] leading-4 text-[#717973]">{kpi.reason}</p>
      ) : null}
    </article>
  );
}

function formatKpi(kpi: ReportKpiItem): string {
  if (kpi.value === null) return "Unavailable";
  if (kpi.unit === "currency") {
    return `$${kpi.value.toLocaleString("en-US", {
      maximumFractionDigits: 2,
      minimumFractionDigits: 2,
    })}`;
  }
  if (kpi.unit === "currency_per_order") {
    return `$${kpi.value.toLocaleString("en-US", {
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
