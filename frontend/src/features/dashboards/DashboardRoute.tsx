"use client";

import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";

import { DashboardWorkspace } from "./DashboardWorkspace";

export function DashboardRoute() {
  const params = useParams<{ projectId: string }>();
  const projectId = params.projectId;
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();

  useEffect(() => {
    if (status === "signed-out") {
      const nextPath = `/projects/${encodeURIComponent(projectId)}/dashboards`;
      router.replace(`/login?next=${encodeURIComponent(nextPath)}`);
    }
  }, [projectId, router, status]);

  function handleSessionExpired() {
    void signOut().finally(() => {
      const nextPath = `/projects/${encodeURIComponent(projectId)}/dashboards`;
      router.replace(
        `/login?next=${encodeURIComponent(nextPath)}&reason=session_expired`,
      );
    });
  }

  if (status === "loading") {
    return <ProtectedStatus message="Restoring your dashboard session…" />;
  }
  if (status === "unconfigured" || !supabase) {
    return (
      <ProtectedStatus message="Authentication is not configured for this environment." />
    );
  }
  if (status !== "signed-in" || !session) {
    return <ProtectedStatus message="Redirecting you to sign in…" />;
  }

  return (
    <DashboardWorkspace
      accessToken={session.access_token}
      onSessionExpired={handleSessionExpired}
      projectId={projectId}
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
        <h1 className="auth-title home-display">Your dashboards</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
