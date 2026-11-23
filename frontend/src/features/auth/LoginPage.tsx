"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { authErrorMessage, isEmailNotConfirmedError } from "@/lib/auth/errors";
import { DEFAULT_AUTH_REDIRECT, safeNext } from "@/lib/auth/redirect";

export function LoginPage() {
  const router = useRouter();
  const { session, status, supabase } = useAuth();
  const passwordRef = useRef<HTMLInputElement>(null);
  const [nextPath, setNextPath] = useState(DEFAULT_AUTH_REDIRECT);
  const [redirectReady, setRedirectReady] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setNextPath(safeNext(params.get("next")));
    if (params.get("reason") === "session_expired") {
      setNotice("Your previous session timed out. Please authenticate again to resume.");
    }
    setRedirectReady(true);
  }, []);

  useEffect(() => {
    if (redirectReady && status === "signed-in" && session) {
      router.replace(nextPath);
      router.refresh();
    }
  }, [nextPath, redirectReady, router, session, status]);

  function validate(): boolean {
    if (!email.trim() || !/^\S+@\S+\.\S+$/.test(email.trim())) {
      setErrorMessage("Enter a valid work email address.");
      return false;
    }
    if (!password) {
      setErrorMessage("Enter your password to continue.");
      passwordRef.current?.focus();
      return false;
    }
    return true;
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage(null);
    setNotice(null);
    if (!validate() || !supabase) return;

    setIsSubmitting(true);
    const { error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    });

    if (error) {
      setIsSubmitting(false);
      setPassword("");
      if (isEmailNotConfirmedError(error)) {
        setNotice(authErrorMessage(error, "signin"));
      } else {
        setErrorMessage(authErrorMessage(error, "signin"));
      }
      passwordRef.current?.focus();
      return;
    }

    router.replace(nextPath);
    router.refresh();
  }

  if (status === "loading") {
    return <AuthLoadingMessage message="Restoring your session…" />;
  }

  if (status === "unconfigured" || !supabase) {
    return <AuthUnavailableMessage />;
  }

  return (
    <AuthPageShell showBrand>
      <section className="auth-content">
        <header className="auth-title-block">
          <div className="auth-eyebrow">
            <span aria-hidden="true" className="auth-dot" />
            InsightFlow Intelligence
          </div>
          <h1 className="auth-title auth-display">Welcome back</h1>
          <p className="auth-subtitle">
            Enter your credentials to access your sales workspace.
          </p>
        </header>

        <div className="auth-card">
          {notice ? (
            <div
              aria-live="polite"
              className="auth-banner auth-banner-session"
              role="status"
            >
              <span aria-hidden="true" className="auth-icon">
                history
              </span>
              <div>
                <strong>Session or email confirmation notice</strong>
                <p>{notice}</p>
              </div>
            </div>
          ) : null}
          {errorMessage ? (
            <div
              aria-live="assertive"
              className="auth-banner auth-banner-error"
              role="alert"
            >
              <span aria-hidden="true" className="auth-icon">
                error
              </span>
              <div>
                <strong>Authentication failed</strong>
                <p>{errorMessage}</p>
              </div>
            </div>
          ) : null}

          <form
            aria-busy={isSubmitting}
            className="auth-form"
            onSubmit={(event) => void handleSubmit(event)}
          >
            <div className="auth-field">
              <label className="auth-label" htmlFor="login-email">
                Work email
              </label>
              <div className="auth-input-wrap">
                <span aria-hidden="true" className="auth-input-icon auth-icon">
                  mail
                </span>
                <input
                  autoComplete="email"
                  className="auth-input has-icon"
                  id="login-email"
                  onChange={(event) => {
                    setEmail(event.target.value);
                    setErrorMessage(null);
                  }}
                  placeholder="you@company.com"
                  required
                  type="email"
                  value={email}
                />
              </div>
            </div>

            <div className="auth-field">
              <div className="auth-label-row">
                <label className="auth-label" htmlFor="login-password">
                  Password
                </label>
                <Link className="auth-inline-link" href="/forgot-password">
                  Forgot password?
                </Link>
              </div>
              <div className="auth-input-wrap">
                <span aria-hidden="true" className="auth-input-icon auth-icon">
                  lock
                </span>
                <input
                  aria-describedby={errorMessage ? "login-error" : undefined}
                  autoComplete="current-password"
                  className="auth-input has-icon has-toggle"
                  id="login-password"
                  onChange={(event) => {
                    setPassword(event.target.value);
                    setErrorMessage(null);
                  }}
                  placeholder={notice ? "Re-enter your password" : "Enter password"}
                  ref={passwordRef}
                  required
                  type={showPassword ? "text" : "password"}
                  value={password}
                />
                <button
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="auth-toggle auth-focus"
                  disabled={isSubmitting}
                  onClick={() => setShowPassword((visible) => !visible)}
                  type="button"
                >
                  <span aria-hidden="true" className="auth-icon">
                    {showPassword ? "visibility_off" : "visibility"}
                  </span>
                </button>
              </div>
            </div>

            <button
              className="auth-submit auth-focus"
              disabled={isSubmitting}
              type="submit"
            >
              {isSubmitting ? <span aria-hidden="true" className="auth-spinner" /> : null}
              {isSubmitting ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <div className="auth-card-footer">
            Don’t have an account?{" "}
            <Link href={`/signup?next=${encodeURIComponent(nextPath)}`}>
              Create an account
            </Link>
          </div>
        </div>

        <div className="auth-trust">
          <span className="auth-trust-item">
            <span aria-hidden="true" className="auth-icon">
              verified
            </span>
            Verified KPIs
          </span>
          <span className="auth-trust-item">
            <span aria-hidden="true" className="auth-icon">
              history
            </span>
            Evidence trail
          </span>
          <span className="auth-trust-item">
            <span aria-hidden="true" className="auth-icon">
              lock
            </span>
            Private workspace
          </span>
        </div>

        <p className="auth-notice">
          Supabase securely manages identity. InsightFlow uses your verified session to
          protect project data through the API.
        </p>
      </section>
    </AuthPageShell>
  );
}

function AuthLoadingMessage({ message }: { message: string }) {
  return (
    <AuthPageShell>
      <section aria-live="polite" className="auth-content auth-status-content">
        <div className="auth-eyebrow">
          <span aria-hidden="true" className="auth-dot" />
          InsightFlow Intelligence
        </div>
        <h1 className="auth-title auth-display">Loading</h1>
        <p className="auth-subtitle">{message}</p>
      </section>
    </AuthPageShell>
  );
}

function AuthUnavailableMessage() {
  return (
    <AuthPageShell>
      <section aria-live="polite" className="auth-content auth-status-content">
        <div className="auth-eyebrow">
          <span aria-hidden="true" className="auth-dot" />
          InsightFlow Intelligence
        </div>
        <h1 className="auth-title auth-display">Authentication is not configured</h1>
        <p className="auth-subtitle">
          Add the public Supabase URL and anon key to <code>frontend/.env.local</code>,
          then restart the frontend.
        </p>
      </section>
    </AuthPageShell>
  );
}
