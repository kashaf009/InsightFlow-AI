"use client";

import React from "react";

import type { DashboardInsight } from "@/lib/api/dashboards";

import { severityLabel } from "./format";
import { SectionHeading } from "./KpiStrip";

const SEVERITY_TONE: Record<
  DashboardInsight["severity"],
  { background: string; border: string; text: string }
> = {
  positive: {
    background: "rgba(52, 211, 153, 0.12)",
    border: "rgba(52, 211, 153, 0.4)",
    text: "#6ee7b7",
  },
  negative: {
    background: "rgba(251, 113, 133, 0.12)",
    border: "rgba(251, 113, 133, 0.4)",
    text: "#fda4af",
  },
  risk: {
    background: "rgba(251, 113, 133, 0.12)",
    border: "rgba(251, 113, 133, 0.4)",
    text: "#fda4af",
  },
  caution: {
    background: "rgba(252, 211, 77, 0.12)",
    border: "rgba(252, 211, 77, 0.4)",
    text: "#fde68a",
  },
  neutral: {
    background: "rgba(147, 170, 200, 0.12)",
    border: "rgba(147, 170, 200, 0.32)",
    text: "#b6c9e2",
  },
};

/**
 * Evidence-based observations, ordered by the server's impact score. Each card
 * shows the number that triggered the rule, so nothing is asserted without a
 * source. Capped upstream at eight.
 */
export function InsightPanel({ insights }: { insights: DashboardInsight[] }) {
  if (insights.length === 0) {
    return (
      <section aria-label="Insights" className="flex flex-col gap-4">
        <SectionHeading accent="#a5b4fc" glyph="lightbulb" title="Insights" />
        <p className="rounded-xl border border-dashed border-[#2a5486] bg-[#071733]/70 p-5 text-[13px] leading-5 text-[#93aac8]">
          No rule produced an evidence-backed insight for these results. Nothing is
          described rather than inventing a claim.
        </p>
      </section>
    );
  }

  return (
    <section aria-label="Insights" className="flex flex-col gap-4">
      <SectionHeading
        accent="#a5b4fc"
        glyph="lightbulb"
        subtitle="Derived directly from the persisted results. Each observation shows its evidence."
        title="Insights"
        trailing={
          <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7f9ab9]">
            {insights.length} of 8
          </span>
        }
      />
      <ol className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {insights.map((insight, index) => {
          const tone = SEVERITY_TONE[insight.severity];
          return (
            <li
              className="ws-depth-card ws-insight-card"
              data-ws-reveal
              key={insight.id}
              style={{ "--chart-accent": insight.accent } as React.CSSProperties}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-baseline gap-2">
                  <span className="font-mono text-[10px] text-[#7f9ab9]">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span
                    className="rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase tracking-[0.08em]"
                    style={{
                      background: tone.background,
                      borderColor: tone.border,
                      color: tone.text,
                    }}
                  >
                    {severityLabel(insight.severity)}
                  </span>
                </div>
                <span aria-hidden="true" className="ws-insight-rail" />
              </div>
              <h3 className="mt-2 text-[14px] font-medium leading-5 text-[#eef7ff]">
                {insight.headline}
              </h3>
              <p className="mt-2 font-mono text-[11px] leading-4 text-[#93aac8]">
                {insight.evidence}
              </p>
              <p className="mt-2 text-[12px] leading-5 text-[#b6c9e2]">
                {insight.implication}
              </p>
              {insight.action ? (
                <p className="mt-2 flex items-start gap-1.5 text-[12px] leading-5 text-[#7dd3fc]">
                  <span aria-hidden="true" className="ws-icon mt-0.5 text-[14px]">
                    arrow_forward
                  </span>
                  {insight.action}
                </p>
              ) : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
