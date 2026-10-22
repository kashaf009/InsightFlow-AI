"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";

import {
  ApiError,
  getDataset,
  getPreview,
  getProfile,
  retryProfile,
  type Dataset,
  type DatasetProfile,
  type InferredType,
  type PreviewResponse,
  type ProfileAnomaly,
  type ProfileColumn,
  type ProfileResponse,
  type ProfileStatus,
} from "@/lib/api/datasets";

import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";

export type DatasetView = "profile" | "preview";

type DatasetWorkspaceProps = {
  accessToken: string;
  datasetId: string;
  onSessionExpired: () => void;
  projectId: string;
  view: DatasetView;
};

export type RequestFailure = {
  code?: string;
  message: string;
  nextStep: string;
  requestId?: string;
};

const POLL_INTERVAL_MS = 1000;
const PAGE_SIZE_OPTIONS = [10, 25, 50, 100];

export function DatasetWorkspace({
  accessToken,
  datasetId,
  onSessionExpired,
  projectId,
  view,
}: DatasetWorkspaceProps) {
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [datasetLoading, setDatasetLoading] = useState(true);
  const [datasetError, setDatasetError] = useState<RequestFailure | null>(null);
  const [profileResponse, setProfileResponse] = useState<ProfileResponse | null>(null);
  const [profileError, setProfileError] = useState<RequestFailure | null>(null);
  const [profileAttempt, setProfileAttempt] = useState(0);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(true);
  const [previewError, setPreviewError] = useState<RequestFailure | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const handleRequestError = useCallback(
    (error: unknown, setFailure: (failure: RequestFailure) => void) => {
      if (isSessionError(error)) {
        onSessionExpired();
        return;
      }
      setFailure(toRequestFailure(error));
    },
    [onSessionExpired],
  );

  const handleRetryProfile = useCallback(async () => {
    setProfileError(null);
    setProfileResponse(null);
    try {
      const result = await retryProfile(accessToken, datasetId);
      setProfileResponse(result);
      setProfileAttempt((current) => current + 1);
    } catch (error) {
      handleRequestError(error, setProfileError);
    }
  }, [accessToken, datasetId, handleRequestError]);

  useEffect(() => {
    let cancelled = false;
    setDatasetLoading(true);
    setDatasetError(null);

    async function loadDataset() {
      try {
        const result = await getDataset(accessToken, datasetId);
        if (!cancelled) setDataset(result);
      } catch (error) {
        if (!cancelled) handleRequestError(error, setDatasetError);
      } finally {
        if (!cancelled) setDatasetLoading(false);
      }
    }

    void loadDataset();
    return () => {
      cancelled = true;
    };
  }, [accessToken, datasetId, handleRequestError]);

  useEffect(() => {
    if (view !== "profile") return;

    let cancelled = false;
    let timeoutId: number | undefined;
    setProfileError(null);

    async function pollProfile() {
      try {
        const result = await getProfile(accessToken, datasetId);
        if (cancelled) return;
        setProfileResponse(result);

        const ingestionFailed =
          dataset?.ingestion_run?.status === "failed" ||
          dataset?.ingestion_run?.status === "interrupted";
        if (
          isProfilePending(result.status) &&
          !(result.status === "not_ready" && ingestionFailed)
        ) {
          timeoutId = window.setTimeout(() => void pollProfile(), POLL_INTERVAL_MS);
        }
      } catch (error) {
        if (cancelled) return;
        handleRequestError(error, setProfileError);
      }
    }

    void pollProfile();
    return () => {
      cancelled = true;
      if (timeoutId !== undefined) window.clearTimeout(timeoutId);
    };
  }, [accessToken, dataset, datasetId, handleRequestError, profileAttempt, view]);

  useEffect(() => {
    if (view !== "preview") return;

    let cancelled = false;
    setPreviewLoading(true);
    setPreviewError(null);

    async function loadPreview() {
      try {
        const result = await getPreview(accessToken, datasetId, page, pageSize);
        if (!cancelled) setPreview(result);
      } catch (error) {
        if (!cancelled) handleRequestError(error, setPreviewError);
      } finally {
        if (!cancelled) setPreviewLoading(false);
      }
    }

    void loadPreview();
    return () => {
      cancelled = true;
    };
  }, [accessToken, datasetId, handleRequestError, page, pageSize, view]);

  const profile = profileResponse?.profile ?? null;

  return (
    <WorkspaceShell
      activeSection="datasets"
      datasetsHref={`/projects/${encodeURIComponent(projectId)}/datasets/upload`}
    >
      <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-8 px-5 py-8 sm:px-6 lg:gap-10 lg:px-8 lg:py-10">
        <DatasetHeader
          dataset={dataset}
          datasetId={datasetId}
          projectId={projectId}
          view={view}
        />

        {datasetError ? (
          <ErrorState failure={datasetError} onRetry={() => window.location.reload()} />
        ) : view === "profile" ? (
          <ProfileView
            dataset={dataset}
            loading={
              datasetLoading || (profileResponse === null && profileError === null)
            }
            onRetryProfile={() => void handleRetryProfile()}
            profile={profile}
            profileError={profileError}
            profileResponse={profileResponse}
            projectId={projectId}
            datasetId={datasetId}
          />
        ) : (
          <PreviewView
            dataset={dataset}
            error={previewError}
            loading={datasetLoading || previewLoading}
            onPageChange={setPage}
            onPageSizeChange={(nextPageSize) => {
              setPage(1);
              setPageSize(nextPageSize);
            }}
            pageSize={pageSize}
            preview={preview}
          />
        )}
      </div>
    </WorkspaceShell>
  );
}

