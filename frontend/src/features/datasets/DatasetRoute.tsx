"use client";

import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";

import { DatasetWorkspace, type DatasetView } from "./DatasetWorkspace";

export function DatasetRoute({ view }: { view: DatasetView }) {
  const params = useParams<{ datasetId: string; projectId: string }>();
  const datasetId = params.datasetId;
  const projectId = params.projectId;
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();

  useEffect(() => {
    if (status === "signed-out") {
      const nextPath = `/projects/${encodeURIComponent(projectId)}/datasets/${encodeURIComponent(datasetId)}/${view}`;
      router.replace(`/login?next=${encodeURIComponent(nextPath)}`);
    }
  }, [datasetId, projectId, router, status, view]);

  function handleSessionExpired() {
    void signOut().finally(() => {
      const nextPath = `/projects/${encodeURIComponent(projectId)}/datasets/${encodeURIComponent(datasetId)}/${view}`;
      router.replace(
        `/login?next=${encodeURIComponent(nextPath)}&reason=session_expired`,
      );
    });
  }

  if (status === "loading")
    return <ProtectedStatus message="Restoring your workspace session…" />;
  if (status === "unconfigured" || !supabase) {
    return (
      <ProtectedStatus message="Authentication is not configured for this environment." />
    );
  }
  if (status !== "signed-in" || !session) {
    return <ProtectedStatus message="Redirecting you to sign in…" />;
  }

  return (
    <DatasetWorkspace
      accessToken={session.access_token}
      datasetId={datasetId}
      onSessionExpired={handleSessionExpired}
      projectId={projectId}
      view={view}
    />
  );
}

function ProtectedStatus({ message }: { message: string }) {
  return (
    <AuthPageShell>
      <section aria-live="polite" className="auth-content auth-status-content">
        <div className="auth-eyebrow">
          <span aria-hidden="true" className="auth-dot" />
          InsightFlow Intelligence
        </div>
        <h1 className="auth-title home-display">Your dataset</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
