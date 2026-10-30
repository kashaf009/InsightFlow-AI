"use client";

import Link from "next/link";
import React from "react";

import type { Dataset } from "@/lib/api/datasets";

import { formatDate, formatNumber } from "./DatasetStates";

export type DatasetView =
  | "profile"
  | "preview"
  | "columns"
  | "cleaning"
  | "validation"
  | "versions";

const VIEW_PATHS: Record<DatasetView, string> = {
  profile: "profile",
  preview: "preview",
  columns: "columns",
  cleaning: "cleaning",
  validation: "validation",
  versions: "versions",
};

export function datasetViewHref(
  projectId: string,
  datasetId: string,
  view: DatasetView,
): string {
  return `/projects/${encodeURIComponent(projectId)}/datasets/${encodeURIComponent(
    datasetId,
  )}/${VIEW_PATHS[view]}`;
}

export function DatasetShell({
  actions,
  children,
  dataset,
  datasetId,
  projectId,
  view,
}: {
  actions?: React.ReactNode;
  children: React.ReactNode;
  dataset: Dataset | null;
  datasetId: string;
  projectId: string;
  view: DatasetView;
}) {
  return (
    <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-5 py-8 sm:px-6 lg:gap-8 lg:px-8 lg:py-10">
      <DatasetHeader
        actions={actions}
        dataset={dataset}
        datasetId={datasetId}
        projectId={projectId}
        view={view}
      />
      {children}
    </div>
  );
}

function DatasetHeader({
  actions,
  dataset,
  datasetId,
  projectId,
  view,
}: {
  actions?: React.ReactNode;
  dataset: Dataset | null;
  datasetId: string;
  projectId: string;
  view: DatasetView;
}) {
  const encodedProjectId = encodeURIComponent(projectId);
  const datasetName = dataset?.name ?? "Dataset";
  const sourceFilename = dataset?.source_filename ?? "Source file";
  const rowCount = dataset?.row_count;
  const columnCount = dataset?.column_count;
  const ingestionStatus = dataset?.ingestion_run?.status;
  const isReady = dataset?.raw_version.parquet_ready === true;

  return (
    <header className="flex flex-col gap-5">
      <nav
        aria-label="Breadcrumb"
        className="flex flex-wrap items-center gap-2 text-[12px] text-[#717973]"
      >
        <Link className="transition-colors hover:text-[#1b1c19]" href="/projects">
          Projects
        </Link>
        <span aria-hidden="true" className="text-[#c1c8c1]">
          /
        </span>
        <Link
          className="transition-colors hover:text-[#1b1c19]"
          href={`/projects/${encodedProjectId}/datasets/upload`}
        >
          Datasets
        </Link>
        <span aria-hidden="true" className="text-[#c1c8c1]">
          /
        </span>
        <span className="font-medium text-[#1b1c19]">{sourceFilename}</span>
      </nav>

      <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="truncate font-display text-[30px] font-normal leading-9 tracking-[-0.02em] text-[#1b1c19] sm:text-[36px]">
              {datasetName}
            </h1>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#d2e8d8] px-2.5 py-0.5 text-[12px] font-medium text-[#2f5844]">
              <span
                aria-hidden="true"
                className={`h-1.5 w-1.5 rounded-full ${isReady ? "bg-[#2f5844]" : "bg-[#932a22]"}`}
              />
              {isReady ? "Engine synced" : formatRunStatus(ingestionStatus)}
            </span>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px] text-[#414943]">
            <span className="font-semibold tabular-nums text-[#1b1c19]">
              {formatCount(rowCount)}
            </span>
            <span>rows</span>
            <span aria-hidden="true" className="text-[#c1c8c1]">
              •
            </span>
            <span className="font-semibold tabular-nums text-[#1b1c19]">
              {formatCount(columnCount)}
            </span>
            <span>columns</span>
            <span aria-hidden="true" className="text-[#c1c8c1]">
              •
            </span>
            <span className="text-[#717973]">
              Uploaded {formatDate(dataset?.created_at)}
            </span>
          </div>
        </div>
        {actions ? <div className="self-start md:self-auto">{actions}</div> : null}
      </div>

      <DatasetTabs
        columnCount={columnCount}
        datasetId={datasetId}
        projectId={projectId}
        view={view}
      />
    </header>
  );
}

function DatasetTabs({
  columnCount,
  datasetId,
  projectId,
  view,
}: {
  columnCount: number | null | undefined;
  datasetId: string;
  projectId: string;
  view: DatasetView;
}) {
  const tabs: Array<{ view: DatasetView; label: string; count?: string }> = [
    { view: "profile", label: "Overview" },
    { view: "preview", label: "Preview" },
    {
      view: "columns",
      label: "Columns",
      count: columnCount ? String(columnCount) : undefined,
    },
    { view: "cleaning", label: "Cleaning" },
    { view: "validation", label: "Validation" },
    { view: "versions", label: "Versions" },
  ];

  return (
    <nav
      aria-label="Dataset navigation"
      className="flex items-center gap-1 overflow-x-auto rounded-xl bg-[#f5f4ee] p-1.5"
    >
      {tabs.map((tab) => {
        const active = tab.view === view;
        return (
          <Link
            aria-current={active ? "page" : undefined}
            className={`flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-3.5 py-2 text-[13px] transition-colors focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 ${
              active
                ? "bg-white font-semibold text-[#1b1c19] shadow-[0_1px_2px_rgba(20,32,25,0.06)]"
                : "text-[#414943] hover:bg-white/60 hover:text-[#1b1c19]"
            }`}
            href={datasetViewHref(projectId, datasetId, tab.view)}
            key={tab.view}
          >
            {active ? (
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-[#2f5844]"
              />
            ) : null}
            {tab.label}
            {tab.count ? (
              <span className="text-[11px] text-[#717973]">{tab.count}</span>
            ) : null}
          </Link>
        );
      })}
    </nav>
  );
}

function formatRunStatus(status: string | undefined): string {
  if (!status) return "Preparing";
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function formatCount(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : formatNumber(value);
}