function DatasetHeader({
  dataset,
  datasetId,
  projectId,
  view,
}: {
  dataset: Dataset | null;
  datasetId: string;
  projectId: string;
  view: DatasetView;
}) {
  const encodedProjectId = encodeURIComponent(projectId);
  const encodedDatasetId = encodeURIComponent(datasetId);
  const profileHref = `/projects/${encodedProjectId}/datasets/${encodedDatasetId}/profile`;
  const previewHref = `/projects/${encodedProjectId}/datasets/${encodedDatasetId}/preview`;
  const datasetName = dataset?.name ?? "Dataset profile";
  const sourceFilename = dataset?.source_filename ?? "Source file";
  const rowCount = dataset?.row_count;
  const columnCount = dataset?.column_count;
  const ingestionStatus = dataset?.ingestion_run?.status;
  const isReady = dataset?.raw_version.parquet_ready === true;

  return (
    <header className="flex flex-col gap-6">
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
            <span aria-hidden="true" className="text-[#c1c8c1]">
              •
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

        <div className="flex items-center gap-3 self-start md:self-auto">
          {view === "profile" ? (
            <Link
              className="inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-[18px] py-2.5 text-[14px] font-semibold text-white shadow-[0_1px_3px_rgba(20,32,25,0.08)] transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              href={previewHref}
            >
              <span aria-hidden="true" className="home-icon text-[18px]">
                table_rows
              </span>
              View preview
            </Link>
          ) : (
            <Link
              className="inline-flex items-center gap-2 rounded-lg border border-[#c1c8c1] bg-white px-4 py-2 text-[14px] font-semibold text-[#1b1c19] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              href={profileHref}
            >
              <span aria-hidden="true" className="home-icon text-[18px]">
                arrow_back
              </span>
              Back to profile
            </Link>
          )}
        </div>
      </div>

      <DatasetTabs profileHref={profileHref} previewHref={previewHref} view={view} />
    </header>
  );
}

