"use client";

import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { DashboardChartSpec } from "@/lib/api/dashboards";

import { formatChartCompact, formatChartValue } from "./format";

const tooltipContentStyle = {
  backgroundColor: "#071733",
  borderColor: "#2a5486",
  borderRadius: 8,
  color: "#eef7ff",
  fontSize: 12,
};
const tooltipLabelStyle = { color: "#bae6fd" };
const tooltipItemStyle = { color: "#eef7ff" };
const axisTick = { fill: "#7f9ab9", fontSize: 11 };
const gridStroke = "rgba(125, 211, 252, 0.10)";

function truncate(value: string, limit = 16): string {
  return value.length <= limit ? value : `${value.slice(0, limit - 1)}…`;
}

export function ChartRenderer({
  chart,
  currency,
}: {
  chart: DashboardChartSpec;
  currency: string | null;
}) {
  switch (chart.type) {
    case "line":
      return <LineChartView chart={chart} currency={currency} />;
    case "bar":
      return <BarChartView chart={chart} currency={currency} />;
    case "donut":
      return <DonutChartView chart={chart} currency={currency} />;
    case "comparison":
      return <ComparisonChartView chart={chart} currency={currency} />;
    case "waterfall":
      return <WaterfallChartView chart={chart} currency={currency} />;
    case "box":
      return <BoxPlotView chart={chart} />;
    default:
      return null;
  }
}

