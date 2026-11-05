"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";
import {
  isSessionError,
  toRequestFailure,
  type RequestFailure,
} from "@/features/workspace/States";
import { listProjectDashboards, type DashboardSummary } from "@/lib/api/dashboards";
import { openWorkspace } from "@/lib/api/workspace";

import { DashboardListView } from "./DashboardListView";

const NEXT_PATH = "/dashboards";

export function DashboardListRoute() {
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();
  const [dashboards, setDashboards] = useState<DashboardSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [failure, setFailure] = useState<RequestFailure | null>(null);

  useEffect(() => {
    if (status === "signed-out") {
      router.replace(`/login?next=${encodeURIComponent(NEXT_PATH)}`);
    }
  }, [router, status]);

  const handleSessionExpired = useCallback(() => {
    void signOut().finally(() => {
      router.replace(
        `/login?next=${encodeURIComponent(NEXT_PATH)}&reason=session_expired`,
      );
    });
  }, [router, signOut]);

  const load = useCallback(async () => {
    setIsLoading(true);
    setFailure(null);
    try {
      const workspace = await openWorkspace(session?.access_token ?? "");
      if (!workspace.project_id) {
        setDashboards([]);
        setTotal(0);
        return;
      }
      const response = await listProjectDashboards(
        session?.access_token ?? "",
        workspace.project_id,
      );
      setDashboards(response.items);
      setTotal(response.total);
    } catch (error) {
      if (isSessionError(error)) {
        handleSessionExpired();
      } else {
        setFailure(toRequestFailure(error));
      }
    } finally {
      setIsLoading(false);
    }
  }, [handleSessionExpired, session?.access_token]);

  useEffect(() => {
    if (status === "signed-in" && session) {
      void load();
      return;
    }
    setDashboards([]);
    setTotal(0);
  }, [load, session, status]);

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
    <WorkspaceShell
      activeSection="dashboards"
      onSignOut={() => void signOut().finally(() => router.replace("/"))}
    >
      <section className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-5 py-8 sm:px-6 lg:px-8 lg:py-10">
        <DashboardListView
          dashboards={dashboards}
          failure={failure}
          loading={isLoading}
          onCreate={() => router.push("/chat")}
          onOpen={(dashboardId) =>
            router.push(`/dashboards/${encodeURIComponent(dashboardId)}`)
          }
          onRetry={() => void load()}
          total={total}
        />
      </section>
    </WorkspaceShell>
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
