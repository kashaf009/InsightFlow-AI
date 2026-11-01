"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";

import {
  isSessionError,
  toRequestFailure,
  type RequestFailure,
} from "@/features/datasets/DatasetStates";
import {
  createExport,
  getExport,
  type ExportDetail,
  type ExportKind,
} from "@/lib/api/exports";
import type { Report } from "@/lib/api/reports";
import { listDatasetVersions, type DatasetVersionItem } from "@/lib/api/versions";

import {
  chooseCsvVersion,
  exportKindLabel,
  formatExportExpiry,
  formatExportTimestamp,
} from "./export-model";

const focusableSelector =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function ExportDialog({
  accessToken,
  onClose,
  onSessionExpired,
  projectId,
  report,
  triggerRef,
}: {
  accessToken: string;
  onClose: () => void;
  onSessionExpired: () => void;
  projectId: string;
  report: Report;
  triggerRef: React.RefObject<HTMLButtonElement | null>;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const [kind, setKind] = useState<ExportKind>("report");
  const [versions, setVersions] = useState<DatasetVersionItem[] | null>(null);
  const [versionsFailure, setVersionsFailure] = useState<RequestFailure | null>(null);
  const [selectedVersionId, setSelectedVersionId] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [createFailure, setCreateFailure] = useState<RequestFailure | null>(null);
  const [exportDetail, setExportDetail] = useState<ExportDetail | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [refreshFailure, setRefreshFailure] = useState<RequestFailure | null>(null);

  const loadVersions = useCallback(async () => {
    setVersions(null);
    setVersionsFailure(null);
    try {
      const response = await listDatasetVersions(accessToken, report.dataset_id);
      setVersions(response.versions);
      setSelectedVersionId((current) => {
        if (
          current &&
          response.versions.some(
            (version) => version.id === current && version.parquet_ready,
          )
        ) {
          return current;
        }
        return chooseCsvVersion(response.versions, report.dataset_versions)?.id ?? "";
      });
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setVersionsFailure(toRequestFailure(error));
      }
    }
  }, [accessToken, onSessionExpired, report.dataset_id, report.dataset_versions]);

  useEffect(() => {
    void loadVersions();
  }, [loadVersions]);

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    const trigger = triggerRef.current;
    document.body.style.overflow = "hidden";
    dialogRef.current?.focus();
    return () => {
      document.body.style.overflow = previousOverflow;
      trigger?.focus();
    };
  }, [triggerRef]);

  function handleKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.stopPropagation();
      onClose();
      return;
    }
    if (event.key !== "Tab") return;

    const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(focusableSelector);
    if (!focusable || focusable.length === 0) return;

    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    const active = document.activeElement;
    const insideDialog =
      active instanceof Node && Boolean(dialogRef.current?.contains(active));

    if (!insideDialog) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
      return;
    }
    if (event.shiftKey && (active === first || active === dialogRef.current)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  function selectKind(nextKind: ExportKind) {
    setKind(nextKind);
    setCreateFailure(null);
    setExportDetail(null);
    setRefreshFailure(null);
  }

  async function handleCreate() {
    setIsCreating(true);
    setCreateFailure(null);
    setRefreshFailure(null);
    try {
      const payload =
        kind === "csv"
          ? {
              kind,
              dataset_id: report.dataset_id,
              ...(selectedVersionId ? { dataset_version_id: selectedVersionId } : {}),
            }
          : { kind, dashboard_id: report.dashboard_id };
      const response = await createExport(accessToken, projectId, payload);
      setExportDetail(response);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setCreateFailure(toRequestFailure(error));
      }
    } finally {
      setIsCreating(false);
    }
  }

  async function handleRefreshLink() {
    if (!exportDetail) return;
    setIsRefreshing(true);
    setRefreshFailure(null);
    try {
      const response = await getExport(accessToken, exportDetail.id);
      setExportDetail(response);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setRefreshFailure(toRequestFailure(error));
      }
    } finally {
      setIsRefreshing(false);
    }
  }

  const readyVersions = versions?.filter((version) => version.parquet_ready) ?? [];
  const isLoadingVersions = versions === null && versionsFailure === null;
  const csvUnavailable =
    !isLoadingVersions && !versionsFailure && readyVersions.length === 0;
  const createDisabled =
    isCreating ||
    (kind === "csv" &&
      (isLoadingVersions ||
        Boolean(versionsFailure) ||
        !selectedVersionId ||
        csvUnavailable));

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="presentation"
    >
      <button
        aria-label="Close export dialog"
        className="absolute inset-0 bg-[#142019]/30 backdrop-blur-[2px]"
        onClick={onClose}
        type="button"
      />
      <div
        aria-describedby="export-dialog-description"
        aria-labelledby="export-dialog-title"
        aria-modal="true"
        className="relative z-10 max-h-[calc(100vh-2rem)] w-full max-w-lg overflow-y-auto rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_12px_32px_rgba(20,32,25,0.08)] focus:outline-none sm:p-8"
        onKeyDown={handleKeyDown}
        ref={dialogRef}
        role="dialog"
        tabIndex={-1}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#4f6356]">
              Private download
            </p>
            <h2
              className="mt-1 font-display text-[26px] leading-8 tracking-[-0.01em] text-[#1b1c19]"
              id="export-dialog-title"
            >
              Export report data
            </h2>
            <p
              className="mt-2 text-[13px] leading-5 text-[#414943]"
              id="export-dialog-description"
            >
              Choose a format for {report.dashboard_title}. Exports contain persisted
              values only and are available through a short-lived private link.
            </p>
          </div>
          <button
            aria-label="Close export dialog"
            className="rounded-md p-1 text-[#717973] transition-colors hover:bg-[#f5f4ee] hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            onClick={onClose}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[20px]">
              close
            </span>
          </button>
        </div>

        <fieldset className="mt-6">
          <legend className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#717973]">
            Format
          </legend>
          <div className="mt-2 flex flex-col gap-2">
            <label
              className={`flex cursor-pointer items-start gap-3 rounded-lg border p-4 transition-colors ${
                kind === "report"
                  ? "border-[#47715b] bg-[#f5f4ee]"
                  : "border-[#e3e3dd] bg-white hover:bg-[#faf9f3]"
              }`}
            >
              <input
                checked={kind === "report"}
                className="mt-1 accent-[#47715b]"
                name="export-format"
                onChange={() => selectKind("report")}
                type="radio"
                value="report"
              />
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[14px] font-semibold text-[#1b1c19]">
                    HTML report (.html)
                  </span>
                  <span className="rounded bg-[#d2e8d8] px-2 py-0.5 text-[11px] font-medium text-[#2f5844]">
                    Standalone
                  </span>
                </span>
                <span className="mt-1 block text-[12px] leading-5 text-[#414943]">
                  Persisted KPI values, stored quality notes, methodology, and the labeled
                  findings placeholder in one self-contained document.
                </span>
              </span>
            </label>

            <label
              className={`flex cursor-pointer items-start gap-3 rounded-lg border p-4 transition-colors ${
                kind === "csv"
                  ? "border-[#47715b] bg-[#f5f4ee]"
                  : "border-[#e3e3dd] bg-white hover:bg-[#faf9f3]"
              }`}
            >
              <input
                checked={kind === "csv"}
                className="mt-1 accent-[#47715b]"
                name="export-format"
                onChange={() => selectKind("csv")}
                type="radio"
                value="csv"
              />
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[14px] font-semibold text-[#1b1c19]">
                    CSV data (.csv)
                  </span>
                  <span className="rounded bg-[#efeee8] px-2 py-0.5 text-[11px] font-medium text-[#414943]">
                    Flat file
                  </span>
                </span>
                <span className="mt-1 block text-[12px] leading-5 text-[#414943]">
                  One immutable dataset version. Formula-leading headers and cells are
                  escaped for safe spreadsheet import.
                </span>
              </span>
            </label>
          </div>
        </fieldset>

        {kind === "csv" ? (
          <div className="mt-4 rounded-lg border border-[#e3e3dd] bg-[#faf9f3] p-4">
            <label
              className="block text-[11px] font-semibold uppercase tracking-[0.1em] text-[#717973]"
              htmlFor="export-dataset-version"
            >
              Dataset version
            </label>
            {isLoadingVersions ? (
              <p aria-live="polite" className="mt-2 text-[13px] text-[#717973]">
                Loading exportable versions…
              </p>
            ) : versionsFailure ? (
              <div className="mt-2" role="alert">
                <p className="text-[13px] leading-5 text-[#932a22]">
                  {versionsFailure.message}
                </p>
                <button
                  className="mt-2 rounded-md border border-[#932a22] px-3 py-1.5 text-[12px] font-semibold text-[#932a22] transition-colors hover:bg-[#ffdad6] focus:outline-none focus:ring-2 focus:ring-[#d95d50] focus:ring-offset-2"
                  onClick={() => void loadVersions()}
                  type="button"
                >
                  Retry versions
                </button>
              </div>
            ) : csvUnavailable ? (
              <p className="mt-2 text-[13px] leading-5 text-[#414943]">
                No exportable dataset version is ready yet. Finish cleaning this dataset,
                then try again.
              </p>
            ) : (
              <>
                <select
                  className="mt-2 w-full rounded-md border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] leading-5 text-[#1b1c19] focus:border-[#47715b] focus:outline-none focus:ring-1 focus:ring-[#47715b]"
                  id="export-dataset-version"
                  onChange={(event) => {
                    setSelectedVersionId(event.target.value);
                    setCreateFailure(null);
                    setExportDetail(null);
                  }}
                  value={selectedVersionId}
                >
                  {readyVersions.map((version) => (
                    <option key={version.id} value={version.id}>
                      v{version.version} · {version.kind} ·{" "}
                      {version.row_count === null
                        ? "row count unavailable"
                        : `${version.row_count.toLocaleString("en-US")} rows`}
                    </option>
                  ))}
                </select>
                <p className="mt-2 text-[12px] leading-5 text-[#717973]">
                  The report uses dataset{" "}
                  {report.dataset_versions.length > 0
                    ? report.dataset_versions.map((version) => `v${version}`).join(", ")
                    : "versions that were not stored"}
                  . Choose the version you want to export.
                </p>
              </>
            )}
          </div>
        ) : null}

        {createFailure ? (
          <div
            aria-live="assertive"
            className="mt-4 rounded-lg border border-[#f4b8b2] bg-[#fdf0ee] p-4"
            role="alert"
          >
            <p className="text-[13px] font-semibold text-[#932a22]">
              {createFailure.message}
            </p>
            <p className="mt-1 text-[12px] leading-5 text-[#414943]">
              {createFailure.nextStep}
            </p>
            {createFailure.requestId ? (
              <p className="mt-2 font-mono text-[11px] text-[#717973]">
                Request ID: {createFailure.requestId}
              </p>
            ) : null}
          </div>
        ) : null}

        {exportDetail ? (
          <div
            aria-live="polite"
            className="mt-4 rounded-lg border border-[#b6ccbd] bg-[#d2e8d8]/40 p-4"
            role="status"
          >
            <div className="flex items-start gap-3">
              <span
                aria-hidden="true"
                className="home-icon mt-0.5 text-[20px] text-[#2f5844]"
              >
                check_circle
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-[14px] font-semibold text-[#1b1c19]">
                  {exportKindLabel(exportDetail.kind)} ready
                </p>
                <p className="mt-1 break-all font-mono text-[12px] leading-5 text-[#414943]">
                  {exportDetail.filename}
                </p>
                <p className="mt-1 text-[12px] leading-5 text-[#717973]">
                  {formatExportExpiry(exportDetail.expires_at)} ·{" "}
                  {formatExportTimestamp(exportDetail.expires_at)}
                </p>
                {refreshFailure ? (
                  <p className="mt-2 text-[12px] leading-5 text-[#932a22]" role="alert">
                    {refreshFailure.message} {refreshFailure.nextStep}
                  </p>
                ) : null}
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <a
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#47715b] px-3.5 py-2 text-[13px] font-semibold text-white transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                    download={exportDetail.filename}
                    href={exportDetail.download_url}
                    rel="noreferrer"
                  >
                    <span aria-hidden="true" className="home-icon text-[17px]">
                      download
                    </span>
                    Download file
                  </a>
                  <button
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-medium text-[#414943] transition-colors hover:bg-[#f5f4ee] disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                    disabled={isRefreshing}
                    onClick={() => void handleRefreshLink()}
                    type="button"
                  >
                    <span aria-hidden="true" className="home-icon text-[17px]">
                      refresh
                    </span>
                    {isRefreshing ? "Refreshing link…" : "Refresh link"}
                  </button>
                </div>
              </div>
            </div>
          </div>
        ) : null}

        <div className="mt-6 flex flex-col-reverse gap-2 border-t border-[#e3e3dd] pt-4 sm:flex-row sm:items-center sm:justify-end">
          <button
            className="rounded-lg px-4 py-2 text-[14px] leading-5 text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            disabled={isCreating}
            onClick={onClose}
            type="button"
          >
            {exportDetail ? "Close" : "Cancel"}
          </button>
          <button
            aria-busy={isCreating}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#47715b] px-4 py-2 text-[14px] font-semibold leading-5 text-white shadow-sm transition-colors hover:bg-[#2f5844] disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            disabled={createDisabled}
            onClick={() => void handleCreate()}
            type="button"
          >
            {isCreating ? "Creating export…" : "Create export"}
          </button>
        </div>
      </div>
    </div>
  );
}
