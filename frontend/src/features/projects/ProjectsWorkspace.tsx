"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import React from "react";

import {
  ApiError,
  createProject,
  deleteProject,
  listProjects,
  type Project,
} from "@/lib/api/projects";

type ProjectsWorkspaceProps = {
  accessToken: string;
  email: string | undefined;
  onSessionExpired: () => void;
};

function apiMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return `${error.message} ${error.nextStep}`;
  }
  return "The project request failed. Try again.";
}

function isSessionError(error: unknown): boolean {
  return (
    error instanceof ApiError && (error.status === 401 || error.code === "AUTH_REQUIRED")
  );
}

export function ProjectsWorkspace({
  accessToken,
  email,
  onSessionExpired,
}: ProjectsWorkspaceProps) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [deletingProjectId, setDeletingProjectId] = useState<string | null>(null);
  const [projectName, setProjectName] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [formMessage, setFormMessage] = useState<string | null>(null);

  const loadProjects = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      setProjects(await listProjects(accessToken));
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setErrorMessage(apiMessage(error));
      }
    } finally {
      setIsLoading(false);
    }
  }, [accessToken, onSessionExpired]);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  async function handleCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = projectName.trim();
    if (!name) {
      setFormMessage("Enter a project name.");
      return;
    }

    setIsCreating(true);
    setFormMessage(null);
    setErrorMessage(null);
    try {
      const project = await createProject(accessToken, name);
      setProjects((current) => [project, ...current]);
      setProjectName("");
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setFormMessage(apiMessage(error));
      }
    } finally {
      setIsCreating(false);
    }
  }

  async function handleDelete(project: Project) {
    if (!window.confirm(`Delete ${project.name}? This cannot be undone.`)) {
      return;
    }

    setDeletingProjectId(project.id);
    setErrorMessage(null);
    try {
      await deleteProject(accessToken, project.id);
      setProjects((current) => current.filter((item) => item.id !== project.id));
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setErrorMessage(apiMessage(error));
      }
    } finally {
      setDeletingProjectId(null);
    }
  }

  return (
    <section className="mx-auto w-full max-w-7xl px-6 pb-20 pt-10 sm:px-10 lg:px-12 lg:pt-16">
      <div className="flex flex-col justify-between gap-6 border-b border-ink/10 pb-8 sm:flex-row sm:items-end">
        <div>
          <p className="eyebrow text-xs font-bold uppercase text-moss">Workspace</p>
          <h1 className="mt-4 font-display text-5xl leading-none tracking-[-0.045em] sm:text-6xl">
            Your projects.
          </h1>
          <p className="mt-4 max-w-xl text-sm leading-6 text-ink/65">
            Create a private workspace for each business question. Dataset access stays
            behind the API and is scoped to your signed-in account.
          </p>
        </div>
        <div className="flex items-center gap-3 text-sm text-ink/60">
          <span className="max-w-[14rem] truncate" title={email}>
            {email}
          </span>
          <button
            className="rounded-full border border-ink/15 px-4 py-2 font-semibold transition hover:border-ink/40 focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-4 focus:ring-offset-paper"
            onClick={onSessionExpired}
            type="button"
          >
            Sign out
          </button>
        </div>
      </div>

      <div className="mt-10 flex flex-col gap-8">
        <form
          className="rounded-[1.75rem] bg-ink p-6 text-paper shadow-soft sm:p-8 lg:flex lg:items-end lg:justify-between lg:gap-10"
          onSubmit={handleCreate}
        >
          <div className="max-w-xl">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.16em] text-mint">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-mint" />
              New workspace
            </div>
            <h2 className="mt-4 font-display text-3xl tracking-[-0.03em] sm:text-4xl">
              Start with a clear name.
            </h2>
            <p className="mt-3 max-w-lg text-sm leading-6 text-paper/65">
              Create a private home for your datasets, analysis runs, dashboards, and
              reports.
            </p>
          </div>

          <div className="mt-7 w-full lg:mt-0 lg:max-w-[460px]">
            <label className="block text-sm font-semibold" htmlFor="project-name">
              Project name
            </label>
            <div className="mt-2 flex flex-col gap-3 sm:flex-row">
              <input
                aria-describedby={formMessage ? "project-form-message" : undefined}
                className="min-w-0 flex-1 rounded-2xl border border-paper/20 bg-paper/10 px-4 py-3 text-paper outline-none placeholder:text-paper/40 focus:border-mint focus:ring-2 focus:ring-mint/30"
                id="project-name"
                maxLength={120}
                onChange={(event) => setProjectName(event.target.value)}
                placeholder="e.g. Q4 sales review"
                value={projectName}
              />
              <button
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-2xl bg-mint px-5 py-3 text-sm font-bold text-ink transition hover:bg-paper disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-mint focus:ring-offset-4 focus:ring-offset-ink"
                disabled={isCreating}
                type="submit"
              >
                <span aria-hidden="true" className="home-icon text-[18px]">
                  add
                </span>
                {isCreating ? "Creating…" : "Create project"}
              </button>
            </div>
            {formMessage ? (
              <p
                className="mt-3 text-sm leading-6 text-coral"
                id="project-form-message"
                role="alert"
              >
                {formMessage}
              </p>
            ) : null}
          </div>
        </form>

        <section aria-busy={isLoading}>
          <div className="flex flex-col justify-between gap-4 border-b border-ink/10 pb-5 sm:flex-row sm:items-end">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-moss">
                Saved workspaces
              </p>
              <div className="mt-2 flex items-baseline gap-3">
                <h2 className="font-display text-3xl tracking-[-0.03em] sm:text-4xl">
                  Project library
                </h2>
                {!isLoading ? (
                  <span className="rounded-full bg-ink/5 px-2.5 py-1 text-xs font-semibold text-ink/60">
                    {projects.length} {projects.length === 1 ? "project" : "projects"}
                  </span>
                ) : null}
              </div>
              <p className="mt-2 max-w-xl text-sm leading-6 text-ink/60">
                Open a workspace to review its datasets or upload new business data.
              </p>
            </div>
            <button
              className="inline-flex items-center justify-center gap-2 self-start rounded-full border border-ink/15 px-4 py-2 text-sm font-semibold transition hover:border-ink/40 hover:bg-white/60 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-4 focus:ring-offset-paper sm:self-auto"
              disabled={isLoading}
              onClick={() => void loadProjects()}
              type="button"
            >
              <span aria-hidden="true" className="home-icon text-[17px]">
                refresh
              </span>
              Refresh
            </button>
          </div>

          {errorMessage ? (
            <div
              className="mt-6 rounded-2xl border border-coral/40 bg-coral/10 p-5 text-sm leading-6 text-ink"
              role="alert"
            >
              {errorMessage}
            </div>
          ) : null}

          {isLoading ? (
            <div className="mt-6 grid gap-5 md:grid-cols-2 xl:grid-cols-3">
              {["one", "two", "three"].map((item) => (
                <div
                  aria-hidden="true"
                  className="min-h-[230px] animate-pulse rounded-[1.5rem] border border-ink/10 bg-white/55 p-6"
                  key={item}
                >
                  <div className="h-10 w-10 rounded-xl bg-ink/10" />
                  <div className="mt-8 h-6 w-3/4 rounded bg-ink/10" />
                  <div className="mt-3 h-4 w-1/2 rounded bg-ink/5" />
                  <div className="mt-12 h-10 w-full rounded-xl bg-ink/5" />
                </div>
              ))}
            </div>
          ) : projects.length === 0 && !errorMessage ? (
            <div className="mt-6 rounded-[1.5rem] border border-dashed border-ink/20 bg-white/45 px-6 py-14 text-center sm:px-10">
              <span className="inline-flex h-14 w-14 items-center justify-center rounded-2xl bg-ink/5 text-moss">
                <span aria-hidden="true" className="home-icon text-[28px]">
                  folder_open
                </span>
              </span>
              <h3 className="mt-5 font-display text-2xl tracking-[-0.02em]">
                No projects yet.
              </h3>
              <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-ink/60">
                Create your first workspace above to keep data, analysis runs, and
                dashboards together.
              </p>
            </div>
          ) : (
            <ul
              className="mt-6 grid gap-5 md:grid-cols-2 xl:grid-cols-3"
              aria-label="Your projects"
            >
              {projects.map((project) => (
                <ProjectCard
                  deleting={deletingProjectId === project.id}
                  key={project.id}
                  onDelete={() => void handleDelete(project)}
                  project={project}
                />
              ))}
            </ul>
          )}
        </section>
      </div>
    </section>
  );
}

