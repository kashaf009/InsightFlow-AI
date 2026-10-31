"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";

import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";
import {
  isSessionError,
  toRequestFailure,
  type RequestFailure,
} from "@/features/datasets/DatasetStates";
import {
  listProjectDashboards,
  type DashboardDetail,
  type DashboardSummary,
} from "@/lib/api/dashboards";
import { listProjectDatasets, type DatasetSummary } from "@/lib/api/datasets";

import { DashboardBuilder } from "./DashboardBuilder";
import { DashboardListView } from "./DashboardListView";

export function DashboardWorkspace({
  accessToken,
  onSessionExpired,
  projectId,
}: {
  accessToken: string;
  onSessionExpired: () => void;
  projectId: string;
}) {
  const [mode, setMode] = useState<"list" | "builder">("list");
  const [editingId, setEditingId] = useState<string | undefined>(undefined);
  const [dashboards, setDashboards] = useState<DashboardSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetsFailure, setDatasetsFailure] = useState<RequestFailure | null>(null);

  const loadDashboards = useCallback(async () => {
    setIsLoading(true);
    setFailure(null);
    try {
      const response = await listProjectDashboards(accessToken, projectId);
      setDashboards(response.items);
      setTotal(response.total);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setFailure(toRequestFailure(error));
      }
    } finally {
      setIsLoading(false);
    }
  }, [accessToken, onSessionExpired, projectId]);

  const loadDatasets = useCallback(async () => {
    setDatasetsFailure(null);
    try {
      const response = await listProjectDatasets(accessToken, projectId);
      setDatasets(response.items);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setDatasetsFailure(toRequestFailure(error));
      }
    }
  }, [accessToken, onSessionExpired, projectId]);

  useEffect(() => {
    void loadDashboards();
  }, [loadDashboards]);

  useEffect(() => {
    void loadDatasets();
  }, [loadDatasets]);

  function openBuilder(dashboardId?: string) {
    setEditingId(dashboardId);
    setMode("builder");
  }

  function closeBuilder() {
    setEditingId(undefined);
    setMode("list");
    void loadDashboards();
  }

  function handleSaved(detail: DashboardDetail) {
    setEditingId(detail.id);
    void loadDashboards();
  }

  return (
    <WorkspaceShell
      activeSection="dashboards"
      projectId={projectId}
      datasetsHref={`/projects/${encodeURIComponent(projectId)}/datasets/upload`}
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
          <span className="font-medium text-[#1b1c19]">Dashboards</span>
        </nav>

        {mode === "list" ? (
          <DashboardListView
            dashboards={dashboards}
            failure={failure}
            loading={isLoading}
            onCreate={() => openBuilder()}
            onOpen={(dashboardId) => openBuilder(dashboardId)}
            onRetry={() => void loadDashboards()}
            total={total}
          />
        ) : (
          <DashboardBuilder
            accessToken={accessToken}
            dashboardId={editingId}
            datasets={datasets}
            datasetsFailure={datasetsFailure}
            onCancel={closeBuilder}
            onRetryDatasets={() => void loadDatasets()}
            onSaved={handleSaved}
            onSessionExpired={onSessionExpired}
            projectId={projectId}
          />
        )}
      </section>
    </WorkspaceShell>
  );
}
