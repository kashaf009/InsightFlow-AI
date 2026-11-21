"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import {
  createBlogAuthRecovery,
  type BlogAuthRecoveryResult,
} from "@/features/blog/blog-auth-recovery";
import { BlogWorkspace } from "@/features/blog/BlogWorkspace";
import { blogLoginRedirect } from "@/features/blog/blog-workspace-model";

export default function BlogPage() {
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();
  const [activeToken, setActiveToken] = useState<string | null>(null);
  const activeTokenRef = useRef<string | null>(null);
  const recovery = useRef<ReturnType<typeof createBlogAuthRecovery> | null>(null);
  const redirecting = useRef(false);

  const sessionToken = session?.access_token ?? null;
  const token = activeToken ?? sessionToken;

  // Follow Supabase's own token refreshes (auto-refresh timer, another tab) so
  // the workspace always sends the newest access token.
  useEffect(() => {
    if (!sessionToken || sessionToken === activeTokenRef.current) return;
    activeTokenRef.current = sessionToken;
    setActiveToken(sessionToken);
  }, [sessionToken]);

  const redirectToLogin = useCallback(
    (reason?: string) => {
      if (redirecting.current) return;
      redirecting.current = true;
      router.replace(blogLoginRedirect(reason));
    },
    [router],
  );

  // Keep these identities stable. AuthProvider replaces `session` (and therefore
  // `signOut`) on every token-refresh event; if that flowed into
  // `handleSessionExpired`, the workspace would reinitialize on each refresh.
  const signOutRef = useRef(signOut);
  const redirectRef = useRef(redirectToLogin);
  useEffect(() => {
    signOutRef.current = signOut;
    redirectRef.current = redirectToLogin;
  }, [redirectToLogin, signOut]);

  useEffect(() => {
    if (status === "signed-out") redirectToLogin();
  }, [redirectToLogin, status]);

  // Refresh proactively when the tab becomes active again: background tabs
  // throttle timers, so the first request after a long idle can otherwise carry
  // a token that expired while the tab was hidden.
  useEffect(() => {
    if (!supabase) return;
    const refresh = () => {
      void supabase.auth.getSession();
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") refresh();
    };
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [supabase]);

  const getRecovery = useCallback(() => {
    if (!recovery.current) {
      recovery.current = createBlogAuthRecovery({
        // Read the token Supabase currently holds. An explicit refresh is only
        // attempted by createBlogAuthRecovery if this returns the rejected one.
        getSession: async () => {
          if (!supabase) return { accessToken: null };
          const { data } = await supabase.auth.getSession();
          return { accessToken: data.session?.access_token ?? null };
        },
        // `getSession()` exposes the cached token but does not refresh on
        // demand. When the server rejects that exact token, force one refresh
        // through the single shared client; calling this here keeps refresh
        // serialized with Supabase's own auto-refresh and its rotating token.
        refreshSession: async () => {
          if (!supabase) return { accessToken: null };
          const { data } = await supabase.auth.refreshSession();
          return { accessToken: data.session?.access_token ?? null };
        },
        onRecovered: (freshToken) => {
          if (activeTokenRef.current === freshToken) return;
          activeTokenRef.current = freshToken;
          setActiveToken(freshToken);
        },
      });
    }
    return recovery.current;
  }, [supabase]);

  /**
   * A 401 from a blog endpoint is usually a stale access token. Recovery adopts
   * a token Supabase already refreshed, or forces one refresh if Supabase still
   * holds the rejected token. It never signs the user out while a live session
   * exists; only a genuinely empty session returns to login.
   */
  const handleSessionExpired = useCallback(
    async (failedToken: string): Promise<BlogAuthRecoveryResult> => {
      const result = await getRecovery().handleExpired(failedToken);
      if (result === "failed") {
        // Supabase holds no session. Clear any residual auth state so the
        // login page does not bounce straight back to /blog.
        await signOutRef.current();
        redirectRef.current("session_expired");
      }
      return result;
    },
    [getRecovery],
  );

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
  if (status !== "signed-in" || !session || !token) {
    return <ProtectedStatus message="Redirecting you to sign in…" />;
  }

  return (
    <BlogWorkspace
      accessToken={token}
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
        <h1 className="auth-title home-display">Your writer</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
