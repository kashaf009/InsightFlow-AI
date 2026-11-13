"use client";

import React from "react";

import type { DashboardKpiCard } from "@/lib/api/dashboards";

import { deltaTone, formatPercent } from "./format";

/**
 * The executive KPI strip. Every number is the server-formatted value from a
 * persisted result; the card only decides emphasis, never the figure.
 */
export function KpiStrip({ kpis }: { kpis: DashboardKpiCard[] }) {
  if (kpis.length === 0) return null;
  return (
    <section aria-label="Key performance indicators" className="flex flex-col gap-4">
      <SectionHeading
        accent="#38bdf8"
        glyph="speed"
        subtitle="Stored totals with the persisted period-over-period comparison."
        title="Key indicators"
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {kpis.map((kpi) => (
          <KpiTile key={kpi.id} kpi={kpi} />
        ))}
      </div>
    </section>
  );
}

function KpiTile({ kpi }: { kpi: DashboardKpiCard }) {
  const comparison = kpi.comparison;
  const tone = deltaTone(kpi.direction);
  const deltaText =
    comparison?.change_percent === null || comparison?.change_percent === undefined
      ? null
      : formatPercent(comparison.change_percent, { signed: true });

  return (
    <article
      className="ws-depth-card ws-kpi-tile"
      data-ws-reveal
      style={{ "--chart-accent": kpi.accent } as React.CSSProperties}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="text-[12px] font-medium uppercase tracking-[0.08em] text-[#93aac8]">
            {kpi.label}
          </h3>
          <p className="mt-1 font-mono text-[10px] leading-4 text-[#7f9ab9]">
            {kpi.unit_label}
          </p>
        </div>
        <span aria-hidden="true" className="ws-kpi-rail" />
      </div>

      {kpi.available ? (
        <>
          <p className="mt-4 break-words font-display text-[26px] leading-8 text-[#eef7ff]">
            {kpi.value_text}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {deltaText ? (
              <span
                className="inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[11px]"
                style={{
                  background: tone.background,
                  borderColor: tone.border,
                  color: tone.text,
                }}
              >
                <span aria-hidden="true" className="ws-icon text-[13px]">
                  {kpi.direction === "improved"
                    ? "arrow_upward"
                    : kpi.direction === "declined"
                      ? "arrow_downward"
                      : "remove"}
                </span>
                {deltaText}
              </span>
            ) : (
              <span className="rounded-full border border-[#2a5486] px-2 py-0.5 font-mono text-[11px] text-[#93aac8]">
                No comparison stored
              </span>
            )}
            {comparison ? (
              <span className="text-[11px] leading-4 text-[#7f9ab9]">
                vs {comparison.label_a}
              </span>
            ) : null}
          </div>
          <p className="mt-3 text-[12px] leading-5 text-[#b6c9e2]">{kpi.explanation}</p>
        </>
      ) : (
        <>
          <p className="mt-4 text-[20px] leading-7 text-[#fca5a5]">Unavailable</p>
          <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.08em] text-[#fda4af]">
            {kpi.reason_code ?? "UNKNOWN"}
          </p>
          <p className="mt-2 text-[12px] leading-5 text-[#b6c9e2]">
            {kpi.reason ?? "The stored result reports this metric as unavailable."}
          </p>
        </>
      )}
    </article>
  );
}

export function SectionHeading({
  accent,
  glyph,
  subtitle,
  title,
  trailing,
}: {
  accent: string;
  glyph: string;
  subtitle?: string;
  title: string;
  trailing?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="flex items-start gap-3">
        <span aria-hidden="true" className="ws-section-glyph" style={{ color: accent }}>
          <span className="ws-icon text-[18px]">{glyph}</span>
        </span>
        <div>
          <h2 className="font-display text-[21px] leading-7 text-[#eef7ff]">{title}</h2>
          {subtitle ? (
            <p className="mt-0.5 max-w-2xl text-[12px] leading-5 text-[#93aac8]">
              {subtitle}
            </p>
          ) : null}
        </div>
      </div>
      {trailing}
    </div>
  );
}
