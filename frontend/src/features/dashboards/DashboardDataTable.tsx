"use client";

import React from "react";

import type {
  ComparisonResult,
  MetricGroups,
  MetricResult,
  MetricSeries,
} from "@/lib/api/metrics";

import {
  formatBucketLabel,
  formatChangePercent,
  formatMetricValue,
  metricLabel,
  unitLabel,
} from "./dashboard-model";

const tableWrapperClassName = "max-h-80 overflow-auto";
const headerClassName =
  "sticky top-0 z-10 border-b border-[#1b3d6b] bg-[#071733]/85 text-[11px] uppercase tracking-[0.08em] text-[#7f9ab9]";
const headCellClassName = "whitespace-nowrap px-2 py-2 font-medium";
const bodyClassName = "divide-y divide-[#1b3d6b]/70 text-[12px]";
const cellClassName = "px-2 py-2";
const numericClassName =
  "whitespace-nowrap px-2 py-2 text-right font-mono tabular-nums text-[#b6c9e2]";

export function DashboardMetricsTable({ metrics }: { metrics: MetricResult[] }) {
  if (metrics.length === 0) return <TableEmpty message="No stored metric totals." />;

  return (
    <div className={tableWrapperClassName}>
      <table className="w-full text-left text-[12px]">
        <caption className="sr-only">Stored metric totals</caption>
        <thead className={headerClassName}>
          <tr>
            <th className={headCellClassName} scope="col">
              Metric
            </th>
            <th className={`${headCellClassName} text-right`} scope="col">
              Value
            </th>
            <th className={headCellClassName} scope="col">
              Unit
            </th>
            <th className={headCellClassName} scope="col">
              Status
            </th>
          </tr>
        </thead>
        <tbody className={bodyClassName}>
          {metrics.map((item) => (
            <tr key={item.metric}>
              <th className="px-2 py-2 font-medium text-[#eef7ff]" scope="row">
                {metricLabel(item.metric)}
              </th>
              <td className={numericClassName}>
                {item.available ? formatMetricValue(item.value, item.unit) : "—"}
              </td>
              <td className={`${cellClassName} text-[#7f9ab9]`}>
                {unitLabel(item.unit)}
              </td>
              <td className={`${cellClassName} text-[#7f9ab9]`}>
                {item.available ? "Available" : (item.reason_code ?? "Unavailable")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DashboardGroupsTable({
  groups,
  unit,
}: {
  groups: MetricGroups;
  unit: MetricResult["unit"];
}) {
  if (groups.items.length === 0) return <TableEmpty message="No stored groups." />;

  return (
    <div className={tableWrapperClassName}>
      <table className="w-full text-left text-[12px]">
        <caption className="sr-only">Stored grouped values</caption>
        <thead className={headerClassName}>
          <tr>
            <th className={headCellClassName} scope="col">
              Group
            </th>
            <th className={`${headCellClassName} text-right`} scope="col">
              Value
            </th>
          </tr>
        </thead>
        <tbody className={bodyClassName}>
          {groups.items.map((item) => (
            <tr key={item.value}>
              <th className="px-2 py-2 font-medium text-[#eef7ff]" scope="row">
                {item.value === "__other__" ? "Other groups" : item.value}
              </th>
              <td className={numericClassName}>
                {formatMetricValue(item.metric_value, unit)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {groups.other_group_count > 0 ? (
        <p className="border-t border-[#1b3d6b] px-2 py-2 text-[11px] leading-4 text-[#7f9ab9]">
          {groups.other_group_count} further groups are stored in the other bucket.
        </p>
      ) : null}
    </div>
  );
}

export function DashboardSeriesTable({
  series,
  unit,
}: {
  series: MetricSeries;
  unit: MetricResult["unit"];
}) {
  if (series.buckets.length === 0)
    return <TableEmpty message="No stored time buckets." />;

  return (
    <div className={tableWrapperClassName}>
      <table className="w-full text-left text-[12px]">
        <caption className="sr-only">Stored time buckets</caption>
        <thead className={headerClassName}>
          <tr>
            <th className={headCellClassName} scope="col">
              Start
            </th>
            <th className={headCellClassName} scope="col">
              End
            </th>
            <th className={`${headCellClassName} text-right`} scope="col">
              Value
            </th>
          </tr>
        </thead>
        <tbody className={bodyClassName}>
          {series.buckets.map((bucket) => (
            <tr key={bucket.start}>
              <th
                className="whitespace-nowrap px-2 py-2 font-medium text-[#eef7ff]"
                scope="row"
              >
                {formatBucketLabel(bucket.start)}
              </th>
              <td className={`${cellClassName} whitespace-nowrap text-[#7f9ab9]`}>
                {formatBucketLabel(bucket.end)}
              </td>
              <td className={numericClassName}>
                {formatMetricValue(bucket.value, unit)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DashboardComparisonTable({
  comparison,
  unit,
}: {
  comparison: ComparisonResult;
  unit: MetricResult["unit"];
}) {
  return (
    <div className={`${tableWrapperClassName} flex flex-col gap-5`}>
      <table className="w-full text-left text-[12px]">
        <caption className="sr-only">Stored period comparison</caption>
        <thead className={headerClassName}>
          <tr>
            <th className={headCellClassName} scope="col">
              Metric
            </th>
            <th className={`${headCellClassName} text-right`} scope="col">
              Period A
            </th>
            <th className={`${headCellClassName} text-right`} scope="col">
              Period B
            </th>
            <th className={`${headCellClassName} text-right`} scope="col">
              Change
            </th>
          </tr>
        </thead>
        <tbody className={bodyClassName}>
          {comparison.metrics.map((item) => (
            <tr key={item.metric}>
              <th className="px-2 py-2 font-medium text-[#eef7ff]" scope="row">
                {metricLabel(item.metric)}
              </th>
              <td className={numericClassName}>
                {formatMetricValue(item.period_a, item.unit)}
              </td>
              <td className={numericClassName}>
                {formatMetricValue(item.period_b, item.unit)}
              </td>
              <td className={numericClassName}>
                {formatChangePercent(item.change_percent)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {comparison.contribution ? (
        comparison.contribution.suppressed ? (
          <p className="rounded-lg bg-[#0a1e3e] p-3 text-[12px] leading-5 text-[#7f9ab9]">
            Contribution is suppressed because the stored total change is below the
            reporting threshold.
          </p>
        ) : (
          <table className="w-full text-left text-[12px]">
            <caption className="px-2 pb-2 text-left text-[11px] uppercase tracking-[0.08em] text-[#7f9ab9]">
              Group contribution
            </caption>
            <thead className={headerClassName}>
              <tr>
                <th className={headCellClassName} scope="col">
                  Group
                </th>
                <th className={`${headCellClassName} text-right`} scope="col">
                  Period A
                </th>
                <th className={`${headCellClassName} text-right`} scope="col">
                  Period B
                </th>
                <th className={`${headCellClassName} text-right`} scope="col">
                  Contribution
                </th>
              </tr>
            </thead>
            <tbody className={bodyClassName}>
              {comparison.contribution.items.map((item) => (
                <tr key={item.value}>
                  <th className="px-2 py-2 font-medium text-[#eef7ff]" scope="row">
                    {item.value === "__other__" ? "Other groups" : item.value}
                  </th>
                  <td className={numericClassName}>
                    {formatMetricValue(item.period_a, unit)}
                  </td>
                  <td className={numericClassName}>
                    {formatMetricValue(item.period_b, unit)}
                  </td>
                  <td className={numericClassName}>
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

function TableEmpty({ message }: { message: string }) {
  return <p className="py-4 text-[12px] text-[#7f9ab9]">{message}</p>;
}
