"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { createBlogAuthRecovery } from "@/features/blog/blog-auth-recovery";
import { BlogWorkspace } from "@/features/blog/BlogWorkspace";
import { blogLoginRedirect } from "@/features/blog/blog-workspace-model";

export default function BlogPage() {
  const router = useRouter();
  const { session, signOut, status, supabase } = useAuth();
  const [authEpoch, setAuthEpoch] = useState(0);
  const recovery = useRef<ReturnType<typeof createBlogAuthRecovery> | null>(null);
  const handlingExpiry = useRef(false);
  const finishing = useRef(false);
  const redirecting = useRef(false);

  const redirectToLogin = useCallback(
    (reason?: string) => {
      if (redirecting.current) return;
      redirecting.current = true;
      router.replace(blogLoginRedirect(reason));
    },
    [router],
  );

  // Supabase emits `signed-out` while we are handling expiry; do not let that
  // race replace the more specific `session_expired` redirect.
  useEffect(() => {
    if (status === "signed-out" && !handlingExpiry.current) redirectToLogin();
  }, [redirectToLogin, status]);

  const getRecovery = useCallback(() => {
    if (!recovery.current) {
      recovery.current = createBlogAuthRecovery({
        getSession: async () => {
          if (!supabase) return { accessToken: null };
          const { data } = await supabase.auth.getSession();
          return { accessToken: data.session?.access_token ?? null };
        },
        refreshSession: async () => {
          if (!supabase) return null;
          const { data, error } = await supabase.auth.refreshSession();
          if (error) return null;
          return { accessToken: data.session?.access_token ?? null };
        },
        onRecovered: () => setAuthEpoch((value) => value + 1),
      });
    }
    return recovery.current;
  }, [supabase]);

  /**
   * A 401 from a blog endpoint is often a stale access token, not a lost
   * session. Recoveries are serialized so concurrent 401s share one refresh,
   * and only a genuinely failed recovery signs the user out.
   */
  const handleSessionExpired = useCallback(
    async (failedToken: string) => {
      handlingExpiry.current = true;
      const result = await getRecovery().handleExpired(failedToken);
      if (result === "recovered") {
        handlingExpiry.current = false;
        return;
      }
      if (finishing.current) return;
      finishing.current = true;
      await signOut();
      redirectToLogin("session_expired");
    },
    [getRecovery, redirectToLogin, signOut],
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
  if (status !== "signed-in" || !session) {
    return <ProtectedStatus message="Redirecting you to sign in…" />;
  }

  return (
    <BlogWorkspace
      accessToken={session.access_token}
      key={authEpoch}
      onSessionExpired={(failedToken) => void handleSessionExpired(failedToken)}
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
