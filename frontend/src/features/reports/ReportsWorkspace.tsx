"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import React, { useCallback, useEffect, useState } from "react";

import {
  EmptyState,
  ErrorState,
  isSessionError,
  SkeletonBlock,
  toRequestFailure,
  type RequestFailure,
} from "@/features/datasets/DatasetStates";
import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";
import { listProjectDashboards, type DashboardSummary } from "@/lib/api/dashboards";
import { getReport, type Report } from "@/lib/api/reports";

import { ReportView } from "./ReportView";
import { selectDashboardId } from "./report-model";

export function ReportsWorkspace({
  accessToken,
  onSessionExpired,
  projectId,
}: {
  accessToken: string;
  onSessionExpired: () => void;
  projectId: string;
}) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedDashboardId = searchParams.get("dashboard");
  const [dashboards, setDashboards] = useState<DashboardSummary[]>([]);
  const [selectedDashboardId, setSelectedDashboardId] = useState<string | null>(null);
  const [isLoadingDashboards, setIsLoadingDashboards] = useState(true);
  const [dashboardsFailure, setDashboardsFailure] = useState<RequestFailure | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [isLoadingReport, setIsLoadingReport] = useState(false);
  const [reportFailure, setReportFailure] = useState<RequestFailure | null>(null);

  const encodedProjectId = encodeURIComponent(projectId);

  const loadDashboards = useCallback(async () => {
    setIsLoadingDashboards(true);
    setDashboardsFailure(null);
    try {
      const response = await listProjectDashboards(accessToken, projectId);
      setDashboards(response.items);
      setSelectedDashboardId((current) => selectDashboardId(response.items, current));
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setDashboardsFailure(toRequestFailure(error));
      }
    } finally {
      setIsLoadingDashboards(false);
    }
  }, [accessToken, onSessionExpired, projectId]);

  const loadReport = useCallback(async () => {
    if (!selectedDashboardId) {
      setReport(null);
      return;
    }
    setIsLoadingReport(true);
    setReportFailure(null);
    try {
      const response = await getReport(accessToken, selectedDashboardId);
      setReport(response);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setReportFailure(toRequestFailure(error));
      }
    } finally {
      setIsLoadingReport(false);
    }
  }, [accessToken, onSessionExpired, selectedDashboardId]);

  useEffect(() => {
    void loadDashboards();
  }, [loadDashboards]);

  useEffect(() => {
    if (
      requestedDashboardId &&
      dashboards.some((dashboard) => dashboard.id === requestedDashboardId)
    ) {
      setSelectedDashboardId(requestedDashboardId);
    }
  }, [dashboards, requestedDashboardId]);

  useEffect(() => {
    if (selectedDashboardId) {
      void loadReport();
      return;
    }
    setReport(null);
    setReportFailure(null);
  }, [loadReport, selectedDashboardId]);

  function handleSelect(dashboardId: string) {
    setSelectedDashboardId(dashboardId);
    setReport(null);
    router.replace(
      `/projects/${encodedProjectId}/reports?dashboard=${encodeURIComponent(dashboardId)}`,
    );
  }

  const dashboardsHref = `/projects/${encodedProjectId}/dashboards`;

  return (
    <WorkspaceShell
      activeSection="reports"
      datasetsHref={`/projects/${encodedProjectId}/datasets/upload`}
      projectId={projectId}
    >
      <section className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-5 py-8 sm:px-6 lg:px-8 lg:py-10">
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
          <Link className="transition-colors hover:text-[#1b1c19]" href={dashboardsHref}>
            Dashboards
          </Link>
          <span aria-hidden="true" className="text-[#c1c8c1]">
            /
          </span>
          <span className="font-medium text-[#1b1c19]">Reports</span>
        </nav>

        {isLoadingDashboards ? (
          <ReportsLoadingState />
        ) : dashboardsFailure ? (
          <ErrorState
            failure={dashboardsFailure}
            onRetry={() => void loadDashboards()}
            title="Reports unavailable"
          />
        ) : dashboards.length === 0 ? (
          <div className="flex flex-col items-center gap-5">
            <EmptyState
              icon="description"
              message="Reports are built from saved dashboards. Create a dashboard from stored metric results, then return here for its report."
              title="No saved dashboards yet"
            />
            <Link
              className="inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-4 py-2.5 text-[14px] font-semibold leading-[22px] text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              href={dashboardsHref}
            >
              <span aria-hidden="true" className="home-icon text-[18px]">
                dashboard
              </span>
              Go to dashboards
            </Link>
          </div>
        ) : (
          <>
            <section
              aria-label="Report selection"
              className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6"
            >
              <label
                className="block text-[11px] font-semibold uppercase tracking-[0.1em] text-[#717973]"
                htmlFor="report-dashboard"
              >
                Saved dashboard
              </label>
              <div className="mt-2 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <select
                  className="w-full rounded-md border border-[#c1c8c1] bg-white px-3 py-2 text-[14px] leading-6 text-[#1b1c19] focus:border-[#47715b] focus:outline-none focus:ring-1 focus:ring-[#47715b] sm:max-w-md"
                  id="report-dashboard"
                  onChange={(event) => handleSelect(event.target.value)}
                  value={selectedDashboardId ?? ""}
                >
                  {dashboards.map((dashboard) => (
                    <option key={dashboard.id} value={dashboard.id}>
                      {dashboard.title} · {dashboard.dataset_name}
                    </option>
                  ))}
                </select>
                <p className="text-[12px] leading-4 text-[#717973]">
                  {dashboards.length} saved{" "}
                  {dashboards.length === 1 ? "dashboard" : "dashboards"} available
                </p>
              </div>
            </section>

            {isLoadingReport ? (
              <ReportLoadingState />
            ) : reportFailure ? (
              <ErrorState
                failure={reportFailure}
                onRetry={() => void loadReport()}
                title="Report unavailable"
              />
            ) : report ? (
              <ReportView
                accessToken={accessToken}
                onSessionExpired={onSessionExpired}
                projectId={projectId}
                report={report}
              />
            ) : null}
          </>
        )}
      </section>
    </WorkspaceShell>
  );
}

function ReportsLoadingState() {
  return (
    <div
      aria-busy="true"
      aria-label="Loading reports"
      className="flex flex-col gap-6"
      role="status"
    >
      <SkeletonBlock className="h-28" />
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
        <SkeletonBlock className="h-40" />
        <SkeletonBlock className="h-40" />
        <SkeletonBlock className="h-40" />
        <SkeletonBlock className="h-40" />
      </div>
      <SkeletonBlock className="h-64" />
    </div>
  );
}

function ReportLoadingState() {
  return (
    <div
      aria-busy="true"
      aria-label="Loading report"
      className="flex flex-col gap-6"
      role="status"
    >
      <SkeletonBlock className="h-32" />
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
        <SkeletonBlock className="h-40" />
        <SkeletonBlock className="h-40" />
        <SkeletonBlock className="h-40" />
        <SkeletonBlock className="h-40" />
      </div>
      <SkeletonBlock className="h-56" />
      <SkeletonBlock className="h-44" />
    </div>
  );
}
