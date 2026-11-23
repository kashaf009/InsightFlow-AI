"use client";

import Link from "next/link";
import { useState } from "react";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { authCallbackUrl } from "@/lib/auth/redirect";

export default function ForgotPasswordPage() {
  const { supabase, status } = useAuth();
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    if (!supabase) {
      setError("Authentication is not configured for this environment.");
      return;
    }
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
      setError("Enter a valid work email address.");
      return;
    }

    setIsSubmitting(true);
    const { error: resetError } = await supabase.auth.resetPasswordForEmail(
      email.trim(),
      {
        redirectTo: authCallbackUrl("/login"),
      },
    );
    setIsSubmitting(false);
    if (resetError) {
      setError("We could not send the reset link. Try again shortly.");
      return;
    }
    setMessage(
      "If an account exists for that email, a password reset link is on its way.",
    );
  }

  if (status === "loading") {
    return (
      <AuthPageShell>
        <p className="auth-subtitle">Loading…</p>
      </AuthPageShell>
    );
  }

  return (
    <AuthPageShell showBrand>
      <section className="auth-content">
        <header className="auth-title-block">
          <div className="auth-eyebrow">
            <span aria-hidden="true" className="auth-dot" />
            InsightFlow Intelligence
          </div>
          <h1 className="auth-title auth-display">Reset your password</h1>
          <p className="auth-subtitle">We’ll send a secure link to your work email.</p>
        </header>
        <div className="auth-card">
          {error ? (
            <div className="auth-banner auth-banner-error" role="alert">
              {error}
            </div>
          ) : null}
          {message ? (
            <div className="auth-banner auth-banner-info" role="status">
              {message}
            </div>
          ) : null}
          <form className="auth-form" onSubmit={(event) => void handleSubmit(event)}>
            <div className="auth-field">
              <label className="auth-label" htmlFor="reset-email">
                Work email
              </label>
              <div className="auth-input-wrap">
                <span aria-hidden="true" className="auth-input-icon auth-icon">
                  mail
                </span>
                <input
                  autoComplete="email"
                  className="auth-input has-icon"
                  id="reset-email"
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@company.com"
                  required
                  type="email"
                  value={email}
                />
              </div>
            </div>
            <button
              aria-busy={isSubmitting}
              className="auth-submit auth-focus"
              disabled={isSubmitting}
              type="submit"
            >
              {isSubmitting ? <span aria-hidden="true" className="auth-spinner" /> : null}
              {isSubmitting ? "Sending link…" : "Send reset link"}
            </button>
          </form>
          <div className="auth-card-footer">
            <Link href="/login">Return to sign in</Link>
          </div>
        </div>
      </section>
    </AuthPageShell>
  );
}
