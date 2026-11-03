"use client";

import Link from "next/link";
import React, { useRef, useState } from "react";

import type { Recommendation } from "@/lib/api/analyses";
import type { Report } from "@/lib/api/reports";

import { ExportDialog } from "./ExportDialog";
import {
  summarizeRecommendations,
  summarizeReport,
  type ReportKpiCard,
} from "./report-model";

export function ReportView({
  accessToken,
  onSessionExpired,
  projectId,
  report,
}: {
  accessToken: string;
  onSessionExpired: () => void;
  projectId: string;
  report: Report;
}) {
  const summary = summarizeReport(report);
  const dashboardHref = `/dashboards/${encodeURIComponent(report.dashboard_id)}`;
  const exportButtonRef = useRef<HTMLButtonElement>(null);
  const [isExportOpen, setIsExportOpen] = useState(false);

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
              Dashboard report · v{report.report_version}
            </div>
            <h1 className="break-words font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#1b1c19] sm:text-[38px] sm:leading-[46px]">
              {report.dashboard_title}
            </h1>
            <p className="max-w-2xl text-[16px] leading-[26px] text-[#4f6356]">
              A deterministic summary of {report.dataset_name} built from persisted
              analysis results and the stored quality profile.
            </p>
            <p className="flex flex-wrap items-center gap-2 text-[12px] leading-4 text-[#717973]">
              <span>Compiled {summary.generatedAtText}</span>
              <span aria-hidden="true" className="text-[#c1c8c1]">
                ·
              </span>
              <span>Dataset {summary.datasetVersionText}</span>
              <span aria-hidden="true" className="text-[#c1c8c1]">
                ·
              </span>
              <span>Metric {summary.metricVersionText}</span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-medium leading-5 text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              href={dashboardHref}
            >
              <span aria-hidden="true" className="home-icon text-[17px]">
                dashboard
              </span>
              Open dashboard
            </Link>
            <button
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#47715b] px-4 py-2 text-[13px] font-semibold leading-5 text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              onClick={() => setIsExportOpen(true)}
              ref={exportButtonRef}
              type="button"
            >
              <span aria-hidden="true" className="home-icon text-[17px]">
                ios_share
              </span>
              Export report
            </button>
          </div>
        </div>
      </header>

      <section aria-label="Report key indicators" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
            Key indicators
          </h2>
          <span className="rounded bg-[#efeee8] px-2 py-1 text-[12px] text-[#4f6356]">
            {summary.availableKpiCount} of {summary.kpiCards.length} available
          </span>
        </div>

        {summary.kpiCards.length === 0 ? (
          <p className="rounded-xl border border-[#e3e3dd] bg-white p-6 text-[14px] leading-6 text-[#717973]">
            This dashboard does not contain KPI widgets. Add one in the dashboard builder
            to include a persisted summary here.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
            {summary.kpiCards.map((card) => (
              <ReportKpiSummaryCard card={card} key={`${card.metric}-${card.title}`} />
            ))}
          </div>
        )}
      </section>

      <section aria-label="Quality notes" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
            Quality notes
          </h2>
          <span
            className={`inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-[12px] font-medium ${
              report.quality_notes.status === "available"
                ? "bg-[#d2e8d8] text-[#2f5844]"
                : "border border-[#fadcd9] bg-[#fdf0ee] text-[#932a22]"
            }`}
          >
            {summary.qualityStatusText}
          </span>
        </div>

        <div className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6">
          {report.quality_notes.status === "available" ? (
            <dl className="grid grid-cols-2 gap-x-6 gap-y-5 text-[12px] sm:grid-cols-4">
              <QualityDetail
                label="Rows profiled"
                value={formatCount(report.quality_notes.row_count)}
              />
              <QualityDetail
                label="Columns profiled"
                value={formatCount(report.quality_notes.column_count)}
              />
              <QualityDetail
                label="Missing values"
                value={formatCount(report.quality_notes.missing_value_count)}
                note={formatPercent(report.quality_notes.missing_value_percent)}
              />
              <QualityDetail
                label="Duplicate rows"
                value={formatCount(report.quality_notes.duplicate_row_count)}
              />
            </dl>
          ) : (
            <p className="text-[14px] leading-6 text-[#414943]">
              {report.quality_notes.reason ??
                "No stored quality profile was available for this dataset."}
            </p>
          )}

          <div className="mt-6 flex flex-col gap-5 border-t border-[#e3e3dd] pt-5">
            {report.quality_notes.status === "available" ? (
              <NoteList
                emptyMessage="No profile anomalies were stored for this dataset."
                items={report.quality_notes.anomalies.map((anomaly) => ({
                  code: anomaly.kind,
                  message: anomaly.column
                    ? `${anomaly.column}: ${anomaly.message} (${anomaly.count})`
                    : `${anomaly.message} (${anomaly.count})`,
                }))}
                title="Profile anomalies"
              />
            ) : null}
            <NoteList
              emptyMessage="No metric warnings were stored with these results."
              items={report.quality_notes.warnings.map((warning) => ({
                code: warning.code,
                message: `${warning.message} (${warning.count})`,
              }))}
              title="Stored metric warnings"
            />
            <NoteList
              emptyMessage="No assumptions were stored with these results."
              items={report.quality_notes.assumptions.map((assumption) => ({
                message: assumption,
              }))}
              title="Stored assumptions"
            />
          </div>
        </div>
      </section>

      <section aria-label="Findings" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
            Findings and recommendations
          </h2>
          <span className="rounded border border-[#e3e3dd] bg-[#f5f4ee] px-2 py-0.5 text-[12px] font-medium text-[#414943]">
            {summarizeRecommendations(report).statusText}
          </span>
        </div>
        <ReportFindingsSection report={report} />
      </section>

      <section
        aria-label="Methodology and limitations"
        className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e3e3dd] pb-4">
          <div>
            <h2 className="font-display text-[20px] leading-7 text-[#1b1c19]">
              Methodology &amp; limitations
            </h2>
            <p className="mt-1 text-[12px] leading-4 text-[#717973]">
              Provenance for this report
            </p>
          </div>
          <span className="text-[12px] font-medium text-[#4f6356]">
            Report v{report.report_version}
          </span>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="flex flex-col gap-3 text-[14px] leading-6 text-[#414943] lg:col-span-7">
            <p>
              This report is assembled by FastAPI from persisted dashboard results, the
              stored dataset profile, and the latest verified recommendation set. It does
              not recompute metrics or infer causes.
            </p>
            <p className="text-[#717973]">
              Dashboard widgets resolve to stored analysis result IDs. If a result is no
              longer available, the report marks that KPI as unavailable instead of
              substituting a value.
            </p>
            <div className="rounded-lg bg-[#f5f4ee] p-4 text-[12px] leading-5 text-[#414943]">
              <span className="block font-medium text-[#1b1c19]">Source</span>
              <span>
                {report.dataset_name} · Dataset {summary.datasetVersionText} · Metric{" "}
                {summary.metricVersionText}
              </span>
            </div>
          </div>

          <div className="lg:col-span-5">
            <h3 className="text-[12px] font-medium uppercase tracking-[0.08em] text-[#717973]">
              Limitations
            </h3>
            {report.limitations.length > 0 ? (
              <ul className="mt-2 flex list-disc flex-col gap-2 pl-4 text-[13px] leading-5 text-[#414943]">
                {report.limitations.map((limitation) => (
                  <li key={limitation}>{limitation}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-[13px] leading-5 text-[#717973]">
                No additional limitations were recorded for this report.
              </p>
            )}
          </div>
        </div>
      </section>

      <p className="rounded-xl border border-[#e3e3dd] bg-white/60 p-4 text-[12px] leading-5 text-[#717973]">
        Report values are read from persisted analysis results. Reloading this page cannot
        change the KPI figures, and unavailable values are never replaced.
      </p>

      {isExportOpen ? (
        <ExportDialog
          accessToken={accessToken}
          onClose={() => setIsExportOpen(false)}
          onSessionExpired={onSessionExpired}
          projectId={projectId}
          report={report}
          triggerRef={exportButtonRef}
        />
      ) : null}
    </div>
  );
}

function ReportKpiSummaryCard({ card }: { card: ReportKpiCard }) {
  return (
    <article className="flex min-h-[160px] flex-col justify-between rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="break-words text-[11px] font-medium uppercase tracking-[0.08em] text-[#717973]">
            {card.title}
          </p>
          <p className="mt-1 text-[12px] text-[#4f6356]">
            {card.metric} · {card.unit}
          </p>
        </div>
        <span
          aria-hidden="true"
          className={`h-2 w-2 rounded-full ${
            card.available ? "bg-[#2f5844]" : "bg-[#ba1a1a]"
          }`}
        />
      </div>
      <p
        className={`mt-4 text-[28px] leading-9 tracking-[-0.01em] tabular-nums ${
          card.available ? "text-[#1b1c19]" : "text-[#932a22]"
        }`}
      >
        {card.valueText}
      </p>
      <p className="mt-2 text-[12px] leading-4 text-[#717973]">
        {card.available
          ? "Available · persisted analysis result"
          : (card.reason ?? "The stored result is unavailable.")}
      </p>
    </article>
  );
}

function ReportFindingsSection({ report }: { report: Report }) {
  const summary = summarizeRecommendations(report);
  if (summary.status !== "available") {
    return (
      <div className="rounded-xl border border-[#fadcd9] bg-[#fdf0ee] p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6">
        <p className="text-[14px] leading-6 text-[#414943]">
          {summary.limitations[0] ??
            "No verified recommendations are available for this report."}
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] p-4 text-[12px] leading-5 text-[#414943]">
        <p>
          Verified from analysis {summary.analysisId ?? "—"}
          {summary.analysisRequest ? ` · “${summary.analysisRequest}”` : ""}
        </p>
        <p className="text-[#717973]">Analysis completed {summary.finishedAtText}.</p>
      </div>
      {summary.items.map((recommendation, index) => (
        <ReportRecommendationCard
          key={`${recommendation.title}-${index}`}
          recommendation={recommendation}
        />
      ))}
      {summary.withheldCount > 0 ? (
        <p className="rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] p-3 text-[12px] leading-5 text-[#414943]">
          {summary.withheldCount} recommendation
          {summary.withheldCount === 1 ? " was" : "s were"} withheld.
          {summary.limitations[0] ? ` ${summary.limitations[0]}` : ""}
        </p>
      ) : null}
    </div>
  );
}

function ReportRecommendationCard({
  recommendation,
}: {
  recommendation: Recommendation;
}) {
  return (
    <article className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h3 className="font-display text-[20px] leading-7 text-[#1b1c19]">
          {recommendation.title}
        </h3>
        <span className="rounded bg-[#d2e8d8] px-2 py-1 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#2f5844]">
          {recommendation.confidence} confidence
        </span>
      </div>
      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        <ReportRecommendationDetail
          label="Measured fact"
          text={recommendation.finding.text}
        />
        <ReportRecommendationDetail
          label="Hypothesis"
          text={recommendation.interpretation.text}
        />
        <ReportRecommendationDetail
          label="Suggested next step"
          text={recommendation.action.text}
        />
      </div>
      <div className="mt-4 flex flex-col gap-3 border-t border-[#e3e3dd] pt-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#717973]">
            Evidence references
          </p>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {recommendation.finding.evidence.map((evidence) => (
              <span
                className="rounded bg-[#f5f4ee] px-2 py-1 font-mono text-[11px] text-[#414943]"
                key={evidence.result_id}
              >
                {evidence.label ?? "Result"} · {evidence.result_id}
              </span>
            ))}
          </div>
        </div>
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#717973]">
            Limitations
          </p>
          <ul className="mt-1 flex list-disc flex-col gap-1 pl-4 text-[12px] leading-5 text-[#414943]">
            {recommendation.limitations.map((limitation) => (
              <li key={limitation}>{limitation}</li>
            ))}
          </ul>
        </div>
        <p className="inline-flex w-fit rounded bg-[#efeee8] px-2 py-1 text-[11px] font-semibold text-[#4f6356]">
          Advisory only — requires human approval
        </p>
      </div>
    </article>
  );
}

function ReportRecommendationDetail({ label, text }: { label: string; text: string }) {
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#717973]">
        {label}
      </p>
      <p className="mt-1 text-[13px] leading-5 text-[#414943]">{text}</p>
    </div>
  );
}

function QualityDetail({
  label,
  note,
  value,
}: {
  label: string;
  note?: string | null;
  value: string;
}) {
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#717973]">
        {label}
      </dt>
      <dd className="mt-1 text-[16px] leading-6 tabular-nums text-[#1b1c19]">{value}</dd>
      {note ? <p className="text-[11px] text-[#717973]">{note}</p> : null}
    </div>
  );
}

function NoteList({
  emptyMessage,
  items,
  title,
}: {
  emptyMessage: string;
  items: Array<{ code?: string; message: string }>;
  title: string;
}) {
  return (
    <div>
      <h3 className="text-[12px] font-medium uppercase tracking-[0.08em] text-[#717973]">
        {title}
      </h3>
      {items.length === 0 ? (
        <p className="mt-1 text-[13px] leading-5 text-[#717973]">{emptyMessage}</p>
      ) : (
        <ul className="mt-2 flex flex-col gap-2">
          {items.map((item) => (
            <li
              className="rounded-lg bg-[#f5f4ee] p-3 text-[12px] leading-5 text-[#414943]"
              key={`${item.code ?? "note"}-${item.message}`}
            >
              {item.code ? (
                <span className="font-mono text-[11px] text-[#932a22]">{item.code}</span>
              ) : null}
              {item.code ? " " : null}
              {item.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function formatCount(value: number | null): string {
  if (value === null) return "—";
  return new Intl.NumberFormat("en-US").format(value);
}

function formatPercent(value: number | null): string | null {
  if (value === null) return null;
  return `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 }).format(value)}%`;
}
