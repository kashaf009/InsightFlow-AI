"use client";

import React, { useRef, useState } from "react";

import type { DashboardChartSpec } from "@/lib/api/dashboards";

import { ChartRenderer } from "./DashboardCharts";
import { exportChartPng } from "./exportChartPng";

type ExportState = "idle" | "working" | "failed";

/**
 * One chart card: a different server-assigned accent, a layered 3D plate edge,
 * the chart itself, its accessible table alternative and a local PNG export.
 *
 * Depth is CSS-only. The dashboard keeps at most two WebGL contexts (header
 * emblem and executive depth field), so charts never compete for GPU contexts.
 */
export function ChartCard({
  chart,
  currency,
}: {
  chart: DashboardChartSpec;
  currency: string | null;
}) {
  const [showTable, setShowTable] = useState(false);
  const [exportState, setExportState] = useState<ExportState>("idle");
  const bodyRef = useRef<HTMLDivElement | null>(null);
  const wide = chart.type === "line" || chart.type === "waterfall";

  async function handleExport() {
    if (!bodyRef.current || exportState === "working") return;
    setExportState("working");
    try {
      await exportChartPng(bodyRef.current, chart.title, `${chart.title}-insightflow`);
      setExportState("idle");
    } catch {
      setExportState("failed");
    }
  }

  return (
    <article
      className={`ws-depth-card ws-chart-card${wide ? " lg:col-span-2" : ""}`}
      data-ws-reveal
      style={{ "--chart-accent": chart.accent } as React.CSSProperties}
    >
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="ws-chart-title">{chart.title}</h3>
          {chart.subtitle ? <p className="ws-chart-subtitle">{chart.subtitle}</p> : null}
        </div>
        <span aria-hidden="true" className="ws-chart-swatch" />
      </header>

      {chart.annotation ? (
        <p className="ws-chart-annotation">
          <span aria-hidden="true" className="ws-icon text-[14px]">
            {chart.annotation.kind === "peak" ? "trending_up" : "compare_arrows"}
          </span>
          <span className="font-medium text-[#bae6fd]">{chart.annotation.label}</span>
          {chart.annotation.detail ? (
            <span className="text-[#93aac8]"> · {chart.annotation.detail}</span>
          ) : null}
        </p>
      ) : null}

      {showTable ? (
        <div className="ws-chart-table-wrap">
          <ChartTable chart={chart} />
        </div>
      ) : (
        <div className="ws-chart-canvas" ref={bodyRef}>
          <ChartRenderer chart={chart} currency={currency} />
        </div>
      )}

      {!showTable && chart.legend.visible && chart.type !== "donut" ? (
        <ul aria-label={`${chart.title} legend`} className="ws-chart-legend">
          {chart.legend.items.map((item) => (
            <li key={item.key}>
              <span
                aria-hidden="true"
                className="ws-chart-legend-dot"
                style={{ background: item.color }}
              />
              {item.label}
            </li>
          ))}
        </ul>
      ) : null}

      <footer className="ws-chart-footer">
        <span
          className="font-mono text-[10px] leading-4 text-[#7f9ab9]"
          title={chart.result_ids.join(", ")}
        >
          {chart.result_ids.length}{" "}
          {chart.result_ids.length === 1 ? "stored result" : "stored results"} ·{" "}
          {chart.unit.replace(/_/g, " ")}
        </span>
        <div className="flex items-center gap-1">
          <button
            className="ws-chart-action"
            onClick={() => setShowTable((value) => !value)}
            type="button"
          >
            <span aria-hidden="true" className="ws-icon text-[15px]">
              {showTable ? "show_chart" : "table_chart"}
            </span>
            {showTable ? "Chart view" : "View as table"}
          </button>
          {showTable ? null : (
            <button
              className="ws-chart-action"
              disabled={exportState === "working"}
              onClick={handleExport}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[15px]">
                download
              </span>
              {exportState === "working" ? "Saving…" : "PNG"}
            </button>
          )}
        </div>
      </footer>
      {exportState === "failed" ? (
        <p className="text-[11px] leading-4 text-[#fda4af]" role="status">
          This chart could not be exported. Try the table view instead.
        </p>
      ) : null}
    </article>
  );
}

function ChartTable({ chart }: { chart: DashboardChartSpec }) {
  if (chart.table.columns.length === 0) {
    return (
      <p className="text-[12px] leading-5 text-[#93aac8]">
        No table alternative is stored for this chart.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-[12px]">
        <caption className="sr-only">{chart.title} — stored values</caption>
        <thead>
          <tr>
            {chart.table.columns.map((column) => (
              <th
                className="border-b border-[#1b3d6b] py-2 pr-4 font-mono text-[10px] font-medium uppercase tracking-[0.08em] text-[#7f9ab9]"
                key={column}
                scope="col"
              >
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {chart.table.rows.map((row, index) => (
            <tr key={`${chart.id}-row-${index}`}>
              {row.map((cell, cellIndex) => (
                <td
                  className="border-b border-[#122f56] py-2 pr-4 text-[#eef7ff] last:pr-0"
                  key={`${chart.id}-cell-${index}-${cellIndex}`}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
