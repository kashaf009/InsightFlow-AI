"use client";

import React from "react";

import {
  filterSummary,
  formatDashboardTimestamp,
} from "@/features/dashboards/dashboard-detail-model";
import { ChartCard } from "@/features/dashboards/presentation/ChartCard";
import { severityLabel } from "@/features/dashboards/presentation/format";
import { InsightPanel } from "@/features/dashboards/presentation/InsightPanel";
import { KpiStrip, SectionHeading } from "@/features/dashboards/presentation/KpiStrip";
import type {
  ReportAppendix,
  ReportDocument,
  ReportProvenance,
  ReportRecommendation,
  ReportSectionContent,
  ReportSignal,
} from "@/lib/api/reports";

const PRIORITY_TONE: Record<string, { border: string; text: string }> = {
  high: { border: "rgba(251, 113, 133, 0.42)", text: "#fda4af" },
  medium: { border: "rgba(252, 211, 77, 0.4)", text: "#fde68a" },
  low: { border: "rgba(165, 180, 252, 0.4)", text: "#c7d2fe" },
};

/**
 * The versioned report body: cover, executive summary, dataset overview, KPI
 * performance, ordered analysis sections, insights, risks and opportunities,
 * recommendations, conclusion, appendix and provenance.
 *
 * It renders only what the backend stored in the v2 document. KPI cards, charts
 * and insights reuse the dashboard presentation components so the report and
 * the dashboard cannot drift apart. Reports saved before the document existed
 * keep the legacy renderer in `ReportView`.
 */
export function ReportDocumentView({ document }: { document: ReportDocument }) {
  const currency = document.dataset.currency;

  return (
    <div className="flex flex-col gap-8 lg:gap-10">
      <CoverBand document={document} />
      <ExecutiveSummary document={document} />
      <DatasetOverview document={document} />
      <KpiStrip kpis={document.kpis} />
      {document.sections.map((section) => (
        <ReportSection key={section.key} section={section} currency={currency} />
      ))}
      <InsightPanel insights={document.insights} />
      {document.risks.length > 0 || document.opportunities.length > 0 ? (
        <Signals risks={document.risks} opportunities={document.opportunities} />
      ) : null}
      {document.recommendations.length > 0 ? (
        <Recommendations items={document.recommendations} />
      ) : null}
      {document.conclusion.paragraphs.length > 0 ? (
        <Conclusion paragraphs={document.conclusion.paragraphs} />
      ) : null}
      <Appendix appendix={document.appendix} />
      <Provenance provenance={document.provenance} />
    </div>
  );
}

function CoverBand({ document }: { document: ReportDocument }) {
  const { cover, dataset } = document;
  return (
    <section
      aria-label="Report cover"
      className="ws-depth-card rounded-2xl border border-[#1b3d6b] bg-[#071733]/85 p-6 shadow-[0_1px_3px_rgba(0,8,14,0.35)] sm:p-8"
      data-ws-reveal
      style={{ "--chart-accent": cover.accent } as React.CSSProperties}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="ws-exec-tag">Report cover</span>
        <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7f9ab9]">
          Document v{document.document_version}
        </span>
      </div>
      <h2 className="mt-3 max-w-3xl break-words font-display text-[28px] leading-9 text-[#eef7ff] sm:text-[32px] sm:leading-10">
        {cover.title}
      </h2>
      <p className="mt-2 max-w-3xl text-[15px] leading-6 text-[#93aac8]">
        {cover.subtitle}
      </p>
      <dl className="mt-6 grid grid-cols-1 gap-x-6 gap-y-4 border-t border-[#1b3d6b] pt-5 sm:grid-cols-2 lg:grid-cols-4">
        <Meta label="Prepared by" value={cover.prepared_by} />
        <Meta label="Generated" value={formatDashboardTimestamp(cover.generated_at)} />
        <Meta label="Period" value={cover.period} />
        <Meta label="Domain" value={cover.domain} />
        <Meta label="Dataset" value={cover.dataset_name} />
        <Meta label="Rows analysed" value={dataset.row_count.toLocaleString("en-US")} />
        <Meta
          label="Reporting currency"
          value={dataset.currency ?? "No currency token detected"}
        />
        <Meta
          label="Versions"
          value={
            [
              dataset.dataset_versions.length > 0
                ? `dataset ${dataset.dataset_versions.join(", ")}`
                : null,
              dataset.metric_versions.length > 0
                ? `metric ${dataset.metric_versions.join(", ")}`
                : null,
            ]
              .filter(Boolean)
              .join(" · ") || "Not recorded"
          }
        />
      </dl>
      <p className="mt-5 rounded-lg border border-[#2a5486] bg-[#0a1e3e] px-4 py-3 text-[12px] leading-5 text-[#93aac8]">
        {cover.confidentiality_note}
      </p>
    </section>
  );
}

