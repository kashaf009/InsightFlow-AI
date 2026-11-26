"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { ChatWorkspace } from "@/features/workspace/ChatWorkspace";

const NEXT_PATH = "/chat";

export default function ChatPage() {
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();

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

  const handleSignOut = useCallback(() => {
    void signOut().finally(() => {
      router.replace("/");
    });
  }, [router, signOut]);

  if (status === "loading") {
    return <ProtectedStatus message="Opening your analysis workspace…" />;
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
    <ChatWorkspace
      accessToken={session.access_token}
      cacheScope={session.user.id}
      onSessionExpired={handleSessionExpired}
      onSignOut={handleSignOut}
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
        <h1 className="auth-title home-display">Your analyst</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
