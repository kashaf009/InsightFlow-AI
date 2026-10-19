"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { authErrorMessage } from "@/lib/auth/errors";
import { safeNext } from "@/lib/auth/redirect";

export default function AuthCallbackPage() {
  const router = useRouter();
  const { session, status, supabase } = useAuth();
  const [message, setMessage] = useState("Completing your secure sign-in…");

  useEffect(() => {
    if (!supabase) {
      setMessage("Authentication is not configured for this environment.");
      return;
    }

    let active = true;
    const complete = async () => {
      const params = new URLSearchParams(window.location.search);
      const nextPath = safeNext(params.get("next"));
      const code = params.get("code");

      if (code) {
        const { error } = await supabase.auth.exchangeCodeForSession(code);
        if (error) {
          if (active) setMessage(authErrorMessage(error, "signin"));
          return;
        }
      }

      const { data, error } = await supabase.auth.getSession();
      if (!active) return;
      if (error || !data.session) {
        setMessage(
          error
            ? authErrorMessage(error, "signin")
            : "This confirmation link is invalid or expired.",
        );
        return;
      }

      router.replace(nextPath);
      router.refresh();
    };

    void complete();
    return () => {
      active = false;
    };
  }, [router, supabase]);

  useEffect(() => {
    if (status === "signed-in" && session) {
      const nextPath = safeNext(new URLSearchParams(window.location.search).get("next"));
      router.replace(nextPath);
      router.refresh();
    }
  }, [router, session, status]);

  return (
    <AuthPageShell>
      <section aria-live="polite" className="auth-content auth-status-content">
        <div className="auth-eyebrow">
          <span aria-hidden="true" className="auth-dot" />
          InsightFlow Intelligence
        </div>
        <h1 className="auth-title home-display">
          {message.includes("invalid") ? "Link unavailable" : "One moment"}
        </h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}
