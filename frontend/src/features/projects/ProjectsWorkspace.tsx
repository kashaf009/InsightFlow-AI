"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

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

      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,0.75fr)_minmax(0,1.25fr)]">
        <form
          className="rounded-[1.75rem] bg-ink p-6 text-paper shadow-soft sm:p-8"
          onSubmit={handleCreate}
        >
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-mint">
            New workspace
          </p>
          <h2 className="mt-5 font-display text-3xl tracking-[-0.03em]">
            Start with a clear name.
          </h2>
          <label className="mt-8 block text-sm font-semibold" htmlFor="project-name">
            Project name
          </label>
          <input
            aria-describedby={formMessage ? "project-form-message" : undefined}
            className="mt-2 w-full rounded-2xl border border-paper/20 bg-paper/10 px-4 py-3 text-paper outline-none placeholder:text-paper/40 focus:border-mint focus:ring-2 focus:ring-mint/30"
            id="project-name"
            maxLength={120}
            onChange={(event) => setProjectName(event.target.value)}
            placeholder="e.g. Q4 sales review"
            value={projectName}
          />
          <button
            className="mt-4 w-full rounded-full bg-mint px-5 py-3 text-sm font-bold text-ink transition hover:bg-paper disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-mint focus:ring-offset-4 focus:ring-offset-ink"
            disabled={isCreating}
            type="submit"
          >
            {isCreating ? "Creating…" : "Create project"}
          </button>
          {formMessage ? (
            <p
              className="mt-4 text-sm leading-6 text-coral"
              id="project-form-message"
              role="alert"
            >
              {formMessage}
            </p>
          ) : null}
        </form>

        <div aria-busy={isLoading}>
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-moss">
                Saved workspaces
              </p>
              <h2 className="mt-2 text-xl font-bold">Projects</h2>
            </div>
            <button
              className="rounded-full border border-ink/15 px-4 py-2 text-sm font-semibold transition hover:border-ink/40 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-4 focus:ring-offset-paper"
              disabled={isLoading}
              onClick={() => void loadProjects()}
              type="button"
            >
              Refresh
            </button>
          </div>

          {errorMessage ? (
            <div
              className="mt-5 rounded-2xl border border-coral/40 bg-coral/10 p-5 text-sm leading-6 text-ink"
              role="alert"
            >
              {errorMessage}
            </div>
          ) : null}

          {isLoading ? (
            <div className="mt-5 rounded-3xl border border-ink/10 bg-white/55 p-8 text-sm text-ink/60">
              Loading your projects…
            </div>
          ) : projects.length === 0 && !errorMessage ? (
            <div className="mt-5 rounded-3xl border border-dashed border-ink/20 bg-white/45 p-8">
              <p className="font-semibold">No projects yet.</p>
              <p className="mt-2 text-sm leading-6 text-ink/60">
                Create your first workspace to keep data, analysis runs, and dashboards
                together.
              </p>
            </div>
          ) : (
            <ul className="mt-5 grid gap-3" aria-label="Your projects">
              {projects.map((project) => (
                <li
                  className="flex items-center justify-between gap-4 rounded-3xl border border-ink/10 bg-white/55 p-5"
                  key={project.id}
                >
                  <div className="min-w-0">
                    <p className="truncate font-semibold">{project.name}</p>
                    <p className="mt-1 text-xs text-ink/50">
                      Created {new Date(project.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Link
                      className="rounded-full border border-ink/15 px-3 py-2 text-xs font-bold text-ink transition hover:border-ink/40 focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-2"
                      href={`/projects/${encodeURIComponent(project.id)}/datasets/upload`}
                    >
                      Upload data
                    </Link>
                    <button
                      aria-label={`Delete ${project.name}`}
                      className="rounded-full border border-coral/40 px-3 py-2 text-xs font-bold text-coral transition hover:bg-coral/10 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-coral focus:ring-offset-2"
                      disabled={deletingProjectId === project.id}
                      onClick={() => void handleDelete(project)}
                      type="button"
                    >
                      {deletingProjectId === project.id ? "Deleting…" : "Delete"}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}
