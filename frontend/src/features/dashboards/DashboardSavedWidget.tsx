"use client";

import React, { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { DashboardWidgetView } from "@/lib/api/dashboards";

import {
  DashboardComparisonTable,
  DashboardGroupsTable,
  DashboardMetricsTable,
  DashboardSeriesTable,
} from "./DashboardDataTable";
import {
  barChartData,
  formatCompactValue,
  seriesChartData,
  widgetUnitText,
} from "./dashboard-detail-model";
import {
  formatMetricValue,
  metricLabel,
  tableSourceLabel,
  unitLabel,
  widgetTypeLabel,
} from "./dashboard-model";

const cardClassName =
  "flex flex-col rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 shadow-[0_1px_3px_rgba(0,8,14,0.35)] sm:p-6";
const metaClassName = "font-mono text-[10px] leading-4 text-[#7f9ab9]";
const tooltipContentStyle = {
  backgroundColor: "#071733",
  borderColor: "#2a5486",
  borderRadius: 8,
  color: "#eef7ff",
  fontSize: 12,
};
const tooltipLabelStyle = { color: "#bae6fd" };
const tooltipItemStyle = { color: "#eef7ff" };

export function DashboardKpiCard({ widget }: { widget: DashboardWidgetView }) {
  const result =
    widget.metrics?.find((item) => item.metric === widget.metric) ?? widget.metrics?.[0];
  const available = widget.available && result?.available !== false;

  return (
    <article
      className={`${cardClassName} ws-card justify-between gap-4`}
      data-ws-reveal
      data-ws-tilt
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3
            className="truncate font-display text-[19px] leading-6 text-[#eef7ff]"
            title={widget.title}
          >
            {widget.title}
          </h3>
          <p className="mt-0.5 text-[11px] uppercase tracking-[0.08em] text-[#7f9ab9]">
            {metricLabel(widget.metric)}
          </p>
        </div>
        <span className="shrink-0 rounded bg-[#0a1e3e] px-2 py-0.5 text-[10px] uppercase tracking-[0.06em] text-[#93aac8]">
          KPI
        </span>
      </div>

      {available ? (
        <div>
          <p className="font-display text-[38px] leading-[44px] tabular-nums tracking-[-0.02em] text-[#eef7ff]">
            {formatMetricValue(result?.value ?? null, widget.unit)}
          </p>
          <p className="mt-1 text-[12px] text-[#7f9ab9]">{unitLabel(widget.unit)}</p>
        </div>
      ) : (
        <DashboardUnavailable widget={widget} />
      )}

      <WidgetWarnings widget={widget} />

      <p className={`${metaClassName} border-t border-[#1b3d6b] pt-3`}>
        Dataset v{widget.dataset_version ?? "—"} · Stored result {widget.result_id}
      </p>
    </article>
  );
}

export function DashboardChartCard({ widget }: { widget: DashboardWidgetView }) {
  const [mode, setMode] = useState<"chart" | "table">("chart");
  const chartId = `chart-${widget.widget_id}`;
  const tableId = `table-${widget.widget_id}`;

  return (
    <article className={`${cardClassName} gap-4`} data-ws-reveal>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="break-words font-display text-[21px] leading-7 text-[#eef7ff]">
            {widget.title}
          </h3>
          <p className="mt-0.5 text-[11px] uppercase tracking-[0.08em] text-[#7f9ab9]">
            {widgetTypeLabel(widget.widget_type)} · {widgetUnitText(widget)}
          </p>
        </div>
        <div
          aria-label={`${widget.title} view`}
          className="inline-flex items-center rounded-lg bg-[#10294f] p-0.5 text-[12px] font-medium"
          role="group"
        >
          <button
            aria-controls={chartId}
            aria-pressed={mode === "chart"}
            className={`rounded-md px-2.5 py-1 transition-colors focus:outline-none focus:ring-2 focus:ring-[#38bdf8] ${
              mode === "chart"
                ? "bg-[#071733]/85 text-[#7dd3fc] shadow-sm"
                : "text-[#7f9ab9] hover:text-[#eef7ff]"
            }`}
            onClick={() => setMode("chart")}
            type="button"
          >
            Chart view
          </button>
          <button
            aria-controls={tableId}
            aria-pressed={mode === "table"}
            className={`rounded-md px-2.5 py-1 transition-colors focus:outline-none focus:ring-2 focus:ring-[#38bdf8] ${
              mode === "table"
                ? "bg-[#071733]/85 text-[#7dd3fc] shadow-sm"
                : "text-[#7f9ab9] hover:text-[#eef7ff]"
            }`}
            onClick={() => setMode("table")}
            type="button"
          >
            View as table
          </button>
        </div>
      </div>

      {widget.available ? (
        <>
          <div hidden={mode !== "chart"} id={chartId}>
            {widget.widget_type === "line" ? (
              <LineChartView widget={widget} />
            ) : (
              <BarChartView widget={widget} />
            )}
          </div>
          <div hidden={mode !== "table"} id={tableId}>
            <DashboardChartTable widget={widget} />
          </div>
        </>
      ) : (
        <DashboardUnavailable widget={widget} />
      )}

      <WidgetWarnings widget={widget} />

      <p className={`${metaClassName} border-t border-[#1b3d6b] pt-3`}>
        Dataset v{widget.dataset_version ?? "—"} · Metric v{widget.metric_version ?? "—"}{" "}
        · Stored result {widget.result_id}
      </p>
    </article>
  );
}

export function DashboardTableCard({ widget }: { widget: DashboardWidgetView }) {
  return (
    <article className={`${cardClassName} gap-4`} data-ws-reveal>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="break-words font-display text-[21px] leading-7 text-[#eef7ff]">
            {widget.title}
          </h3>
          <p className="mt-0.5 text-[11px] uppercase tracking-[0.08em] text-[#7f9ab9]">
            Data table · {tableSourceLabel(widget.table_source ?? "metrics")} ·{" "}
            {widgetUnitText(widget)}
          </p>
        </div>
        <span className="rounded bg-[#0a1e3e] px-2 py-0.5 text-[10px] uppercase tracking-[0.06em] text-[#93aac8]">
          Stored
        </span>
      </div>

      {widget.available ? (
        <DashboardChartTable widget={widget} />
      ) : (
        <DashboardUnavailable widget={widget} />
      )}

      <WidgetWarnings widget={widget} />

      <p className={`${metaClassName} border-t border-[#1b3d6b] pt-3`}>
        Dataset v{widget.dataset_version ?? "—"} · {widget.row_count} rows · Stored result{" "}
        {widget.result_id}
      </p>
    </article>
  );
}

function DashboardChartTable({ widget }: { widget: DashboardWidgetView }) {
  if (widget.widget_type === "line" && widget.series) {
    return <DashboardSeriesTable series={widget.series} unit={widget.unit} />;
  }
  if (widget.widget_type === "bar" && widget.groups) {
    return <DashboardGroupsTable groups={widget.groups} unit={widget.unit} />;
  }

  switch (widget.table_source ?? "metrics") {
    case "groups":
      return widget.groups ? (
        <DashboardGroupsTable groups={widget.groups} unit={widget.unit} />
      ) : (
        <TableUnavailable label="grouped values" />
      );
    case "series":
      return widget.series ? (
        <DashboardSeriesTable series={widget.series} unit={widget.unit} />
      ) : (
        <TableUnavailable label="time buckets" />
      );
    case "comparison":
      return widget.comparison ? (
        <DashboardComparisonTable comparison={widget.comparison} unit={widget.unit} />
      ) : (
        <TableUnavailable label="period comparison" />
      );
    case "metrics":
      return <DashboardMetricsTable metrics={widget.metrics ?? []} />;
    default:
      return <TableUnavailable label="table data" />;
  }
}

function TableUnavailable({ label }: { label: string }) {
  return (
    <p className="rounded-lg bg-[#0a1e3e] p-3 text-[12px] leading-5 text-[#7f9ab9]">
      The stored result does not include {label}.
    </p>
  );
}

function LineChartView({ widget }: { widget: DashboardWidgetView }) {
  const data = seriesChartData(widget);
  if (data.length === 0) return <TableUnavailable label="time buckets" />;

  return (
    <div
      aria-label={`${widget.title} line chart. Use the view toggle for the table.`}
      className="h-64 w-full"
      role="img"
    >
      <ResponsiveContainer height="100%" width="100%">
        <LineChart
          accessibilityLayer
          data={data}
          margin={{ bottom: 4, left: 0, right: 12, top: 8 }}
        >
          <CartesianGrid stroke="#1b3d6b" strokeDasharray="3 3" vertical={false} />
          <XAxis
            axisLine={{ stroke: "#2a5486" }}
            dataKey="tick"
            minTickGap={24}
            tick={{ fill: "#7f9ab9", fontSize: 11 }}
            tickLine={false}
          />
          <YAxis
            axisLine={false}
            tick={{ fill: "#7f9ab9", fontSize: 11 }}
            tickFormatter={(value: number) => formatCompactValue(value, widget.unit)}
            tickLine={false}
            width={64}
          />
          <Tooltip
            contentStyle={tooltipContentStyle}
            cursor={{ stroke: "#2a5486", strokeDasharray: "4 4" }}
            itemStyle={tooltipItemStyle}
            labelStyle={tooltipLabelStyle}
            formatter={(value) =>
              formatMetricValue(
                typeof value === "number" ? value : Number(value),
                widget.unit,
              )
            }
          />
          <Line
            connectNulls={false}
            dataKey="value"
            dot={data.length <= 60 ? { r: 2.5 } : false}
            isAnimationActive={false}
            name={metricLabel(widget.metric)}
            stroke="#7dd3fc"
            strokeWidth={2}
            type="linear"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function BarChartView({ widget }: { widget: DashboardWidgetView }) {
  const data = barChartData(widget);
  if (data.length === 0) return <TableUnavailable label="grouped values" />;

  return (
    <div
      aria-label={`${widget.title} bar chart. Use the view toggle for the table.`}
      className="h-64 w-full"
      role="img"
    >
      <ResponsiveContainer height="100%" width="100%">
        <BarChart
          accessibilityLayer
          data={data}
          layout="vertical"
          margin={{ bottom: 4, left: 0, right: 16, top: 8 }}
        >
          <CartesianGrid horizontal={false} stroke="#1b3d6b" strokeDasharray="3 3" />
          <XAxis
            axisLine={{ stroke: "#2a5486" }}
            tick={{ fill: "#7f9ab9", fontSize: 11 }}
            tickFormatter={(value: number) => formatCompactValue(value, widget.unit)}
            tickLine={false}
            type="number"
          />
          <YAxis
            axisLine={false}
            dataKey="tick"
            tick={{ fill: "#b6c9e2", fontSize: 11 }}
            tickLine={false}
            type="category"
            width={110}
          />
          <Tooltip
            contentStyle={tooltipContentStyle}
            cursor={{ fill: "rgba(125, 211, 252, 0.06)" }}
            itemStyle={tooltipItemStyle}
            labelStyle={tooltipLabelStyle}
            formatter={(value) =>
              formatMetricValue(
                typeof value === "number" ? value : Number(value),
                widget.unit,
              )
            }
          />
          <Bar
            dataKey="value"
            fill="#38bdf8"
            isAnimationActive={false}
            name={metricLabel(widget.metric)}
            radius={[0, 4, 4, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function DashboardUnavailable({ widget }: { widget: DashboardWidgetView }) {
  return (
    <div className="rounded-lg border border-[#5a2830] bg-[#2a1119] p-3" role="note">
      <p className="text-[12px] font-semibold text-[#fca5a5]">
        {widget.reason_code ?? "METRIC_UNAVAILABLE"}
      </p>
      <p className="mt-1 text-[13px] leading-5 text-[#b6c9e2]">
        {widget.reason ?? "The stored result reports this metric as unavailable."}
      </p>
    </div>
  );
}

function WidgetWarnings({ widget }: { widget: DashboardWidgetView }) {
  if (widget.warnings.length === 0) return null;
  return (
    <ul
      aria-label={`Stored metric warnings for ${widget.title}`}
      className="flex flex-col gap-1 rounded-lg bg-[#0a1e3e] p-3 text-[12px] leading-4 text-[#b6c9e2]"
    >
      {widget.warnings.map((warning) => (
        <li key={`${warning.code}-${warning.message}`}>
          <span className="font-mono text-[11px] text-[#7f9ab9]">{warning.code}</span>{" "}
          {warning.message}
        </li>
      ))}
    </ul>
  );
}