function ProjectCard({
  deleting,
  onDelete,
  project,
}: {
  deleting: boolean;
  onDelete: () => void;
  project: Project;
}) {
  return (
    <li className="group flex min-h-[250px] flex-col justify-between rounded-[1.5rem] border border-ink/10 bg-white/70 p-6 shadow-[0_10px_30px_rgba(20,32,25,0.04)] transition duration-200 hover:-translate-y-0.5 hover:border-moss/30 hover:bg-white hover:shadow-[0_16px_36px_rgba(20,32,25,0.08)]">
      <div>
        <div className="flex items-start justify-between gap-4">
          <span className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-moss/10 text-moss">
            <span aria-hidden="true" className="home-icon text-[24px]">
              folder
            </span>
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-mint/35 px-2.5 py-1 text-[11px] font-bold uppercase tracking-[0.1em] text-moss">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-moss" />
            Ready
          </span>
        </div>
        <h3
          className="mt-8 truncate font-display text-2xl tracking-[-0.025em] text-ink"
          title={project.name}
        >
          {project.name}
        </h3>
        <p className="mt-2 text-xs text-ink/50">
          Created {new Date(project.created_at).toLocaleDateString()}
        </p>
      </div>

      <div className="mt-8 flex flex-wrap items-center gap-2">
        <Link
          className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-moss px-4 py-2.5 text-xs font-bold text-paper transition hover:bg-ink focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-2"
          href={`/projects/${encodeURIComponent(project.id)}/datasets/upload`}
        >
          <span aria-hidden="true" className="home-icon text-[17px]">
            upload_file
          </span>
          Upload
        </Link>
        <Link
          className="inline-flex items-center justify-center rounded-xl border border-ink/15 px-4 py-2.5 text-xs font-bold text-ink transition hover:border-ink/40 hover:bg-paper focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-2"
          href={`/projects/${encodeURIComponent(project.id)}`}
        >
          Open
        </Link>
        <button
          aria-label={`Delete ${project.name}`}
          className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-coral/30 text-coral transition hover:bg-coral/10 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-coral focus:ring-offset-2"
          disabled={deleting}
          onClick={onDelete}
          type="button"
        >
          <span aria-hidden="true" className="home-icon text-[18px]">
            {deleting ? "progress_activity" : "delete"}
          </span>
        </button>
      </div>
    </li>
  );
}
