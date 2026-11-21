"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { BlogWorkspace } from "@/features/blog/BlogWorkspace";
import {
  blogLoginRedirect,
  shouldRefreshExpiredToken,
} from "@/features/blog/blog-workspace-model";

export default function BlogPage() {
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();
  const [authEpoch, setAuthEpoch] = useState(0);
  const refreshedTokens = useRef<Set<string>>(new Set());
  const refreshAttempts = useRef(0);
  const handlingExpiry = useRef(false);

  const redirectToLogin = useCallback(
    (reason?: string) => {
      router.replace(blogLoginRedirect(reason));
    },
    [router],
  );

  // Supabase emits `signed-out` while we are handling expiry; do not let that
  // race replace the more specific `session_expired` redirect.
  useEffect(() => {
    if (status === "signed-out" && !handlingExpiry.current) redirectToLogin();
  }, [redirectToLogin, status]);

  /**
   * A 401 from a blog endpoint can be a stale local access token, not a lost
   * session. Try one refresh per token and remount the workspace with the new
   * access token before ever signing the user out globally.
   */
  const handleSessionExpired = useCallback(async () => {
    handlingExpiry.current = true;
    const accessToken = session?.access_token;
    if (
      supabase &&
      refreshAttempts.current < 1 &&
      shouldRefreshExpiredToken(accessToken, refreshedTokens.current)
    ) {
      refreshAttempts.current += 1;
      refreshedTokens.current.add(accessToken as string);
      const { data, error } = await supabase.auth.refreshSession();
      if (!error && data.session) {
        handlingExpiry.current = false;
        setAuthEpoch((value) => value + 1);
        return;
      }
    }
    await signOut();
    redirectToLogin("session_expired");
  }, [redirectToLogin, session?.access_token, signOut, supabase]);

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
    <BlogWorkspace
      accessToken={session.access_token}
      key={authEpoch}
      onSessionExpired={() => void handleSessionExpired()}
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
        <h1 className="auth-title home-display">Your writer</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
