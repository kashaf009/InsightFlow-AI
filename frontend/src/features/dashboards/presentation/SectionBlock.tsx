"use client";

import React from "react";

import type { DashboardPresentationSection } from "@/lib/api/dashboards";

import { ChartCard } from "./ChartCard";
import { SectionHeading } from "./KpiStrip";

const SECTION_GLYPH: Record<DashboardPresentationSection["key"], string> = {
  trend: "trending_up",
  category: "category",
  distribution: "monitoring",
  comparative: "compare_arrows",
  advanced: "layers",
};

/** One ordered analysis section: heading, provenance line, chart grid. */
export function SectionBlock({
  currency,
  section,
}: {
  currency: string | null;
  section: DashboardPresentationSection;
}) {
  return (
    <section
      aria-label={section.title}
      className="flex flex-col gap-4"
      data-section={section.key}
    >
      <SectionHeading
        accent={section.accent}
        glyph={SECTION_GLYPH[section.key] ?? "insights"}
        subtitle={section.subtitle}
        title={section.title}
        trailing={
          <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[#7f9ab9]">
            {section.charts.length} {section.charts.length === 1 ? "chart" : "charts"}
          </span>
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {section.charts.map((chart) => (
          <ChartCard chart={chart} currency={currency} key={chart.id} />
        ))}
      </div>
    </section>
  );
}
