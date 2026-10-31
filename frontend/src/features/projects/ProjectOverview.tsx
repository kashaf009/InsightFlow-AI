"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";

import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";
import { ApiError, deleteProject, getProject, type Project } from "@/lib/api/projects";

type ProjectOverviewProps = {
  accessToken: string;
  email: string | undefined;
  onSessionExpired: () => void;
  projectId: string;
};

type RequestFailure = {
  code?: string;
  message: string;
  nextStep: string;
  requestId?: string;
};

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
    message: "The project overview could not be loaded.",
    nextStep: "Retry the request. If it continues, provide the request ID to support.",
  };
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(value));
}

export function ProjectOverview({
  accessToken,
  email,
  onSessionExpired,
  projectId,
}: ProjectOverviewProps) {
  const [project, setProject] = useState<Project | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isDeleteDialogOpen, setIsDeleteDialogOpen] = useState(false);
  const [deleteConfirmation, setDeleteConfirmation] = useState("");
  const [isDeleting, setIsDeleting] = useState(false);

  const loadProject = useCallback(async () => {
    setIsLoading(true);
    setFailure(null);
    try {
      setProject(await getProject(accessToken, projectId));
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

  useEffect(() => {
    void loadProject();
  }, [loadProject]);

  function openDeleteDialog() {
    setIsMenuOpen(false);
    setDeleteConfirmation("");
    setIsDeleteDialogOpen(true);
  }

  function closeDeleteDialog() {
    if (isDeleting) return;
    setDeleteConfirmation("");
    setIsDeleteDialogOpen(false);
  }

  async function handleDelete() {
    if (!project || deleteConfirmation.trim() !== project.name) return;

    setIsDeleting(true);
    setFailure(null);
    try {
      await deleteProject(accessToken, project.id);
      window.location.assign("/projects");
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setFailure(toRequestFailure(error));
        setIsDeleting(false);
      }
    }
  }

  return (
    <WorkspaceShell
      activeSection="projects"
      datasetsHref={`/projects/${encodeURIComponent(projectId)}/datasets/upload`}
      projectId={projectId}
    >
      <section className="mx-auto flex w-full max-w-[1100px] flex-col gap-8 px-5 py-8 sm:px-6 lg:px-8 lg:py-10">
        {isLoading ? <LoadingState /> : null}

        {!isLoading && failure ? (
          <ErrorState failure={failure} onRetry={() => void loadProject()} />
        ) : null}

        {!isLoading && !failure && project ? (
          <>
            <div className="flex items-center gap-2 text-[12px] leading-4 text-[#717973]">
              <Link
                className="group inline-flex items-center gap-1 transition-colors hover:text-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                href="/projects"
              >
                <span aria-hidden="true" className="home-icon text-[16px]">
                  arrow_back
                </span>
                <span>Projects</span>
              </Link>
              <span aria-hidden="true" className="text-[#c1c8c1]">
                /
              </span>
              <span className="truncate font-medium text-[#1b1c19]">{project.name}</span>
            </div>

            <header className="flex flex-col justify-between gap-6 md:flex-row md:items-end">
              <div className="max-w-2xl">
                <h1 className="font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#1b1c19] sm:text-[38px] sm:leading-[46px]">
                  {project.name}
                </h1>
                <p className="mt-1 text-[16px] leading-[26px] text-[#4f6356]">
                  Created on {formatDate(project.created_at)} · Sales workspace
                </p>
              </div>

              <div className="relative flex items-center gap-2 self-start md:self-auto">
                <Link
                  className="inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-4 py-2.5 text-[14px] font-semibold leading-[22px] text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                  href={`/projects/${encodeURIComponent(project.id)}/datasets/upload`}
                >
                  <span aria-hidden="true" className="home-icon text-[18px]">
                    upload_file
                  </span>
                  <span>Upload data</span>
                </Link>
                <button
                  aria-expanded={isMenuOpen}
                  aria-haspopup="menu"
                  aria-label="Project actions"
                  className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-white text-[#4f6356] transition-colors hover:bg-[#efeee8] hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                  onClick={() => setIsMenuOpen((current) => !current)}
                  type="button"
                >
                  <span aria-hidden="true" className="home-icon text-[20px]">
                    more_horiz
                  </span>
                </button>
                {isMenuOpen ? (
                  <div
                    className="absolute right-0 top-12 z-10 w-40 rounded-lg border border-[#e3e3dd] bg-white py-1 shadow-[0_4px_12px_rgba(20,32,25,0.06),0_1px_2px_rgba(20,32,25,0.04)]"
                    role="menu"
                  >
                    <button
                      className="flex w-full items-center gap-2 px-3 py-2 text-left text-[12px] leading-4 text-[#932a22] transition-colors hover:bg-[#fdf0ee] focus:outline-none focus:ring-2 focus:ring-[#d95d50] focus:ring-inset"
                      onClick={openDeleteDialog}
                      role="menuitem"
                      type="button"
                    >
                      <span aria-hidden="true" className="home-icon text-[16px]">
                        delete
                      </span>
                      Delete project
                    </button>
                  </div>
                ) : null}
              </div>
            </header>

            <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
              <MetricCard label="Datasets" value="—" note="Upload a file to begin" />
              <MetricCard label="Dashboards" value="—" note="Available after analysis" />
              <MetricCard
                label="Last activity"
                value={formatDate(project.created_at)}
                note="Project created"
                status="Ready"
              />
            </div>

            <section className="flex flex-col justify-between gap-6 rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8 md:flex-row md:items-center">
              <div className="max-w-2xl">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#d2e8d8]/60 px-2.5 py-0.5 text-[12px] font-medium leading-4 text-[#2f5844]">
                    <span aria-hidden="true" className="home-icon text-[14px]">
                      auto_awesome
                    </span>
                    Recommended next step
                  </span>
                  <span className="text-[12px] leading-4 text-[#717973]">
                    Action required
                  </span>
                </div>
                <h2 className="mt-3 font-display text-[20px] font-medium leading-7 tracking-[-0.01em] text-[#1b1c19]">
                  Upload your first dataset
                </h2>
                <p className="mt-2 text-[14px] leading-[22px] text-[#4f6356]">
                  Add one CSV or XLSX file to create a profile, review possible issues,
                  and unlock column mapping for this workspace.
                </p>
              </div>
              <Link
                className="group inline-flex shrink-0 items-center gap-2 rounded-lg bg-[#f5f4ee] px-4 py-2.5 text-[14px] font-semibold leading-[22px] text-[#1b1c19] transition-colors hover:bg-[#e9e8e2] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                href={`/projects/${encodeURIComponent(project.id)}/datasets/upload`}
              >
                <span>Upload data</span>
                <span
                  aria-hidden="true"
                  className="home-icon text-[16px] transition-transform group-hover:translate-x-0.5"
                >
                  arrow_forward
                </span>
              </Link>
            </section>

            <section className="flex flex-col gap-6 rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h2 className="font-display text-[20px] font-medium leading-7 tracking-[-0.01em] text-[#1b1c19]">
                    Recent activity
                  </h2>
                  <p className="mt-1 text-[12px] leading-4 text-[#717973]">
                    Workspace events recorded by InsightFlow AI
                  </p>
                </div>
                <span className="shrink-0 rounded bg-[#f5f4ee] px-2 py-1 text-[12px] leading-4 text-[#4f6356]">
                  1 event
                </span>
              </div>

              <div className="flex items-center justify-between gap-4 rounded-lg px-3 py-3.5 transition-colors hover:bg-[#f5f4ee]">
                <div className="flex min-w-0 items-center gap-3.5">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#efeee8] text-[#4f6356]">
                    <span aria-hidden="true" className="home-icon text-[18px]">
                      add_task
                    </span>
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-[14px] leading-[22px] text-[#1b1c19]">
                      Project created
                    </p>
                    <p className="text-[12px] leading-4 text-[#717973]">
                      {email ?? "Signed-in owner"}
                    </p>
                  </div>
                </div>
                <span className="shrink-0 pl-4 text-right text-[12px] leading-4 text-[#4f6356]">
                  {formatDate(project.created_at)}
                </span>
              </div>
            </section>
          </>
        ) : null}
      </section>

      {isDeleteDialogOpen && project ? (
        <DeleteDialog
          confirmation={deleteConfirmation}
          deleting={isDeleting}
          projectName={project.name}
          onChange={setDeleteConfirmation}
          onClose={closeDeleteDialog}
          onDelete={() => void handleDelete()}
        />
      ) : null}
    </WorkspaceShell>
  );
}

function MetricCard({
  label,
  note,
  status,
  value,
}: {
  label: string;
  note: string;
  status?: string;
  value: string;
}) {
  return (
    <article className="flex min-h-[152px] flex-col justify-between gap-2 rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8">
      <span className="text-[12px] font-medium uppercase tracking-[0.08em] leading-4 text-[#4f6356]">
        {label}
      </span>
      <div className="flex items-end justify-between gap-3 pt-2">
        <span className="font-display text-[28px] font-normal leading-9 tracking-[-0.01em] text-[#1b1c19]">
          {value}
        </span>
        {status ? (
          <span className="inline-flex items-center gap-1.5 text-[12px] font-medium leading-4 text-[#2f5844]">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[#2f5844]" />
            {status}
          </span>
        ) : (
          <span className="rounded bg-[#f5f4ee] px-2 py-0.5 text-right text-[12px] leading-4 text-[#4f6356]">
            {note}
          </span>
        )}
      </div>
      {status ? (
        <span className="text-[12px] leading-4 text-[#717973]">{note}</span>
      ) : null}
    </article>
  );
}

function LoadingState() {
  return (
    <div aria-label="Loading project overview" className="space-y-8" role="status">
      <div className="h-4 w-40 animate-pulse rounded bg-[#e3e3dd]" />
      <div className="flex flex-col gap-3">
        <div className="h-10 w-3/4 animate-pulse rounded bg-[#e3e3dd]" />
        <div className="h-6 w-1/2 animate-pulse rounded bg-[#e3e3dd]" />
      </div>
      <div className="grid gap-6 md:grid-cols-3">
        {["one", "two", "three"].map((key) => (
          <div className="h-[152px] animate-pulse rounded-xl bg-white" key={key} />
        ))}
      </div>
      <div className="h-40 animate-pulse rounded-xl bg-white" />
      <div className="h-72 animate-pulse rounded-xl bg-white" />
    </div>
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
    <div
      className="rounded-xl border border-[#f4b8b2] bg-[#fdf0ee] p-6 sm:p-8"
      role="alert"
    >
      <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[#932a22]">
        Project unavailable
      </p>
      <h1 className="mt-3 font-display text-[28px] leading-9 tracking-[-0.01em] text-[#1b1c19]">
        {failure.message}
      </h1>
      <p className="mt-2 max-w-xl text-[14px] leading-[22px] text-[#414943]">
        {failure.nextStep}
      </p>
      {failure.requestId ? (
        <p className="mt-3 text-[12px] leading-4 text-[#717973]">
          Request ID: {failure.requestId}
        </p>
      ) : null}
      <button
        className="mt-6 rounded-lg border border-[#932a22] px-4 py-2.5 text-[14px] font-semibold leading-[22px] text-[#932a22] transition-colors hover:bg-[#ffdad6] focus:outline-none focus:ring-2 focus:ring-[#d95d50] focus:ring-offset-2"
        onClick={onRetry}
        type="button"
      >
        Retry
      </button>
    </div>
  );
}

function DeleteDialog({
  confirmation,
  deleting,
  onChange,
  onClose,
  onDelete,
  projectName,
}: {
  confirmation: string;
  deleting: boolean;
  onChange: (value: string) => void;
  onClose: () => void;
  onDelete: () => void;
  projectName: string;
}) {
  const matches = confirmation.trim() === projectName;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="presentation"
    >
      <button
        aria-label="Close delete project dialog"
        className="absolute inset-0 bg-[#142019]/30 backdrop-blur-[2px]"
        onClick={onClose}
        type="button"
      />
      <div
        aria-labelledby="delete-project-title"
        aria-modal="true"
        className="relative z-10 w-full max-w-lg rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_12px_32px_rgba(20,32,25,0.08)] sm:p-8"
        role="dialog"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#ffdad6] text-[#932a22]">
            <span aria-hidden="true" className="home-icon text-[20px]">
              warning
            </span>
          </div>
          <button
            aria-label="Close delete project dialog"
            className="rounded-md p-1 text-[#717973] transition-colors hover:bg-[#f5f4ee] hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            onClick={onClose}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[20px]">
              close
            </span>
          </button>
        </div>
        <h2
          className="mt-4 font-display text-[28px] leading-9 tracking-[-0.01em] text-[#1b1c19]"
          id="delete-project-title"
        >
          Delete project
        </h2>
        <p className="mt-2 text-[14px] leading-[22px] text-[#414943]">
          Everything inside this project will be permanently removed, including uploaded
          datasets, cleaning rules, and generated dashboards.
        </p>
        <p className="mt-4 rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] p-4 text-[12px] leading-[18px] text-[#414943]">
          To confirm, type the project name below:{" "}
          <strong className="text-[#1b1c19]">{projectName}</strong>
        </p>
        <label
          className="mt-5 block text-[14px] font-semibold leading-[22px] text-[#1b1c19]"
          htmlFor="delete-project-confirmation"
        >
          Project name
        </label>
        <input
          autoFocus
          className="mt-1.5 w-full rounded-lg border border-[#e3e3dd] bg-white px-3.5 py-2.5 text-[14px] leading-[22px] text-[#1b1c19] outline-none transition-colors placeholder:text-[#717973] focus:border-[#47715b] focus:ring-2 focus:ring-[#47715b]/15"
          disabled={deleting}
          id="delete-project-confirmation"
          onChange={(event) => onChange(event.target.value)}
          placeholder="Type project name to confirm"
          value={confirmation}
        />
        <div className="mt-6 flex items-center justify-end gap-2 border-t border-[#e3e3dd] pt-4">
          <button
            className="rounded-lg px-4 py-2 text-[14px] leading-[22px] text-[#414943] transition-colors hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            disabled={deleting}
            onClick={onClose}
            type="button"
          >
            Cancel
          </button>
          <button
            className="rounded-lg bg-[#b44237] px-4 py-2 text-[14px] font-semibold leading-[22px] text-white transition-colors hover:bg-[#932a22] disabled:cursor-not-allowed disabled:opacity-40 focus:outline-none focus:ring-2 focus:ring-[#d95d50] focus:ring-offset-2"
            disabled={!matches || deleting}
            onClick={onDelete}
            type="button"
          >
            {deleting ? "Deleting…" : "Delete project"}
          </button>
        </div>
      </div>
    </div>
  );
}
