"use client";

import { useCallback, useEffect } from "react";
import { useRouter } from "next/navigation";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { ProjectsWorkspace } from "@/features/projects/ProjectsWorkspace";

export default function ProjectsRoute() {
  const router = useRouter();
  const { session, status, signOut, supabase } = useAuth();

  useEffect(() => {
    if (status === "signed-out") {
      router.replace("/login?next=%2Fprojects");
    }
  }, [router, status]);

  const handleSessionExpired = useCallback(() => {
    void signOut().finally(() => {
      router.replace("/login?next=%2Fprojects&reason=session_expired");
    });
  }, [router, signOut]);

  if (status === "loading") {
    return <ProtectedStatus message="Restoring your workspace session…" />;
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
    <main className="min-h-screen bg-paper text-ink">
      <ProjectsWorkspace
        accessToken={session.access_token}
        email={session.user.email}
        onSessionExpired={handleSessionExpired}
      />
    </main>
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
        <h1 className="auth-title home-display">Your workspace</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
