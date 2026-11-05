"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";
import {
  ErrorState,
  isSessionError,
  SkeletonBlock,
  toRequestFailure,
  type RequestFailure,
} from "@/features/workspace/States";
import { getReport, type ReportDetail } from "@/lib/api/reports";

import { ReportView } from "./ReportView";

export function ReportDetailRoute() {
  const params = useParams<{ reportId: string }>();
  const reportId = params.reportId;
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();
  const [report, setReport] = useState<ReportDetail | null>(null);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const nextPath = `/reports/${encodeURIComponent(reportId ?? "")}`;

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

  const load = useCallback(async () => {
    if (!reportId) return;
    setIsLoading(true);
    setFailure(null);
    try {
      setReport(await getReport(session?.access_token ?? "", reportId));
    } catch (error) {
      if (isSessionError(error)) {
        handleSessionExpired();
      } else {
        setFailure(toRequestFailure(error));
      }
    } finally {
      setIsLoading(false);
    }
  }, [handleSessionExpired, reportId, session?.access_token]);

  useEffect(() => {
    if (status === "signed-in" && session && reportId) {
      void load();
      return;
    }
    setReport(null);
    setFailure(null);
  }, [load, reportId, session, status]);

  if (status === "loading") {
    return <ProtectedStatus message="Restoring your report session…" />;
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
      activeSection="reports"
      onSignOut={() => void signOut().finally(() => router.replace("/"))}
    >
      <section className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-5 py-8 sm:px-6 lg:px-8 lg:py-10">
        <nav
          aria-label="Breadcrumb"
          className="flex flex-wrap items-center gap-2 text-[12px] text-[#717973]"
        >
          <Link className="transition-colors hover:text-[#1b1c19]" href="/reports">
            Reports
          </Link>
          <span aria-hidden="true" className="text-[#c1c8c1]">
            /
          </span>
          <span className="font-medium text-[#1b1c19]">{report?.title ?? "Report"}</span>
        </nav>

        {isLoading ? (
          <ReportLoadingState />
        ) : failure ? (
          <ErrorState
            failure={failure}
            onRetry={() => void load()}
            title="Report unavailable"
          />
        ) : report ? (
          <ReportView
            accessToken={session.access_token}
            onRegenerated={setReport}
            onSessionExpired={handleSessionExpired}
            report={report}
          />
        ) : null}
      </section>
    </WorkspaceShell>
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
        <SkeletonBlock className="h-36" />
        <SkeletonBlock className="h-36" />
        <SkeletonBlock className="h-36" />
        <SkeletonBlock className="h-36" />
      </div>
      <SkeletonBlock className="h-64" />
      <SkeletonBlock className="h-44" />
    </div>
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
        <h1 className="auth-title home-display">Your report</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