function DatasetTabs({
  profileHref,
  previewHref,
  view,
}: {
  profileHref: string;
  previewHref: string;
  view: DatasetView;
}) {
  const tabs = [
    { href: profileHref, label: "Overview", active: view === "profile" },
    { href: previewHref, label: "Preview", active: view === "preview" },
  ];

  return (
    <nav
      aria-label="Dataset navigation"
      className="flex items-center gap-6 overflow-x-auto border-b border-[#e3e3dd]"
    >
      {tabs.map((tab) => (
        <Link
          aria-current={tab.active ? "page" : undefined}
          className={`relative whitespace-nowrap pb-3 text-[14px] transition-colors focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 ${
            tab.active
              ? "font-semibold text-[#1b1c19] after:absolute after:bottom-0 after:left-0 after:right-0 after:h-0.5 after:rounded-full after:bg-[#2f5844]"
              : "text-[#717973] hover:text-[#1b1c19]"
          }`}
          href={tab.href}
          key={tab.label}
        >
          <span className="flex items-center gap-1.5">
            {tab.label}
            {tab.active ? (
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-[#2f5844]"
              />
            ) : null}
          </span>
        </Link>
      ))}
      {["Columns", "Cleaning", "Validation", "Versions"].map((label) => (
        <span
          className="cursor-default whitespace-nowrap pb-3 text-[14px] text-[#a0a7a1]"
          key={label}
        >
          {label}
        </span>
      ))}
    </nav>
  );
}

export function ProfileView({
  dataset,
  datasetId,
  loading,
  onRetryProfile,
  profile,
  profileError,
  profileResponse,
  projectId,
}: {
  dataset: Dataset | null;
  datasetId: string;
  loading: boolean;
  onRetryProfile: () => void;
  profile: DatasetProfile | null;
  profileError: RequestFailure | null;
  profileResponse: ProfileResponse | null;
  projectId: string;
}) {
  if (profileError) {
    return <ErrorState failure={profileError} onRetry={onRetryProfile} />;
  }

  if (loading) {
    return <ProfileSkeleton />;
  }

  if (!profileResponse || profileResponse.status === "not_ready") {
    return (
      <NotReadyState
        message={
          dataset?.ingestion_run?.status === "failed"
            ? "Ingestion did not finish, so the profile cannot start yet."
            : "The profile will be available after the stored Parquet artifact is ready."
        }
        onRetry={onRetryProfile}
      />
    );
  }

  if (profileResponse.status === "queued" || profileResponse.status === "running") {
    return (
      <ProfileRunState status={profileResponse.status} runId={profileResponse.run?.id} />
    );
  }

  if (profileResponse.status === "failed" || profileResponse.status === "interrupted") {
    return (
      <ErrorState
        failure={{
          code: profileResponse.error_code ?? "PROFILE_FAILED",
          message:
            profileResponse.status === "interrupted"
              ? "Profiling stopped before the quality report was saved."
              : "The quality profile could not be completed.",
          nextStep: "Retry the profile. Your original upload remains unchanged.",
        }}
        onRetry={onRetryProfile}
      />
    );
  }

  if (!profile) {
    return (
      <ErrorState
        failure={{
          code: "PROFILE_RESULT_UNAVAILABLE",
          message: "The profile run completed without a readable quality result.",
          nextStep: "Retry the profile and try again.",
        }}
        onRetry={onRetryProfile}
      />
    );
  }

  return (
    <ProfileContent
      dataset={dataset}
      profile={profile}
      projectId={projectId}
      datasetId={datasetId}
    />
  );
}

function ProfileContent({
  dataset,
  datasetId,
  profile,
  projectId,
}: {
  dataset: Dataset | null;
  datasetId: string;
  profile: DatasetProfile;
  projectId: string;
}) {
  const numericColumns = profile.columns.filter(
    (column) => column.numeric_summary !== null,
  );
  const issueCount = profile.anomalies.length;
  const visibleColumns = profile.columns.slice(0, 8);

  return (
    <main className="flex flex-col gap-8" aria-label="Dataset quality profile">
      {profile.row_count === 0 ? (
        <EmptyState
          message="This dataset has no rows to profile yet. The schema is preserved, but quality summaries will appear after readable records are available."
          title="No profile data yet"
        />
      ) : null}

      <section
        aria-label="Dataset summary"
        className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
      >
        <SummaryTile
          icon="table_rows"
          label="Total rows"
          value={formatNumber(profile.row_count)}
          detail="Stored dataset rows"
        />
        <SummaryTile
          icon="view_column"
          label="Total columns"
          value={formatNumber(profile.column_count)}
          detail={typeBreakdown(profile.columns)}
        />
        <SummaryTile
          detail={`${formatPercent(profile.missing_value_percent)} of all cells`}
          icon="help_outline"
          label="Missing values"
          tone={profile.missing_value_count > 0 ? "warning" : "default"}
          value={formatNumber(profile.missing_value_count)}
        />
        <SummaryTile
          detail={
            profile.duplicate_row_count === 0
              ? "Zero duplicate rows"
              : "Repeated rows detected"
          }
          icon="done_all"
          label="Duplicates"
          tone={profile.duplicate_row_count > 0 ? "warning" : "default"}
          value={formatNumber(profile.duplicate_row_count)}
        />
      </section>

      <section className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12">
        <div className="flex flex-col rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8 lg:col-span-8">
          <div className="mb-6 flex flex-wrap items-baseline justify-between gap-3">
            <div className="flex items-baseline gap-2">
              <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
                Columns summary
              </h2>
              <span className="text-[12px] text-[#717973]">
                ({formatNumber(profile.column_count)} attributes)
              </span>
            </div>
            <span className="text-[12px] text-[#717973]">
              Profile v{profile.profile_version}
            </span>
          </div>
          <ColumnSummaryTable columns={visibleColumns} />
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[#e3e3dd] pt-4 text-[12px] text-[#717973]">
            <span>
              Showing {formatNumber(visibleColumns.length)} of{" "}
              {formatNumber(profile.column_count)} dataset columns
            </span>
            {profile.column_count > visibleColumns.length ? (
              <span className="font-medium text-[#2f5844]">
                Full column mapping is planned for the next phase.
              </span>
            ) : null}
          </div>
        </div>

        <PossibleIssues anomalies={profile.anomalies.slice(0, 3)} />
      </section>

      {numericColumns.length > 0 ? (
        <NumericSummarySection columns={numericColumns} />
      ) : null}

      <section className="flex flex-col gap-3 rounded-xl border border-[#e3e3dd] bg-[#f5f4ee]/70 p-5 text-[13px] text-[#414943] sm:flex-row sm:items-start sm:justify-between sm:p-6">
        <div className="flex items-start gap-3">
          <span
            aria-hidden="true"
            className="home-icon mt-0.5 text-[20px] text-[#2f5844]"
          >
            verified_user
          </span>
          <div>
            <p className="font-semibold text-[#1b1c19]">Deterministic quality report</p>
            <p className="mt-1 max-w-2xl leading-5">
              Values come from the persisted profile for raw version{" "}
              {dataset?.raw_version.version ?? "—"}. Possible issues are observations for
              review, not confirmed errors.
            </p>
          </div>
        </div>
        <Link
          className="shrink-0 font-semibold text-[#2f5844] underline decoration-[#47715b]/40 underline-offset-4 transition-colors hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
          href={`/projects/${encodeURIComponent(projectId)}/datasets/${encodeURIComponent(datasetId)}/preview`}
        >
          Inspect rows
        </Link>
      </section>

      {issueCount === 0 ? (
        <p className="text-[12px] text-[#717973]">
          No detected anomalies were returned for this profile.
        </p>
      ) : null}
    </main>
  );
}

export function PreviewView({
  dataset,
  error,
  loading,
  onPageChange,
  onPageSizeChange,
  pageSize,
  preview,
}: {
  dataset: Dataset | null;
  error: RequestFailure | null;
  loading: boolean;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
  pageSize: number;
  preview: PreviewResponse | null;
}) {
  if (error?.code === "DATASET_NOT_READY") {
    return (
      <NotReadyState
        message="The preview will be available after ingestion finishes and the private artifact is ready."
        onRetry={() => window.location.reload()}
      />
    );
  }
  if (error)
    return <ErrorState failure={error} onRetry={() => window.location.reload()} />;
  if (loading || !preview) return <PreviewSkeleton />;

  if (preview.total_rows === 0) {
    return (
      <EmptyState
        message="The Parquet artifact contains no readable rows for preview."
        title="No data preview available"
      />
    );
  }

  const firstRow = (preview.page - 1) * preview.page_size + 1;
  const lastRow = firstRow + preview.rows.length - 1;
  const hasPrevious = preview.page > 1;
  const hasNext = preview.total_pages > 0 && preview.page < preview.total_pages;

  return (
    <main className="flex flex-col gap-5" aria-label="Dataset row preview">
      <section className="overflow-hidden rounded-xl border border-[#e3e3dd] bg-white shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
        <div className="flex flex-col justify-between gap-3 border-b border-[#e3e3dd] bg-[#f5f4ee]/60 px-5 py-3.5 sm:flex-row sm:items-center">
          <div className="flex flex-wrap items-center gap-3 text-[12px] text-[#717973]">
            <span className="flex items-center gap-1.5 font-medium">
              <span aria-hidden="true" className="home-icon text-[16px]">
                visibility
              </span>
              Private artifact preview
            </span>
            <span aria-hidden="true" className="hidden h-3 w-px bg-[#e3e3dd] sm:block" />
            <span>
              Raw version {dataset?.raw_version.version ?? preview.version} · Bounded to{" "}
              {pageSize} rows per request
            </span>
          </div>
          <span className="text-[12px] text-[#717973]">No storage paths are exposed</span>
        </div>
        <div className="max-h-[560px] overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse text-left text-[13px]">
            <thead className="sticky top-0 z-10 border-b border-[#e3e3dd] bg-[#f5f4ee] text-[11px] uppercase tracking-[0.08em] text-[#717973]">
              <tr>
                <th className="w-12 px-4 py-3 text-center font-medium" scope="col">
                  #
                </th>
                {preview.columns.map((column) => (
                  <th
                    className="whitespace-nowrap px-4 py-3 font-medium"
                    key={column.name}
                    scope="col"
                  >
                    <span className="flex items-center gap-1.5">
                      {column.name}
                      <span className="rounded bg-[#e9e8e2] px-1.5 py-0.5 font-mono text-[10px] normal-case tracking-normal text-[#717973]">
                        {shortType(column.inferred_type)}
                      </span>
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e3e3dd]/70 text-[#1b1c19]">
              {preview.rows.map((row, rowIndex) => (
                <tr
                  className="transition-colors hover:bg-[#faf9f3]"
                  key={`${firstRow}-${rowIndex}`}
                >
                  <td className="px-4 py-3.5 text-center font-mono text-[12px] text-[#717973]">
                    {firstRow + rowIndex}
                  </td>
                  {preview.columns.map((column) => (
                    <td
                      className="max-w-[260px] whitespace-nowrap px-4 py-3.5"
                      key={column.name}
                    >
                      {formatPreviewValue(row[column.name])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <footer className="flex flex-col gap-3 border-t border-[#e3e3dd] bg-[#f5f4ee]/40 px-5 py-3.5 text-[12px] text-[#414943] sm:flex-row sm:items-center sm:justify-between">
          <span>
            Showing <strong className="font-semibold text-[#1b1c19]">{firstRow}</strong>{" "}
            to <strong className="font-semibold text-[#1b1c19]">{lastRow}</strong> of{" "}
            <strong className="font-semibold text-[#1b1c19]">
              {formatNumber(preview.total_rows)}
            </strong>{" "}
            rows
          </span>
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2" htmlFor="preview-page-size">
              Show:
              <select
                className="rounded border border-[#c1c8c1] bg-white px-2.5 py-1.5 text-[12px] font-medium text-[#1b1c19] outline-none transition-colors focus:border-[#2f5844] focus:ring-2 focus:ring-[#47715b]/20"
                id="preview-page-size"
                onChange={(event) => onPageSizeChange(Number(event.target.value))}
                value={pageSize}
              >
                {PAGE_SIZE_OPTIONS.map((option) => (
                  <option key={option} value={option}>
                    {option} rows
                  </option>
                ))}
              </select>
            </label>
            <span>
              Page {preview.page} of {preview.total_pages}
            </span>
            <div className="flex items-center gap-1">
              <button
                aria-label="Previous preview page"
                className="inline-flex h-8 w-8 items-center justify-center rounded text-[#717973] transition-colors hover:bg-[#e9e8e2] hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-40"
                disabled={!hasPrevious}
                onClick={() => onPageChange(Math.max(1, preview.page - 1))}
                type="button"
              >
                <span aria-hidden="true" className="home-icon text-[18px]">
                  chevron_left
                </span>
              </button>
              <button
                aria-label="Next preview page"
                className="inline-flex h-8 w-8 items-center justify-center rounded text-[#717973] transition-colors hover:bg-[#e9e8e2] hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-40"
                disabled={!hasNext}
                onClick={() =>
                  onPageChange(Math.min(preview.total_pages, preview.page + 1))
                }
                type="button"
              >
                <span aria-hidden="true" className="home-icon text-[18px]">
                  chevron_right
                </span>
              </button>
            </div>
          </div>
        </footer>
      </section>
      <div className="grid grid-cols-1 gap-4 text-[12px] text-[#414943] md:grid-cols-3">
        <PreviewNote
          icon="verified_user"
          title="Backend-derived rows"
          text="The table is read from the private Parquet artifact through the authenticated API."
        />
        <PreviewNote
          icon="swap_vert"
          title="Stable ordering"
          text={`Rows are shown in source order for page ${preview.page}.`}
        />
        <PreviewNote
          icon="shield"
          title="Safe display"
          text="Cell values are serialized for display; storage paths and parser traces stay server-side."
        />
      </div>
    </main>
  );
}

function SummaryTile({
  detail,
  icon,
  label,
  tone = "default",
  value,
}: {
  detail: string;
  icon: string;
  label: string;
  tone?: "default" | "warning";
  value: string;
}) {
  return (
    <div className="flex min-h-[142px] flex-col justify-between gap-3 rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
      <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-[0.08em] text-[#717973]">
        <span>{label}</span>
        <span
          aria-hidden="true"
          className={`home-icon text-[18px] ${tone === "warning" ? "text-[#932a22]" : "text-[#4f6356]"}`}
        >
          {icon}
        </span>
      </div>
      <div>
        <div className="font-display text-[30px] leading-9 tabular-nums text-[#1b1c19]">
          {value}
        </div>
        <div
          className={`mt-1 text-[12px] ${tone === "warning" ? "text-[#932a22]" : "text-[#717973]"}`}
        >
          {detail}
        </div>
      </div>
    </div>
  );
}

function ColumnSummaryTable({ columns }: { columns: ProfileColumn[] }) {
  return (
    <div className="w-full overflow-x-auto">
      <table className="w-full min-w-[560px] text-left text-[13px]">
        <thead className="bg-[#f5f4ee] text-[11px] uppercase tracking-[0.08em] text-[#717973]">
          <tr>
            <th className="rounded-l-lg px-4 py-3 font-medium" scope="col">
              Column name
            </th>
            <th className="px-4 py-3 font-medium" scope="col">
              Type
            </th>
            <th className="px-4 py-3 text-right font-medium" scope="col">
              Missing %
            </th>
            <th className="rounded-r-lg px-4 py-3 text-right font-medium" scope="col">
              Distinct
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#e3e3dd]/70">
          {columns.map((column) => (
            <tr className="group transition-colors hover:bg-[#faf9f3]" key={column.name}>
              <td className="px-4 py-3.5 font-mono text-[13px] text-[#1b1c19]">
                <span className="flex items-center gap-2">
                  <span
                    aria-hidden="true"
                    className="home-icon text-[16px] text-[#717973]"
                  >
                    {typeIcon(column.inferred_type)}
                  </span>
                  {column.name}
                </span>
              </td>
              <td className="px-4 py-3.5">
                <span
                  className={`inline-block rounded px-2 py-0.5 text-[11px] font-medium ${column.inferred_type === "number" || column.inferred_type === "integer" || column.inferred_type === "date" ? "bg-[#d2e8d8] text-[#2f5844]" : "bg-[#e9e8e2] text-[#414943]"}`}
                >
                  {formatType(column.inferred_type)}
                </span>
              </td>
              <td className="px-4 py-3.5 text-right">
                <div className="inline-flex items-center justify-end gap-2.5">
                  <span className="tabular-nums text-[#414943]">
                    {formatPercent(column.missing_percent)}
                  </span>
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-16 overflow-hidden rounded-full bg-[#e9e8e2]"
                  >
                    <span
                      className={`block h-full rounded-full ${column.missing_percent > 0 ? "bg-[#b44237]" : "bg-[#47715b]"}`}
                      style={{
                        width: `${Math.min(100, Math.max(0, column.missing_percent))}%`,
                      }}
                    />
                  </span>
                </div>
              </td>
              <td className="px-4 py-3.5 text-right tabular-nums text-[#717973]">
                {formatNumber(column.distinct_count)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PossibleIssues({ anomalies }: { anomalies: ProfileAnomaly[] }) {
  return (
    <section className="flex flex-col justify-between rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8 lg:col-span-4">
      <div>
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span aria-hidden="true" className="h-2 w-2 rounded-full bg-[#b44237]" />
            <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
              Possible issues
            </h2>
          </div>
          <span className="rounded bg-[#e9e8e2] px-2 py-0.5 text-[11px] font-medium text-[#717973]">
            {anomalies.length} detected
          </span>
        </div>
        <p className="mt-4 text-[12px] leading-5 text-[#414943]">
          These are deterministic observations from the imported values. They are not
          confirmed errors.
        </p>
        {anomalies.length > 0 ? (
          <div className="mt-5 flex flex-col gap-3">
            {anomalies.map((anomaly, index) => (
              <div
                className="rounded-lg bg-[#f5f4ee] p-3.5"
                key={`${anomaly.kind}-${anomaly.column ?? "dataset"}-${index}`}
              >
                <div className="flex items-start gap-2">
                  <span
                    aria-hidden="true"
                    className="home-icon mt-0.5 text-[18px] text-[#932a22]"
                  >
                    {anomalyIcon(anomaly.kind)}
                  </span>
                  <div className="min-w-0">
                    <p className="text-[13px] leading-5 text-[#1b1c19]">
                      {formatNumber(anomaly.count)} {anomalyLabel(anomaly.kind)}
                      {anomaly.column ? (
                        <>
                          {" "}
                          in{" "}
                          <code className="rounded bg-white px-1 py-0.5 font-mono text-[11px] text-[#2f5844]">
                            {anomaly.column}
                          </code>
                        </>
                      ) : null}
                    </p>
                    <p className="mt-1 text-[12px] leading-5 text-[#717973]">
                      {anomaly.message}
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-5 rounded-lg bg-[#f5f4ee] p-4 text-[12px] leading-5 text-[#717973]">
            No detected anomalies were returned.
          </p>
        )}
      </div>
      <div className="mt-6 border-t border-[#e3e3dd] pt-4 text-[12px] text-[#717973]">
        Review and cleaning controls will be added after column mapping is available.
      </div>
    </section>
  );
}

function NumericSummarySection({ columns }: { columns: ProfileColumn[] }) {
  return (
    <section className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
            Numeric summaries
          </h2>
          <p className="mt-1 text-[12px] text-[#717973]">
            Observed values from the persisted profile; no values are inferred in the
            browser.
          </p>
        </div>
        <span className="text-[12px] text-[#717973]">
          {formatNumber(columns.length)} numeric columns
        </span>
      </div>
      <div className="mt-6 overflow-x-auto">
        <table className="w-full min-w-[620px] text-left text-[13px]">
          <thead className="border-b border-[#e3e3dd] text-[11px] uppercase tracking-[0.08em] text-[#717973]">
            <tr>
              <th className="px-3 py-3 font-medium" scope="col">
                Column
              </th>
              <th className="px-3 py-3 text-right font-medium" scope="col">
                Non-null
              </th>
              <th className="px-3 py-3 text-right font-medium" scope="col">
                Minimum
              </th>
              <th className="px-3 py-3 text-right font-medium" scope="col">
                Median
              </th>
              <th className="px-3 py-3 text-right font-medium" scope="col">
                Maximum
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#e3e3dd]/70">
            {columns.map((column) => (
              <tr key={column.name}>
                <td className="px-3 py-3.5 font-mono text-[#1b1c19]">{column.name}</td>
                <td className="px-3 py-3.5 text-right tabular-nums text-[#717973]">
                  {formatNumber(column.non_null_count)}
                </td>
                <td className="px-3 py-3.5 text-right font-mono tabular-nums text-[#414943]">
                  {formatNumericValue(column.numeric_summary?.minimum)}
                </td>
                <td className="px-3 py-3.5 text-right font-mono tabular-nums text-[#414943]">
                  {formatNumericValue(column.numeric_summary?.median)}
                </td>
                <td className="px-3 py-3.5 text-right font-mono tabular-nums text-[#414943]">
                  {formatNumericValue(column.numeric_summary?.maximum)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function PreviewNote({
  icon,
  text,
  title,
}: {
  icon: string;
  text: string;
  title: string;
}) {
  return (
    <div className="flex items-start gap-3 rounded-lg bg-[#f5f4ee]/70 p-3.5">
      <span aria-hidden="true" className="home-icon mt-0.5 text-[20px] text-[#2f5844]">
        {icon}
      </span>
      <div>
        <p className="font-medium text-[#1b1c19]">{title}</p>
        <p className="mt-1 leading-5 text-[#717973]">{text}</p>
      </div>
    </div>
  );
}

function ProfileRunState({ status, runId }: { status: ProfileStatus; runId?: string }) {
  return (
    <section
      aria-live="polite"
      aria-busy="true"
      className="flex flex-col items-center rounded-xl border border-[#e3e3dd] bg-white px-6 py-16 text-center shadow-[0_1px_3px_rgba(20,32,25,0.04)]"
    >
      <span
        aria-hidden="true"
        className="mb-4 inline-flex h-14 w-14 items-center justify-center rounded-full bg-[#d2e8d8] text-[#2f5844]"
      >
        <span className="home-icon animate-pulse text-[28px]">query_stats</span>
      </span>
      <h2 className="font-display text-[24px] leading-8 text-[#1b1c19]">
        Building the quality profile
      </h2>
      <p className="mt-2 max-w-md text-[14px] leading-6 text-[#414943]">
        The backend is{" "}
        {status === "queued" ? "waiting to start" : "reading the stored artifact"}. This
        page will update when the persisted report is ready.
      </p>
      {runId ? (
        <p className="mt-4 font-mono text-[11px] text-[#717973]">Profile run {runId}</p>
      ) : null}
      <div className="mt-6 h-1.5 w-full max-w-sm overflow-hidden rounded-full bg-[#e9e8e2]">
        <div className="h-full w-2/3 animate-pulse rounded-full bg-[#47715b]" />
      </div>
    </section>
  );
}

function ProfileSkeleton() {
  return (
    <main
      aria-busy="true"
      aria-label="Loading dataset profile"
      className="flex flex-col gap-8"
    >
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, index) => (
          <SkeletonBlock className="h-[142px]" key={index} />
        ))}
      </div>
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        <SkeletonBlock className="h-[460px] lg:col-span-8" />
        <SkeletonBlock className="h-[460px] lg:col-span-4" />
      </div>
    </main>
  );
}

function PreviewSkeleton() {
  return (
    <main
      aria-busy="true"
      aria-label="Loading dataset preview"
      className="flex flex-col gap-5"
    >
      <SkeletonBlock className="h-[580px]" />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {Array.from({ length: 3 }, (_, index) => (
          <SkeletonBlock className="h-24" key={index} />
        ))}
      </div>
    </main>
  );
}

function SkeletonBlock({ className }: { className: string }) {
  return (
    <div
      className={`animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70 ${className}`}
    />
  );
}

function EmptyState({ message, title }: { message: string; title: string }) {
  return (
    <section className="flex flex-col items-center rounded-xl border border-dashed border-[#c1c8c1] bg-white/60 px-6 py-16 text-center">
      <span
        aria-hidden="true"
        className="mb-4 inline-flex h-14 w-14 items-center justify-center rounded-full bg-[#d2e8d8]/60 text-[#2f5844]"
      >
        <span className="home-icon text-[28px]">table_rows</span>
      </span>
      <h2 className="font-display text-[24px] leading-8 text-[#1b1c19]">{title}</h2>
      <p className="mt-2 max-w-md text-[14px] leading-6 text-[#414943]">{message}</p>
    </section>
  );
}

function NotReadyState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <section
      aria-live="polite"
      className="flex flex-col items-center rounded-xl border border-[#e3e3dd] bg-white px-6 py-16 text-center shadow-[0_1px_3px_rgba(20,32,25,0.04)]"
    >
      <span
        aria-hidden="true"
        className="mb-4 inline-flex h-14 w-14 items-center justify-center rounded-full bg-[#e9e8e2] text-[#4f6356]"
      >
        <span className="home-icon text-[28px]">hourglass_top</span>
      </span>
      <h2 className="font-display text-[24px] leading-8 text-[#1b1c19]">
        Profile not ready
      </h2>
      <p className="mt-2 max-w-md text-[14px] leading-6 text-[#414943]">{message}</p>
      <button
        className="mt-6 inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
        onClick={onRetry}
        type="button"
      >
        <span aria-hidden="true" className="home-icon text-[18px]">
          refresh
        </span>
        Check again
      </button>
    </section>
  );
}

function ErrorState({
  failure,
  onRetry,
}: {
  failure: RequestFailure;
  onRetry: () => void;
}) {
  return (
    <section
      aria-live="assertive"
      className="rounded-xl border border-[#ffdad6] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8"
      role="alert"
    >
      <div className="flex items-start gap-4">
        <span className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[#ffdad6]/70 text-[#932a22]">
          <span aria-hidden="true" className="home-icon text-[24px]">
            error_outline
          </span>
        </span>
        <div className="min-w-0">
          <p className="inline-flex rounded bg-[#ffdad6]/60 px-2 py-1 text-[12px] font-medium text-[#932a22]">
            Unable to load this dataset view
          </p>
          <h2 className="mt-2 font-display text-[22px] leading-7 text-[#1b1c19]">
            {failure.message}
          </h2>
          <p className="mt-2 text-[14px] leading-6 text-[#414943]">{failure.nextStep}</p>
        </div>
      </div>
      {failure.requestId ? (
        <div className="mt-6 rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] p-4">
          <span className="block text-[12px] text-[#717973]">Trace reference</span>
          <code className="mt-1 block select-all font-mono text-[12px] text-[#414943]">
            Request ID: {failure.requestId}
          </code>
        </div>
      ) : null}
      <div className="mt-6 flex justify-end border-t border-[#e3e3dd] pt-5">
        <button
          className="inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
          onClick={onRetry}
          type="button"
        >
          <span aria-hidden="true" className="home-icon text-[18px]">
            refresh
          </span>
          Try again
        </button>
      </div>
    </section>
  );
}

function isSessionError(error: unknown): boolean {
  return (
    error instanceof ApiError && (error.status === 401 || error.code === "AUTH_REQUIRED")
  );
}

function toRequestFailure(error: unknown): RequestFailure {
  if (error instanceof ApiError) {
    return {
      code: error.code,
      message: error.message,
      nextStep: error.nextStep,
      requestId: error.requestId,
    };
  }
  return {
    message: "We could not load this dataset view.",
    nextStep: "Check your connection and try again.",
  };
}

function isProfilePending(status: ProfileStatus): boolean {
  return status === "not_ready" || status === "queued" || status === "running";
}

function formatRunStatus(status: string | undefined): string {
  if (!status) return "Preparing";
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function formatDate(value: string | undefined): string {
  if (!value) return "date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "date unavailable";
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function formatCount(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : formatNumber(value);
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatPercent(value: number): string {
  return `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value)}%`;
}

function formatNumericValue(value: number | undefined): string {
  if (value === undefined) return "—";
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 4 }).format(value);
}

function formatPreviewValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return "[unavailable]";
    }
  }
  return String(value);
}

function typeBreakdown(columns: ProfileColumn[]): string {
  const numeric = columns.filter(
    (column) => column.inferred_type === "number" || column.inferred_type === "integer",
  ).length;
  const text = columns.filter(
    (column) => column.inferred_type === "string" || column.inferred_type === "boolean",
  ).length;
  const date = columns.filter((column) => column.inferred_type === "date").length;
  const parts = [`${numeric} numeric`, `${text} text`];
  if (date > 0) parts.push(`${date} date`);
  return parts.join(" · ");
}

function formatType(type: InferredType): string {
  const labels: Record<InferredType, string> = {
    boolean: "Boolean",
    date: "Date",
    empty: "Empty",
    integer: "Integer",
    number: "Number",
    string: "String",
  };
  return labels[type];
}

function shortType(type: string): string {
  const labels: Record<string, string> = {
    boolean: "bool",
    date: "date",
    integer: "int",
    number: "num",
    string: "str",
  };
  return labels[type] ?? type;
}

function typeIcon(type: InferredType): string {
  if (type === "date") return "calendar_today";
  if (type === "number" || type === "integer") return "tag";
  if (type === "boolean") return "toggle_on";
  return "notes";
}

function anomalyIcon(kind: ProfileAnomaly["kind"]): string {
  if (kind === "date_conversion_failure") return "event_busy";
  if (kind === "number_conversion_failure") return "calculate";
  if (kind === "negative_values") return "trending_down";
  if (kind === "outlier_values") return "query_stats";
  return "help_outline";
}

function anomalyLabel(kind: ProfileAnomaly["kind"]): string {
  if (kind === "date_conversion_failure") return "date conversion observations";
  if (kind === "number_conversion_failure") return "number conversion observations";
  if (kind === "negative_values") return "negative values detected";
  if (kind === "outlier_values") return "outlier observations";
  return "empty values";
}
