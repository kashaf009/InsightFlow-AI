"use client";

import React from "react";

import type { TableSource, WidgetType } from "@/lib/api/dashboards";
import type { MetricName } from "@/lib/api/metrics";

import {
  formatBucketLabel,
  formatChangePercent,
  formatMetricValue,
  metricLabel,
  tableSourceLabel,
  unitLabel,
  widgetTypeLabel,
  type WidgetDraft,
  type WidgetPreview,
} from "./dashboard-model";

export function WidgetPreviewCard({
  index,
  onMoveDown,
  onMoveUp,
  onRemove,
  total,
  widget,
}: {
  index: number;
  onMoveDown: () => void;
  onMoveUp: () => void;
  onRemove: () => void;
  total: number;
  widget: WidgetDraft;
}) {
  return (
    <article className="flex flex-col rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
      <div className="flex items-start justify-between gap-3 border-b border-[#e3e3dd] pb-3">
        <div className="min-w-0">
          <h3 className="truncate font-display text-[18px] leading-6 text-[#1b1c19]">
            {widget.title}
          </h3>
          <p className="mt-0.5 text-[11px] uppercase tracking-[0.08em] text-[#717973]">
            {widgetTypeLabel(widget.type)} · {metricLabel(widget.metric)}
            {widget.tableSource ? ` · ${tableSourceLabel(widget.tableSource)}` : ""}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <IconButton
            disabled={index === 0}
            label={`Move ${widget.title} up`}
            onClick={onMoveUp}
            icon="arrow_upward"
          />
          <IconButton
            disabled={index === total - 1}
            label={`Move ${widget.title} down`}
            onClick={onMoveDown}
            icon="arrow_downward"
          />
          <IconButton label={`Remove ${widget.title}`} onClick={onRemove} icon="close" />
        </div>
      </div>
      <div className="pt-4">
        <WidgetPreviewBody
          metric={widget.metric}
          preview={widget.preview}
          tableSource={widget.tableSource}
          type={widget.type}
        />
      </div>
      <p className="mt-4 border-t border-[#e3e3dd] pt-3 font-mono text-[10px] leading-4 text-[#717973]">
        Stored result {widget.resultId}
      </p>
    </article>
  );
}

