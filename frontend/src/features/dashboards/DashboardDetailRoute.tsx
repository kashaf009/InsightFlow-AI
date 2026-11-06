"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import React, { useCallback, useEffect, useState } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import {
  ErrorState,
  isSessionError,
  SkeletonBlock,
  toRequestFailure,
  type RequestFailure,
} from "@/features/workspace/States";
import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";
import {
  getDashboard,
  regenerateDashboard,
  type DashboardDetail,
} from "@/lib/api/dashboards";

import { DashboardDetailView } from "./DashboardDetailView";

export function DashboardDetailRoute() {
  const params = useParams<{ dashboardId: string }>();
  const dashboardId = params.dashboardId;
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();
  const [detail, setDetail] = useState<DashboardDetail | null>(null);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [actionError, setActionError] = useState<RequestFailure | null>(null);

  const nextPath = `/dashboards/${encodeURIComponent(dashboardId ?? "")}`;

  useEffect(() => {
    if (status === "signed-out") {
      router.replace(`/login?next=${encodeURIComponent(nextPath)}`);
    }
  }, [nextPath, router, status]);

  const handleSessionExpired = useCallback(() => {
    void signOut().finally(() => {
      router.replace(
        `/login?next=${encodeURIComponent(nextPath)}&reason=session_expired`,
      );
    });
  }, [nextPath, router, signOut]);

  const loadDashboard = useCallback(async () => {
    if (!dashboardId) return;
    setIsLoading(true);
    setFailure(null);
    try {
      const response = await getDashboard(session?.access_token ?? "", dashboardId);
      setDetail(response);
    } catch (error) {
      if (isSessionError(error)) {
        handleSessionExpired();
      } else {
        setFailure(toRequestFailure(error));
      }
    } finally {
      setIsLoading(false);
    }
  }, [dashboardId, handleSessionExpired, session?.access_token]);

  const handleRegenerate = useCallback(async () => {
    if (!dashboardId || !session?.access_token || isRegenerating) return;
    setIsRegenerating(true);
    setActionError(null);
    try {
      const response = await regenerateDashboard(session.access_token, dashboardId);
      setDetail(response);
    } catch (error) {
      if (isSessionError(error)) {
        handleSessionExpired();
      } else {
        setActionError(toRequestFailure(error));
      }
    } finally {
      setIsRegenerating(false);
    }
  }, [dashboardId, handleSessionExpired, isRegenerating, session?.access_token]);

  useEffect(() => {
    if (status === "signed-in" && session && dashboardId) {
      void loadDashboard();
      return;
    }
    setDetail(null);
    setFailure(null);
  }, [dashboardId, loadDashboard, session, status]);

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

  if (detail)
    return (
      <DashboardDetailView
        actionError={actionError}
        detail={detail}
        isRegenerating={isRegenerating}
        onDismissActionError={() => setActionError(null)}
        onRegenerate={() => void handleRegenerate()}
      />
    );

  return (
    <DashboardLoadingFrame>
      <DashboardLoadState
        failure={failure}
        isLoading={isLoading}
        onRetry={() => void loadDashboard()}
      />
    </DashboardLoadingFrame>
  );
}

export function DashboardLoadState({
  failure,
  isLoading,
  onRetry,
}: {
  failure: RequestFailure | null;
  isLoading: boolean;
  onRetry: () => void;
}) {
  if (isLoading) {
    return (
      <div
        aria-busy="true"
        aria-label="Loading dashboard"
        className="flex flex-col gap-6"
        role="status"
      >
        <SkeletonBlock className="h-24" />
        <SkeletonBlock className="h-28" />
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
          <SkeletonBlock className="h-44" />
          <SkeletonBlock className="h-44" />
          <SkeletonBlock className="h-44" />
          <SkeletonBlock className="h-44" />
        </div>
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <SkeletonBlock className="h-72" />
          <SkeletonBlock className="h-72" />
        </div>
      </div>
    );
  }

  if (failure) {
    return (
      <ErrorState failure={failure} onRetry={onRetry} title="Dashboard unavailable" />
    );
  }

  return null;
}

function DashboardLoadingFrame({ children }: { children: React.ReactNode }) {
  return (
    <WorkspaceShell activeSection="dashboards">
      <main className="mx-auto flex w-full max-w-[1180px] flex-col gap-8 px-5 py-8 sm:px-6 lg:px-10 lg:py-12">
        <nav
          aria-label="Breadcrumb"
          className="flex flex-wrap items-center gap-2 text-[12px] text-[#717973]"
        >
          <Link className="transition-colors hover:text-[#1b1c19]" href="/dashboards">
            Dashboards
          </Link>
          <span aria-hidden="true" className="text-[#c1c8c1]">
            /
          </span>
          <span className="font-medium text-[#1b1c19]">Dashboard</span>
        </nav>
        {children}
      </main>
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
        <h1 className="auth-title home-display">Your dashboard</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
