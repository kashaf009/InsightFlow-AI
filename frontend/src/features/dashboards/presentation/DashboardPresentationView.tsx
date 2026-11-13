"use client";

import React from "react";

import type { DashboardPresentation } from "@/lib/api/dashboards";

import { filterSummary, formatDashboardTimestamp } from "../dashboard-detail-model";
import { DashboardDepthField3D } from "./DepthField3D";
import { formatPercent } from "./format";
import { InsightPanel } from "./InsightPanel";
import { KpiStrip, SectionHeading } from "./KpiStrip";
import { SectionBlock } from "./SectionBlock";

const PRIORITY_TONE: Record<string, { border: string; text: string }> = {
  high: { border: "rgba(251, 113, 133, 0.42)", text: "#fda4af" },
  medium: { border: "rgba(252, 211, 77, 0.4)", text: "#fde68a" },
  low: { border: "rgba(165, 180, 252, 0.4)", text: "#c7d2fe" },
};

/**
 * The presentation body: executive band, KPI strip, insights, ordered chart
 * sections, recommendations and the data-quality/method appendix.
 *
 * Everything rendered here comes from `detail.presentation`, which the server
 * derives from persisted results. The legacy widget renderer stays available
 * for dashboards stored before the presentation layer existed.
 */
export function DashboardPresentationView({
  presentation,
}: {
  presentation: DashboardPresentation;
}) {
  const { executive, insights, kpis, method, quality, recommendations, scope, sections } =
    presentation;
  const accent = kpis[0]?.accent ?? "#38bdf8";
  const generated = formatDashboardTimestamp(presentation.generated_at);

  return (
    <div className="flex flex-col gap-8 lg:gap-10">
      <section
        aria-label="Executive summary"
        className="ws-depth-card ws-exec-band"
        data-ws-reveal
      >
        <div className="ws-exec-copy flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="ws-exec-tag">Executive summary</span>
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7f9ab9]">
              {generated === "—" ? "Stored results" : `Generated ${generated}`}
            </span>
          </div>
          <h2 className="max-w-3xl font-display text-[24px] leading-8 text-[#eef7ff] sm:text-[27px] sm:leading-9">
            {executive.headline}
          </h2>
          <div className="max-w-3xl space-y-2">
            {executive.narrative.map((paragraph) => (
              <p className="text-[13px] leading-6 text-[#b6c9e2]" key={paragraph}>
                {paragraph}
              </p>
            ))}
          </div>
          {executive.highlights.length > 0 ? (
            <ul className="flex flex-wrap gap-2" aria-label="Headline values">
              {executive.highlights.map((highlight) => (
                <li className="ws-exec-chip" key={highlight}>
                  {highlight}
                </li>
              ))}
            </ul>
          ) : null}
          <div className="flex flex-wrap gap-x-4 gap-y-1 border-t border-[#1b3d6b] pt-3 text-[11px] leading-5 text-[#7f9ab9]">
            <span>{executive.scope_line}</span>
            {scope.date_ranges.map((range) => (
              <span className="font-mono" key={range}>
                {range}
              </span>
            ))}
            <span>
              {scope.returns_policy === "net" ? "Net of returns" : "Returns excluded"}
            </span>
          </div>
          {scope.filters.length > 0 ? (
            <ul className="flex flex-wrap gap-2" aria-label="Active filters">
              {scope.filters.map((filter) => (
                <li className="ws-exec-chip" key={filter.field}>
                  {filterSummary(filter)}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
        <DashboardDepthField3D accent={accent} className="ws-exec-depth" />
      </section>

      <KpiStrip kpis={kpis} />

      <InsightPanel insights={insights} />

      {sections.map((section) => (
        <SectionBlock currency={scope.currency} key={section.key} section={section} />
      ))}

      {recommendations.length > 0 ? (
        <section aria-label="Recommendations" className="flex flex-col gap-4">
          <SectionHeading
            accent="#fcd34d"
            glyph="checklist"
            subtitle="Advisory next steps tied to the insights above. No financial outcome is promised."
            title="Recommended actions"
          />
          <ol className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {recommendations.map((recommendation) => {
              const tone = PRIORITY_TONE[recommendation.priority] ?? PRIORITY_TONE.low;
              return (
                <li
                  className="ws-depth-card ws-recommendation"
                  data-ws-reveal
                  key={recommendation.id}
                  style={
                    { "--chart-accent": recommendation.accent } as React.CSSProperties
                  }
                >
                  <div className="flex items-center justify-between gap-3">
                    <h3 className="text-[13px] font-medium leading-5 text-[#eef7ff]">
                      {recommendation.title}
                    </h3>
                    <span
                      className="shrink-0 rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-[0.08em]"
                      style={{ borderColor: tone.border, color: tone.text }}
                    >
                      {recommendation.priority}
                    </span>
                  </div>
                  <p className="mt-2 text-[12px] leading-5 text-[#b6c9e2]">
                    {recommendation.detail}
                  </p>
                  <p className="mt-2 font-mono text-[11px] leading-4 text-[#93aac8]">
                    {recommendation.rationale}
                  </p>
                  <p className="mt-2 text-[12px] leading-5 text-[#7dd3fc]">
                    Next: {recommendation.next_step}
                  </p>
                </li>
              );
            })}
          </ol>
        </section>
      ) : null}

      <section
        aria-label="Data quality and method"
        className="grid grid-cols-1 gap-4 lg:grid-cols-2"
        data-ws-reveal
      >
        <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
          <h2 className="font-display text-[19px] leading-6 text-[#eef7ff]">
            Data quality
          </h2>
          <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-[12px]">
            <Quality
              label="Rows analysed"
              value={quality.row_count.toLocaleString("en-US")}
            />
            <Quality
              label="Columns"
              value={
                quality.column_count === null
                  ? "Not profiled"
                  : quality.column_count.toLocaleString("en-US")
              }
            />
            <Quality
              label="Missing cells"
              value={
                quality.missing_value_percent === null
                  ? "Not profiled"
                  : formatPercent(quality.missing_value_percent)
              }
            />
            <Quality
              label="Duplicate rows"
              value={
                quality.duplicate_row_count === null
                  ? "Not profiled"
                  : quality.duplicate_row_count.toLocaleString("en-US")
              }
            />
            <Quality
              label="Anomalies"
              value={quality.anomaly_count.toLocaleString("en-US")}
            />
            <Quality
              label="Unavailable KPIs"
              value={quality.unavailable_metrics.toLocaleString("en-US")}
            />
          </dl>
          <p className="mt-4 border-t border-[#1b3d6b] pt-3 text-[12px] leading-5 text-[#93aac8]">
            {quality.note}
          </p>
          {quality.warnings.length > 0 ? (
            <ul className="mt-3 flex flex-col gap-1.5">
              {quality.warnings.map((warning) => (
                <li
                  className="rounded-lg bg-[#0a1e3e] px-3 py-2 font-mono text-[11px] leading-4 text-[#b6c9e2]"
                  key={warning}
                >
                  {warning}
                </li>
              ))}
            </ul>
          ) : null}
        </div>

        <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
          <h2 className="font-display text-[19px] leading-6 text-[#eef7ff]">
            Method and assumptions
          </h2>
          {method.assumptions.length > 0 ? (
            <ul className="mt-3 flex list-disc flex-col gap-1 pl-4 text-[12px] leading-5 text-[#b6c9e2]">
              {method.assumptions.map((assumption) => (
                <li key={assumption}>{assumption}</li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-[12px] leading-5 text-[#7f9ab9]">
              No assumptions were stored with these results.
            </p>
          )}
          <ul className="mt-3 flex list-disc flex-col gap-1 pl-4 text-[12px] leading-5 text-[#93aac8]">
            {method.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
          <p className="mt-4 border-t border-[#1b3d6b] pt-3 text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
            Charts not shown
          </p>
          <ul className="mt-2 flex flex-col gap-1 text-[11px] leading-4 text-[#7f9ab9]">
            {method.excluded_charts.map((chart) => (
              <li key={chart}>{chart}</li>
            ))}
          </ul>
          <p
            className="mt-3 font-mono text-[10px] leading-4 text-[#5f7ba0]"
            title={method.result_ids.join(", ")}
          >
            {method.result_ids.length}{" "}
            {method.result_ids.length === 1 ? "stored result" : "stored results"} ·
            presentation {presentation.presentation_version}
          </p>
        </div>
      </section>

      <p className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-4 text-[12px] leading-5 text-[#7f9ab9]">
        Charts, KPIs and insights are views over persisted analysis results only. A
        missing metric shows its stored reason, never a replacement value. Reloading
        cannot change these figures.
      </p>
    </div>
  );
}

function Quality({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
        {label}
      </dt>
      <dd className="mt-0.5 leading-5 text-[#eef7ff]">{value}</dd>
    </div>
  );
}