function LineChartView({
  chart,
  currency,
}: {
  chart: DashboardChartSpec;
  currency: string | null;
}) {
  const series = chart.series[0];
  if (!series) return null;
  const data = chart.categories.map((label, index) => ({
    tick: label,
    value: series.values[index] ?? null,
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer height="100%" width="100%">
        <LineChart
          accessibilityLayer
          data={data}
          margin={{ bottom: 4, left: 0, right: 16, top: 10 }}
        >
          <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
          <XAxis
            axisLine={{ stroke: "#2a5486" }}
            dataKey="tick"
            minTickGap={20}
            tick={axisTick}
            tickFormatter={(value: string) => truncate(value, 12)}
            tickLine={false}
          />
          <YAxis
            axisLine={false}
            domain={["auto", "auto"]}
            tick={axisTick}
            tickFormatter={(value: number) =>
              formatChartCompact(value, chart.unit, currency)
            }
            tickLine={false}
            width={64}
          />
          <Tooltip
            contentStyle={tooltipContentStyle}
            cursor={{ stroke: "#2a5486", strokeDasharray: "4 4" }}
            formatter={(value) => [
              formatChartValue(
                typeof value === "number" ? value : Number(value),
                chart.unit,
                currency,
              ),
              series.label,
            ]}
            itemStyle={tooltipItemStyle}
            labelStyle={tooltipLabelStyle}
          />
          <Line
            connectNulls={false}
            dataKey="value"
            dot={data.length <= 60 ? { r: 2.5 } : false}
            isAnimationActive={false}
            name={series.label}
            stroke={series.color}
            strokeWidth={2.2}
            type="linear"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function BarChartView({
  chart,
  currency,
}: {
  chart: DashboardChartSpec;
  currency: string | null;
}) {
  const series = chart.series[0];
  if (!series) return null;
  const data = chart.categories.map((label, index) => ({
    value: series.values[index] ?? 0,
    tick: label,
  }));
  const horizontal = chart.orientation === "horizontal";

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer height="100%" width="100%">
        <BarChart
          accessibilityLayer
          data={data}
          layout={horizontal ? "vertical" : "horizontal"}
          margin={{ bottom: 4, left: 0, right: 16, top: 10 }}
        >
          <CartesianGrid
            horizontal={!horizontal}
            stroke={gridStroke}
            strokeDasharray="3 3"
            vertical={horizontal}
          />
          {horizontal ? (
            <>
              <XAxis
                axisLine={{ stroke: "#2a5486" }}
                tick={axisTick}
                tickFormatter={(value: number) =>
                  formatChartCompact(value, chart.unit, currency)
                }
                tickLine={false}
                type="number"
              />
              <YAxis
                axisLine={false}
                dataKey="tick"
                tick={{ fill: "#b6c9e2", fontSize: 11 }}
                tickFormatter={(value: string) => truncate(value, 16)}
                tickLine={false}
                type="category"
                width={116}
              />
            </>
          ) : (
            <>
              <XAxis
                axisLine={{ stroke: "#2a5486" }}
                dataKey="tick"
                minTickGap={16}
                tick={axisTick}
                tickFormatter={(value: string) => truncate(value, 14)}
                tickLine={false}
              />
              <YAxis
                axisLine={false}
                tick={axisTick}
                tickFormatter={(value: number) =>
                  formatChartCompact(value, chart.unit, currency)
                }
                tickLine={false}
                width={64}
              />
            </>
          )}
          <Tooltip
            contentStyle={tooltipContentStyle}
            cursor={{ fill: "rgba(125, 211, 252, 0.06)" }}
            formatter={(value) => [
              formatChartValue(
                typeof value === "number" ? value : Number(value),
                chart.unit,
                currency,
              ),
              series.label,
            ]}
            itemStyle={tooltipItemStyle}
            labelFormatter={(label) => String(label)}
            labelStyle={tooltipLabelStyle}
          />
          <Bar
            dataKey="value"
            fill={series.color}
            isAnimationActive={false}
            name={series.label}
            radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function DonutChartView({
  chart,
  currency,
}: {
  chart: DashboardChartSpec;
  currency: string | null;
}) {
  const data = chart.series.map((series) => ({
    color: series.color,
    name: series.label,
    value: series.values[0] ?? 0,
  }));
  if (data.length === 0) return null;

  return (
    <div className="flex min-h-[16rem] flex-col items-center gap-4 sm:flex-row">
      <div className="h-60 w-full max-w-[15rem]">
        <ResponsiveContainer height="100%" width="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              innerRadius="56%"
              isAnimationActive={false}
              nameKey="name"
              outerRadius="82%"
              paddingAngle={1.5}
              stroke="#071733"
              strokeWidth={2}
            >
              {data.map((entry) => (
                <Cell fill={entry.color} key={entry.name} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={tooltipContentStyle}
              formatter={(value, name) => [
                formatChartValue(
                  typeof value === "number" ? value : Number(value),
                  chart.unit,
                  currency,
                ),
                String(name),
              ]}
              itemStyle={tooltipItemStyle}
              labelStyle={tooltipLabelStyle}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="flex w-full flex-col gap-2 text-[12px] text-[#b6c9e2]">
        {data.map((entry) => (
          <li className="flex items-center justify-between gap-3" key={entry.name}>
            <span className="flex min-w-0 items-center gap-2">
              <span
                aria-hidden="true"
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ background: entry.color }}
              />
              <span className="truncate" title={entry.name}>
                {entry.name}
              </span>
            </span>
            <span className="shrink-0 font-mono text-[11px] text-[#93aac8]">
              {formatChartCompact(entry.value, chart.unit, currency)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ComparisonChartView({
  chart,
  currency,
}: {
  chart: DashboardChartSpec;
  currency: string | null;
}) {
  const series = chart.series[0];
  if (!series) return null;
  const colors = chart.legend.items.map((item) => item.color);
  const data = chart.categories.map((label, index) => ({
    fill: colors[index] ?? series.color,
    tick: label,
    value: series.values[index] ?? 0,
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer height="100%" width="100%">
        <BarChart
          accessibilityLayer
          data={data}
          margin={{ bottom: 4, left: 0, right: 16, top: 24 }}
        >
          <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
          <XAxis
            axisLine={{ stroke: "#2a5486" }}
            dataKey="tick"
            tick={axisTick}
            tickFormatter={(value: string) => truncate(value, 16)}
            tickLine={false}
          />
          <YAxis
            axisLine={false}
            tick={axisTick}
            tickFormatter={(value: number) =>
              formatChartCompact(value, chart.unit, currency)
            }
            tickLine={false}
            width={64}
          />
          <Tooltip
            contentStyle={tooltipContentStyle}
            cursor={{ fill: "rgba(125, 211, 252, 0.06)" }}
            formatter={(value) => [
              formatChartValue(
                typeof value === "number" ? value : Number(value),
                chart.unit,
                currency,
              ),
              series.label,
            ]}
            itemStyle={tooltipItemStyle}
            labelStyle={tooltipLabelStyle}
          />
          <Bar dataKey="value" isAnimationActive={false} radius={[4, 4, 0, 0]}>
            {data.map((entry) => (
              <Cell fill={entry.fill} key={entry.tick} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function WaterfallChartView({
  chart,
  currency,
}: {
  chart: DashboardChartSpec;
  currency: string | null;
}) {
  const values = chart.series[0]?.values ?? [];
  if (values.length === 0) return null;

  type Step = { from: number; to: number; total: boolean; value: number };
  let running = 0;
  const steps: Step[] = values.map((value, index) => {
    const amount = value ?? 0;
    if (index === 0 || index === values.length - 1) {
      running = amount;
      return { from: 0, to: amount, total: true, value: amount };
    }
    const from = running;
    running += amount;
    return { from, to: running, total: false, value: amount };
  });

  const extremes = steps.flatMap((step) => [step.from, step.to, 0]);
  const max = Math.max(...extremes);
  const min = Math.min(...extremes);
  const span = max - min || 1;
  const width = 720;
  const height = 260;
  const padding = { bottom: 42, left: 10, right: 10, top: 18 };
  const plotHeight = height - padding.top - padding.bottom;
  const slot = (width - padding.left - padding.right) / steps.length;
  const barWidth = Math.min(64, slot * 0.6);
  const y = (value: number) => padding.top + ((max - value) / span) * plotHeight;

  return (
    <svg
      aria-hidden="true"
      className="h-64 w-full"
      preserveAspectRatio="xMidYMid meet"
      role="img"
      viewBox={`0 0 ${width} ${height}`}
    >
      <line
        stroke="rgba(125,211,252,0.18)"
        x1={padding.left}
        x2={width - padding.right}
        y1={y(0)}
        y2={y(0)}
      />
      {steps.map((step, index) => {
        const top = Math.min(y(step.from), y(step.to));
        const barHeight = Math.max(2, Math.abs(y(step.from) - y(step.to)));
        const x = padding.left + index * slot + (slot - barWidth) / 2;
        const fill = step.total ? chart.accent : step.value >= 0 ? "#34d399" : "#fb7185";
        return (
          <g key={`${chart.categories[index]}-${index}`}>
            <rect
              fill={fill}
              height={barHeight}
              opacity={0.9}
              width={barWidth}
              x={x}
              y={top}
            >
              <title>
                {chart.categories[index]}:{" "}
                {formatChartValue(step.value, chart.unit, currency)}
              </title>
            </rect>
            <text
              fill="#7f9ab9"
              fontSize={10}
              textAnchor="middle"
              x={x + barWidth / 2}
              y={height - 22}
            >
              {truncate(chart.categories[index] ?? "", 12)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function BoxPlotView({ chart }: { chart: DashboardChartSpec }) {
  const box = chart.distribution;
  if (!box) return null;
  const width = 720;
  const height = 260;
  const padding = { bottom: 38, left: 56, right: 20, top: 18 };
  const plotHeight = height - padding.top - padding.bottom;
  const span = box.maximum - box.minimum || 1;
  const y = (value: number) => padding.top + ((box.maximum - value) / span) * plotHeight;
  const centerX = width / 2;
  const boxWidth = 132;
  const ticks = [box.minimum, box.p25, box.median, box.p75, box.maximum];

  return (
    <svg
      aria-hidden="true"
      className="h-64 w-full"
      preserveAspectRatio="xMidYMid meet"
      role="img"
      viewBox={`0 0 ${width} ${height}`}
    >
      {ticks.map((tick) => (
        <g key={tick}>
          <line
            stroke="rgba(125,211,252,0.10)"
            strokeDasharray="3 3"
            x1={padding.left}
            x2={width - padding.right}
            y1={y(tick)}
            y2={y(tick)}
          />
          <text
            fill="#7f9ab9"
            fontSize={10}
            textAnchor="end"
            x={padding.left - 8}
            y={y(tick) + 3}
          >
            {formatChartCompact(tick, "units", null)}
          </text>
        </g>
      ))}
      <line
        stroke={chart.accent}
        strokeWidth={1.4}
        x1={centerX}
        x2={centerX}
        y1={y(box.maximum)}
        y2={y(box.minimum)}
      />
      <line
        stroke={chart.accent}
        strokeWidth={1.4}
        x1={centerX - 26}
        x2={centerX + 26}
        y1={y(box.maximum)}
        y2={y(box.maximum)}
      />
      <line
        stroke={chart.accent}
        strokeWidth={1.4}
        x1={centerX - 26}
        x2={centerX + 26}
        y1={y(box.minimum)}
        y2={y(box.minimum)}
      />
      <rect
        fill="rgba(196, 181, 253, 0.14)"
        height={Math.max(2, y(box.p25) - y(box.p75))}
        stroke={chart.accent}
        strokeWidth={1.4}
        width={boxWidth}
        x={centerX - boxWidth / 2}
        y={y(box.p75)}
      />
      <line
        stroke={chart.accent}
        strokeWidth={2.4}
        x1={centerX - boxWidth / 2}
        x2={centerX + boxWidth / 2}
        y1={y(box.median)}
        y2={y(box.median)}
      />
      <text fill="#b6c9e2" fontSize={11} textAnchor="middle" x={centerX} y={height - 12}>
        {chart.categories[0]} · full dataset
      </text>
    </svg>
  );
}