function ExecutiveSummary({ document }: { document: ReportDocument }) {
  const summary = document.executive_summary;
  return (
    <section aria-label="Executive summary" className="flex flex-col gap-4">
      <SectionHeading
        accent={document.cover.accent}
        glyph="summarize"
        subtitle="A plain-language summary of the persisted results in this report."
        title="Executive summary"
      />
      <div className="ws-depth-card flex flex-col gap-4 rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
        {summary.narrative.length > 0 ? (
          <div className="space-y-2">
            {summary.narrative.map((paragraph) => (
              <p className="text-[14px] leading-6 text-[#b6c9e2]" key={paragraph}>
                {paragraph}
              </p>
            ))}
          </div>
        ) : null}
        {summary.kpi_highlights.length > 0 ? (
          <ul aria-label="Headline values" className="flex flex-wrap gap-2">
            {summary.kpi_highlights.map((highlight) => (
              <li className="ws-exec-chip" key={highlight}>
                {highlight}
              </li>
            ))}
          </ul>
        ) : null}
        {summary.positives.length > 0 || summary.negatives.length > 0 ? (
          <div className="grid grid-cols-1 gap-4 border-t border-[#1b3d6b] pt-4 lg:grid-cols-2">
            <SummaryList
              accent="#34d399"
              empty="No positive signal passed the evidence threshold."
              items={summary.positives}
              title="What improved"
            />
            <SummaryList
              accent="#fb7185"
              empty="No negative signal passed the evidence threshold."
              items={summary.negatives}
              title="What needs attention"
            />
          </div>
        ) : null}
        {summary.recommendations_summary.length > 0 ? (
          <div className="border-t border-[#1b3d6b] pt-4">
            <h3 className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
              Recommended next steps
            </h3>
            <ul className="mt-2 flex flex-col gap-1.5">
              {summary.recommendations_summary.map((item) => (
                <li
                  className="flex items-start gap-2 text-[13px] leading-5 text-[#b6c9e2]"
                  key={item}
                >
                  <span
                    aria-hidden="true"
                    className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#fcd34d]"
                  />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </section>
  );
}

function SummaryList({
  accent,
  empty,
  items,
  title,
}: {
  accent: string;
  empty: string;
  items: string[];
  title: string;
}) {
  return (
    <div>
      <h3
        className="text-[10px] font-semibold uppercase tracking-[0.1em]"
        style={{ color: accent }}
      >
        {title}
      </h3>
      {items.length > 0 ? (
        <ul className="mt-2 flex flex-col gap-1.5">
          {items.map((item) => (
            <li
              className="flex items-start gap-2 text-[13px] leading-5 text-[#b6c9e2]"
              key={item}
            >
              <span
                aria-hidden="true"
                className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full"
                style={{ background: accent }}
              />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 text-[12px] leading-5 text-[#7f9ab9]">{empty}</p>
      )}
    </div>
  );
}

function DatasetOverview({ document }: { document: ReportDocument }) {
  const { dataset } = document;
  return (
    <section aria-label="Dataset overview" className="flex flex-col gap-4">
      <SectionHeading
        accent="#7dd3fc"
        glyph="dataset"
        subtitle="The persisted dataset version every figure in this report is bound to."
        title="Dataset overview"
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[12px]">
            <Quality label="Dataset" value={dataset.name} />
            <Quality label="Date range" value={dataset.date_range} />
            <Quality label="Rows" value={dataset.row_count.toLocaleString("en-US")} />
            <Quality
              label="Columns"
              value={
                dataset.column_count === null
                  ? "Not profiled"
                  : dataset.column_count.toLocaleString("en-US")
              }
            />
            <Quality
              label="Reporting currency"
              value={dataset.currency ?? "No currency token detected"}
            />
            <Quality
              label="Dataset versions"
              value={
                dataset.dataset_versions.length > 0
                  ? dataset.dataset_versions.join(", ")
                  : "Not recorded"
              }
            />
          </dl>
        </div>
        <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
          <h3 className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
            Field mapping
          </h3>
          {dataset.mapping.length > 0 ? (
            <table className="mt-3 w-full border-collapse text-left text-[12px]">
              <caption className="sr-only">Persisted field-to-column mapping</caption>
              <thead>
                <tr>
                  <th
                    className="border-b border-[#1b3d6b] py-2 pr-4 font-mono text-[10px] font-medium uppercase tracking-[0.08em] text-[#7f9ab9]"
                    scope="col"
                  >
                    Field
                  </th>
                  <th
                    className="border-b border-[#1b3d6b] py-2 font-mono text-[10px] font-medium uppercase tracking-[0.08em] text-[#7f9ab9]"
                    scope="col"
                  >
                    Column
                  </th>
                </tr>
              </thead>
              <tbody>
                {dataset.mapping.map((item) => (
                  <tr key={`${item.field}-${item.column}`}>
                    <td className="border-b border-[#122f56] py-2 pr-4 text-[#93aac8]">
                      {item.field}
                    </td>
                    <td className="border-b border-[#122f56] py-2 font-mono text-[#eef7ff]">
                      {item.column}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="mt-2 text-[12px] leading-5 text-[#7f9ab9]">
              No field mapping was stored with this dataset.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}

function ReportSection({
  currency,
  section,
}: {
  currency: string | null;
  section: ReportSectionContent;
}) {
  const accent = section.charts[0]?.chart.accent ?? "#38bdf8";
  return (
    <section
      aria-label={section.title}
      className="flex flex-col gap-4"
      data-section={section.key}
    >
      <SectionHeading
        accent={accent}
        glyph="analytics"
        subtitle={section.subtitle || undefined}
        title={section.title}
        trailing={
          section.charts.length > 0 ? (
            <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7f9ab9]">
              {section.charts.length} {section.charts.length === 1 ? "chart" : "charts"}
            </span>
          ) : undefined
        }
      />
      {section.paragraphs.length > 0 ? (
        <div className="space-y-2">
          {section.paragraphs.map((paragraph) => (
            <p className="text-[13px] leading-6 text-[#b6c9e2]" key={paragraph}>
              {paragraph}
            </p>
          ))}
        </div>
      ) : null}
      {section.bullets.length > 0 ? (
        <ul className="flex flex-col gap-2">
          {section.bullets.map((bullet) => (
            <li
              className="flex items-start gap-2 text-[13px] leading-5 text-[#b6c9e2]"
              key={bullet}
            >
              <span
                aria-hidden="true"
                className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full"
                style={{ background: accent }}
              />
              <span>{bullet}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {section.charts.length > 0 ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {section.charts.map(({ chart, interpretation }) => {
            const wide = chart.type === "line" || chart.type === "waterfall";
            return (
              <div
                className={`flex flex-col gap-2${wide ? " lg:col-span-2" : ""}`}
                key={chart.id}
              >
                <ChartCard chart={chart} currency={currency} />
                <p className="text-[12px] leading-5 text-[#93aac8]">
                  <span className="font-medium text-[#bae6fd]">Reading: </span>
                  {interpretation}
                </p>
              </div>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}

function Signals({
  opportunities,
  risks,
}: {
  opportunities: ReportSignal[];
  risks: ReportSignal[];
}) {
  return (
    <section
      aria-label="Risks and opportunities"
      className="grid grid-cols-1 gap-4 lg:grid-cols-2"
    >
      <SignalColumn
        accent="#fb7185"
        empty="No risk signal passed the evidence threshold."
        glyph="warning"
        items={risks}
        title="Risks"
      />
      <SignalColumn
        accent="#34d399"
        empty="No positive signal passed the evidence threshold."
        glyph="trending_up"
        items={opportunities}
        title="Opportunities"
      />
    </section>
  );
}

function SignalColumn({
  accent,
  empty,
  glyph,
  items,
  title,
}: {
  accent: string;
  empty: string;
  glyph: string;
  items: ReportSignal[];
  title: string;
}) {
  return (
    <div className="flex flex-col gap-3">
      <SectionHeading accent={accent} glyph={glyph} title={title} />
      {items.length > 0 ? (
        <ul className="flex flex-col gap-3">
          {items.map((item) => (
            <li
              className="ws-depth-card rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-4"
              key={item.id}
              style={{ "--chart-accent": accent } as React.CSSProperties}
            >
              <div className="flex items-start justify-between gap-3">
                <h3 className="text-[13px] font-medium leading-5 text-[#eef7ff]">
                  {item.title}
                </h3>
                <span
                  className="shrink-0 rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-[0.08em]"
                  style={{ borderColor: `${accent}66`, color: accent }}
                >
                  {severityLabel(item.severity)}
                </span>
              </div>
              <p className="mt-2 text-[12px] leading-5 text-[#b6c9e2]">{item.detail}</p>
              <p className="mt-2 font-mono text-[11px] leading-4 text-[#93aac8]">
                {item.evidence}
              </p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="rounded-xl border border-dashed border-[#2a5486] bg-[#071733]/70 p-4 text-[12px] leading-5 text-[#7f9ab9]">
          {empty}
        </p>
      )}
    </div>
  );
}

function Recommendations({ items }: { items: ReportRecommendation[] }) {
  return (
    <section aria-label="Recommendations" className="flex flex-col gap-4">
      <SectionHeading
        accent="#fcd34d"
        glyph="checklist"
        subtitle="Advisory next steps tied to the evidence above. No financial outcome is promised."
        title="Recommendations"
        trailing={
          <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7f9ab9]">
            {items.length} {items.length === 1 ? "action" : "actions"}
          </span>
        }
      />
      <ol className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {items.map((item) => {
          const tone = PRIORITY_TONE[item.priority] ?? PRIORITY_TONE.low;
          return (
            <li
              className="ws-depth-card ws-recommendation rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-4"
              key={item.id}
              style={{ "--chart-accent": item.accent } as React.CSSProperties}
            >
              <div className="flex items-center justify-between gap-3">
                <h3 className="text-[13px] font-medium leading-5 text-[#eef7ff]">
                  {item.title}
                </h3>
                <span
                  className="shrink-0 rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-[0.08em]"
                  style={{ borderColor: tone.border, color: tone.text }}
                >
                  {item.priority}
                </span>
              </div>
              <p className="mt-2 text-[12px] leading-5 text-[#b6c9e2]">{item.detail}</p>
              <p className="mt-2 font-mono text-[11px] leading-4 text-[#93aac8]">
                {item.rationale}
              </p>
              <p className="mt-2 text-[12px] leading-5 text-[#7dd3fc]">
                Next: {item.next_step}
              </p>
              <p className="mt-2 text-[10px] uppercase tracking-[0.08em] text-[#5f7ba0]">
                Source: {item.source === "analysis_run" ? "analysis run" : "insight rule"}
              </p>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function Conclusion({ paragraphs }: { paragraphs: string[] }) {
  return (
    <section aria-label="Conclusion" className="flex flex-col gap-4">
      <SectionHeading accent="#a5b4fc" glyph="flag" title="Conclusion" />
      <div className="space-y-2 rounded-xl border border-[#1b3d6b] bg-[#0a1e3e] p-5 sm:p-6">
        {paragraphs.map((paragraph) => (
          <p className="text-[13px] leading-6 text-[#b6c9e2]" key={paragraph}>
            {paragraph}
          </p>
        ))}
      </div>
    </section>
  );
}

function Appendix({ appendix }: { appendix: ReportAppendix }) {
  return (
    <section aria-label="Appendix" className="flex flex-col gap-4">
      <SectionHeading
        accent="#67e8f9"
        glyph="menu_book"
        subtitle="Definitions, method, assumptions and the limits of these figures."
        title="Appendix"
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
          <h3 className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
            Metric definitions
          </h3>
          <dl className="mt-3 flex flex-col gap-3">
            {appendix.metric_definitions.map((item) => (
              <div key={item.term}>
                <dt className="text-[12px] font-medium text-[#eef7ff]">{item.term}</dt>
                <dd className="mt-0.5 text-[12px] leading-5 text-[#93aac8]">
                  {item.definition}
                </dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
          <h3 className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
            Data quality
          </h3>
          <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 text-[12px]">
            <Quality
              label="Rows analysed"
              value={appendix.quality.row_count.toLocaleString("en-US")}
            />
            <Quality
              label="Missing cells"
              value={
                appendix.quality.missing_value_percent === null
                  ? "Not profiled"
                  : `${appendix.quality.missing_value_percent.toFixed(1)}%`
              }
            />
            <Quality
              label="Duplicate rows"
              value={
                appendix.quality.duplicate_row_count === null
                  ? "Not profiled"
                  : appendix.quality.duplicate_row_count.toLocaleString("en-US")
              }
            />
            <Quality
              label="Anomalies"
              value={appendix.quality.anomaly_count.toLocaleString("en-US")}
            />
          </dl>
          <p className="mt-4 border-t border-[#1b3d6b] pt-3 text-[12px] leading-5 text-[#93aac8]">
            {appendix.quality.note}
          </p>
          {appendix.quality.warnings.length > 0 ? (
            <ul className="mt-3 flex flex-col gap-1.5">
              {appendix.quality.warnings.map((warning) => (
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
          <h3 className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
            Methodology
          </h3>
          <List empty="No methodology note was stored." items={appendix.methodology} />
          <h3 className="mt-4 border-t border-[#1b3d6b] pt-3 text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
            Assumptions
          </h3>
          <List
            empty="No assumptions were stored with these results."
            items={appendix.assumptions}
          />
        </div>

        <div className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6">
          <h3 className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
            Limitations
          </h3>
          <List empty="No limitation was recorded." items={appendix.limitations} />
          <h3 className="mt-4 border-t border-[#1b3d6b] pt-3 text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
            Charts not shown
          </h3>
          <List
            empty="Every supported chart was available."
            items={appendix.excluded_charts}
          />
        </div>
      </div>
    </section>
  );
}

function Provenance({ provenance }: { provenance: ReportProvenance }) {
  return (
    <section
      aria-label="Provenance"
      className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 sm:p-6"
    >
      <h2 className="font-display text-[19px] leading-6 text-[#eef7ff]">Provenance</h2>
      <p className="mt-2 text-[12px] leading-5 text-[#93aac8]">{provenance.scope_note}</p>
      <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 text-[12px] sm:grid-cols-2 lg:grid-cols-4">
        <Quality
          label="Presentation mode"
          value={provenance.mode === "live" ? "Live" : "Stored results"}
        />
        <Quality
          label="Currency"
          value={provenance.currency ?? "No currency token detected"}
        />
        <Quality
          label="Stored results"
          value={provenance.result_ids.length.toLocaleString("en-US")}
        />
        <Quality
          label="Dataset versions"
          value={
            provenance.dataset_versions.length > 0
              ? provenance.dataset_versions.join(", ")
              : "Not recorded"
          }
        />
      </dl>
      {provenance.filters.length > 0 ? (
        <ul aria-label="Applied filters" className="mt-4 flex flex-wrap gap-2">
          {provenance.filters.map((filter) => (
            <li className="ws-exec-chip" key={filter.field}>
              {filterSummary(filter)}
            </li>
          ))}
        </ul>
      ) : null}
      <p className="mt-4 border-t border-[#1b3d6b] pt-3 font-mono text-[10px] leading-4 text-[#5f7ba0]">
        {provenance.result_ids.length}{" "}
        {provenance.result_ids.length === 1 ? "stored result" : "stored results"} · report
        document v2.0 · identical to the dashboard presentation
      </p>
    </section>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
        {label}
      </dt>
      <dd className="mt-0.5 break-words text-[12px] leading-5 text-[#eef7ff]">{value}</dd>
    </div>
  );
}

function Quality({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
        {label}
      </dt>
      <dd className="mt-0.5 break-words leading-5 text-[#eef7ff]">{value}</dd>
    </div>
  );
}

function List({ empty, items }: { empty: string; items: string[] }) {
  if (items.length === 0) {
    return <p className="mt-2 text-[12px] leading-5 text-[#7f9ab9]">{empty}</p>;
  }
  return (
    <ul className="mt-2 flex list-disc flex-col gap-1 pl-4 text-[12px] leading-5 text-[#b6c9e2]">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}