function IconButton({
  disabled,
  icon,
  label,
  onClick,
}: {
  disabled?: boolean;
  icon: string;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      aria-label={label}
      className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[#717973] transition-colors hover:bg-[#f5f4ee] hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-40"
      disabled={disabled}
      onClick={onClick}
      title={label}
      type="button"
    >
      <span aria-hidden="true" className="home-icon text-[18px]">
        {icon}
      </span>
    </button>
  );
}

export function WidgetPreviewBody({
  metric,
  preview,
  tableSource,
  type,
}: {
  metric: MetricName;
  preview: WidgetPreview;
  tableSource?: TableSource;
  type: WidgetType;
}) {
  return (
    <div className="flex flex-col gap-3">
      {!preview.available ? (
        <div
          className="rounded-lg border border-[#f4b8b2] bg-[#fdf0ee] p-3"
          role="status"
        >
          <p className="text-[12px] font-semibold text-[#932a22]">
            {preview.reasonCode ?? "METRIC_UNAVAILABLE"}
          </p>
          <p className="mt-1 text-[13px] leading-5 text-[#414943]">
            {preview.reason ?? "The stored result reports this metric as unavailable."}
          </p>
        </div>
      ) : (
        <PreviewValue
          metric={metric}
          preview={preview}
          tableSource={tableSource}
          type={type}
        />
      )}

      {preview.warnings.length > 0 ? (
        <ul className="flex flex-col gap-1 rounded-lg bg-[#f5f4ee] p-3 text-[12px] leading-4 text-[#414943]">
          {preview.warnings.map((warning) => (
            <li key={`${warning.code}-${warning.count}`}>
              <span className="font-mono text-[11px] text-[#717973]">{warning.code}</span>{" "}
              {warning.message}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function PreviewValue({
  metric,
  preview,
  tableSource,
  type,
}: {
  metric: MetricName;
  preview: WidgetPreview;
  tableSource?: TableSource;
  type: WidgetType;
}) {
  if (type === "kpi") {
    const result = preview.metrics?.[0];
    return (
      <div>
        <p className="font-display text-[34px] leading-10 tabular-nums text-[#1b1c19]">
          {formatMetricValue(result?.value ?? null, preview.unit)}
        </p>
        <p className="mt-1 text-[12px] text-[#717973]">
          {metricLabel(metric)} · {unitLabel(preview.unit)}
        </p>
      </div>
    );
  }

  if (type === "line" && preview.series) {
    return (
      <div className="flex flex-col gap-2">
        <LinePreview preview={preview} />
        <DataTableToggle summary="View series as table">
          <SeriesTable preview={preview} />
        </DataTableToggle>
      </div>
    );
  }

  if (type === "bar" && preview.groups) {
    return (
      <div className="flex flex-col gap-2">
        <BarPreview preview={preview} />
        <DataTableToggle summary="View groups as table">
          <GroupsTable preview={preview} />
        </DataTableToggle>
      </div>
    );
  }

  return <TablePreview preview={preview} tableSource={tableSource ?? "metrics"} />;
}

function LinePreview({ preview }: { preview: WidgetPreview }) {
  const buckets = preview.series?.buckets ?? [];
  const values = buckets
    .map((bucket) => bucket.value)
    .filter((value): value is number => value !== null);
  const max = values.length > 0 ? Math.max(...values) : 0;
  const min = values.length > 0 ? Math.min(...values) : 0;
  const span = max - min || 1;
  const width = 560;
  const height = 140;
  const step = buckets.length > 1 ? width / (buckets.length - 1) : width;
  const points = buckets.map((bucket, index) => {
    const x = step * index;
    const y =
      bucket.value === null
        ? null
        : height - ((bucket.value - min) / span) * (height - 12) - 6;
    return { bucket, x, y };
  });

  const segments: Array<Array<{ x: number; y: number }>> = [];
  let current: Array<{ x: number; y: number }> = [];
  for (const point of points) {
    if (point.y === null) {
      if (current.length > 0) segments.push(current);
      current = [];
      continue;
    }
    current.push({ x: point.x, y: point.y });
  }
  if (current.length > 0) segments.push(current);

  return (
    <div>
      <svg
        aria-label={`${metricLabel(preview.series?.metric ?? "revenue")} time series`}
        className="h-36 w-full overflow-visible"
        preserveAspectRatio="none"
        role="img"
        viewBox={`0 0 ${width} ${height}`}
      >
        <line
          stroke="#e3e3dd"
          strokeWidth="1"
          x1="0"
          x2={width}
          y1={height}
          y2={height}
        />
        {segments.map((segment, index) =>
          segment.length > 1 ? (
            <path
              d={segment
                .map(
                  (point, pointIndex) =>
                    `${pointIndex === 0 ? "M" : "L"}${point.x.toFixed(1)} ${point.y.toFixed(1)}`,
                )
                .join(" ")}
              fill="none"
              key={`segment-${index}`}
              stroke="#2f5844"
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="2"
            />
          ) : segment[0] ? (
            <circle
              cx={segment[0].x}
              cy={segment[0].y}
              fill="#2f5844"
              key={`point-${index}`}
              r="3"
            />
          ) : null,
        )}
      </svg>
      <div className="flex justify-between text-[11px] text-[#717973]">
        <span>{buckets[0] ? formatBucketLabel(buckets[0].start) : "—"}</span>
        <span>
          {buckets.length > 0
            ? formatBucketLabel(buckets[buckets.length - 1]!.start)
            : "—"}
        </span>
      </div>
    </div>
  );
}

function BarPreview({ preview }: { preview: WidgetPreview }) {
  const items = preview.groups?.items ?? [];
  const values = items
    .map((item) => item.metric_value)
    .filter((value): value is number => value !== null);
  const max = values.length > 0 ? Math.max(...values.map(Math.abs)) : 0;
  return (
    <div className="flex flex-col gap-2.5">
      {items.map((item) => (
        <div className="flex flex-col gap-1" key={item.value}>
          <div className="flex items-center justify-between gap-3 text-[12px]">
            <span className="truncate font-medium text-[#1b1c19]">
              {item.value === "__other__" ? "Other groups" : item.value}
            </span>
            <span className="shrink-0 font-mono tabular-nums text-[#414943]">
              {formatMetricValue(item.metric_value, preview.unit)}
            </span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-[#efeee8]">
            <div
              className="h-full rounded-full bg-[#47715b]"
              style={{
                width: `${
                  max === 0 || item.metric_value === null
                    ? 0
                    : Math.min(100, (Math.abs(item.metric_value) / max) * 100)
                }%`,
              }}
            />
          </div>
        </div>
      ))}
      {preview.groups && preview.groups.other_group_count > 0 ? (
        <p className="text-[11px] text-[#717973]">
          {preview.groups.other_group_count} further groups are stored in the other
          bucket.
        </p>
      ) : null}
    </div>
  );
}

function TablePreview({
  preview,
  tableSource,
}: {
  preview: WidgetPreview;
  tableSource: TableSource;
}) {
  if (tableSource === "groups") return <GroupsTable preview={preview} />;
  if (tableSource === "series") return <SeriesTable preview={preview} />;
  if (tableSource === "comparison") return <ComparisonTable preview={preview} />;
  return <MetricsTable preview={preview} />;
}

function MetricsTable({ preview }: { preview: WidgetPreview }) {
  return (
    <table className="w-full text-left text-[12px]">
      <thead className="border-b border-[#e3e3dd] text-[11px] uppercase tracking-[0.08em] text-[#717973]">
        <tr>
          <th className="py-2 pr-3 font-medium" scope="col">
            Metric
          </th>
          <th className="py-2 pr-3 text-right font-medium" scope="col">
            Value
          </th>
          <th className="py-2 font-medium" scope="col">
            Status
          </th>
        </tr>
      </thead>
      <tbody className="divide-y divide-[#e3e3dd]/70">
        {(preview.metrics ?? []).map((item) => (
          <tr key={item.metric}>
            <td className="py-2 pr-3 text-[#1b1c19]">{metricLabel(item.metric)}</td>
            <td className="py-2 pr-3 text-right font-mono tabular-nums text-[#414943]">
              {item.available ? formatMetricValue(item.value, item.unit) : "—"}
            </td>
            <td className="py-2 text-[#717973]">
              {item.available
                ? unitLabel(item.unit)
                : (item.reason_code ?? "Unavailable")}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function GroupsTable({ preview }: { preview: WidgetPreview }) {
  return (
    <table className="w-full text-left text-[12px]">
      <thead className="border-b border-[#e3e3dd] text-[11px] uppercase tracking-[0.08em] text-[#717973]">
        <tr>
          <th className="py-2 pr-3 font-medium" scope="col">
            Group
          </th>
          <th className="py-2 text-right font-medium" scope="col">
            Value
          </th>
        </tr>
      </thead>
      <tbody className="divide-y divide-[#e3e3dd]/70">
        {(preview.groups?.items ?? []).map((item) => (
          <tr key={item.value}>
            <td className="py-2 pr-3 text-[#1b1c19]">
              {item.value === "__other__" ? "Other groups" : item.value}
            </td>
            <td className="py-2 text-right font-mono tabular-nums text-[#414943]">
              {formatMetricValue(item.metric_value, preview.unit)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function SeriesTable({ preview }: { preview: WidgetPreview }) {
  return (
    <table className="w-full text-left text-[12px]">
      <thead className="border-b border-[#e3e3dd] text-[11px] uppercase tracking-[0.08em] text-[#717973]">
        <tr>
          <th className="py-2 pr-3 font-medium" scope="col">
            Start
          </th>
          <th className="py-2 pr-3 font-medium" scope="col">
            End
          </th>
          <th className="py-2 text-right font-medium" scope="col">
            Value
          </th>
        </tr>
      </thead>
      <tbody className="divide-y divide-[#e3e3dd]/70">
        {(preview.series?.buckets ?? []).map((bucket) => (
          <tr key={bucket.start}>
            <td className="py-2 pr-3 text-[#1b1c19]">
              {formatBucketLabel(bucket.start)}
            </td>
            <td className="py-2 pr-3 text-[#717973]">{formatBucketLabel(bucket.end)}</td>
            <td className="py-2 text-right font-mono tabular-nums text-[#414943]">
              {formatMetricValue(bucket.value, preview.unit)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ComparisonTable({ preview }: { preview: WidgetPreview }) {
  const comparison = preview.comparison;
  if (!comparison)
    return <p className="text-[12px] text-[#717973]">No comparison stored.</p>;

  return (
    <div className="flex flex-col gap-4">
      <table className="w-full text-left text-[12px]">
        <thead className="border-b border-[#e3e3dd] text-[11px] uppercase tracking-[0.08em] text-[#717973]">
          <tr>
            <th className="py-2 pr-3 font-medium" scope="col">
              Metric
            </th>
            <th className="py-2 pr-3 text-right font-medium" scope="col">
              Period A
            </th>
            <th className="py-2 pr-3 text-right font-medium" scope="col">
              Period B
            </th>
            <th className="py-2 text-right font-medium" scope="col">
              Change
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#e3e3dd]/70">
          {comparison.metrics.map((item) => (
            <tr key={item.metric}>
              <td className="py-2 pr-3 text-[#1b1c19]">{metricLabel(item.metric)}</td>
              <td className="py-2 pr-3 text-right font-mono tabular-nums text-[#414943]">
                {formatMetricValue(item.period_a, item.unit)}
              </td>
              <td className="py-2 pr-3 text-right font-mono tabular-nums text-[#414943]">
                {formatMetricValue(item.period_b, item.unit)}
              </td>
              <td className="py-2 text-right font-mono tabular-nums text-[#414943]">
                {formatChangePercent(item.change_percent)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {comparison.contribution ? (
        comparison.contribution.suppressed ? (
          <p className="rounded-lg bg-[#f5f4ee] p-3 text-[12px] text-[#717973]">
            Contribution is suppressed because the stored total change is below the
            reporting threshold.
          </p>
        ) : (
          <table className="w-full text-left text-[12px]">
            <caption className="pb-2 text-left text-[11px] uppercase tracking-[0.08em] text-[#717973]">
              Group contribution
            </caption>
            <thead className="border-b border-[#e3e3dd] text-[11px] uppercase tracking-[0.08em] text-[#717973]">
              <tr>
                <th className="py-2 pr-3 font-medium" scope="col">
                  Group
                </th>
                <th className="py-2 pr-3 text-right font-medium" scope="col">
                  Period A
                </th>
                <th className="py-2 pr-3 text-right font-medium" scope="col">
                  Period B
                </th>
                <th className="py-2 text-right font-medium" scope="col">
                  Contribution
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e3e3dd]/70">
              {comparison.contribution.items.map((item) => (
                <tr key={item.value}>
                  <td className="py-2 pr-3 text-[#1b1c19]">
                    {item.value === "__other__" ? "Other groups" : item.value}
                  </td>
                  <td className="py-2 pr-3 text-right font-mono tabular-nums text-[#414943]">
                    {formatMetricValue(item.period_a, preview.unit)}
                  </td>
                  <td className="py-2 pr-3 text-right font-mono tabular-nums text-[#414943]">
                    {formatMetricValue(item.period_b, preview.unit)}
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums text-[#414943]">
                    {formatChangePercent(item.contribution_percent)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )
      ) : null}
    </div>
  );
}

function DataTableToggle({
  children,
  summary,
}: {
  children: React.ReactNode;
  summary: string;
}) {
  return (
    <details className="rounded-lg bg-[#f5f4ee]/60 px-3 py-2">
      <summary className="cursor-pointer text-[12px] font-medium text-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2">
        {summary}
      </summary>
      <div className="mt-2 overflow-x-auto">{children}</div>
    </details>
  );
}
