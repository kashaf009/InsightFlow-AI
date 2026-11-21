"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { WorkspaceEmblem3D } from "@/features/workspace/WorkspaceEmblem3D";
import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";

const NEXT_PATH = "/blog";

export default function BlogPage() {
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();

  useEffect(() => {
    if (status === "signed-out") {
      router.replace(`/login?next=${encodeURIComponent(NEXT_PATH)}`);
    }
  }, [router, status]);

  const handleSignOut = useCallback(() => {
    void signOut().finally(() => {
      router.replace("/");
    });
  }, [router, signOut]);

  if (status === "loading") {
    return <ProtectedStatus message="Opening your blog workspace…" />;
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
    <WorkspaceShell activeSection="blog" onSignOut={handleSignOut}>
      <section className="mx-auto w-full max-w-5xl px-5 py-10 lg:px-10">
        <div className="ws-card flex flex-col items-start gap-5 p-8" data-ws-reveal>
          <WorkspaceEmblem3D className="ws-emblem--header" variant="blog" />
          <div>
            <h1 className="font-display text-2xl text-[#eef7ff]">Your article studio</h1>
            <p className="mt-2 max-w-xl text-[14px] text-[#93aac8]">
              The blog workspace is getting ready. Soon you can brief the agent, watch it
              research and draft, and review a finished article here.
            </p>
          </div>
        </div>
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
        <h1 className="auth-title home-display">Your writer</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
