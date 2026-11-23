"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AuthPageShell } from "@/features/auth/AuthPageShell";
import { useAuth } from "@/features/auth/AuthProvider";
import { authErrorMessage, isDuplicateEmailError } from "@/lib/auth/errors";
import { authCallbackUrl, DEFAULT_AUTH_REDIRECT, safeNext } from "@/lib/auth/redirect";

export function SignupPage() {
  const router = useRouter();
  const { session, status, supabase } = useAuth();
  const [nextPath, setNextPath] = useState(DEFAULT_AUTH_REDIRECT);
  const [redirectReady, setRedirectReady] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmation, setShowConfirmation] = useState(false);
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [confirmationSent, setConfirmationSent] = useState(false);
  const [resendMessage, setResendMessage] = useState<string | null>(null);
  const [resendCooldown, setResendCooldown] = useState(0);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setNextPath(safeNext(params.get("next")));
    setRedirectReady(true);
  }, []);

  useEffect(() => {
    if (redirectReady && status === "signed-in" && session && !confirmationSent) {
      router.replace(nextPath);
      router.refresh();
    }
  }, [confirmationSent, nextPath, redirectReady, router, session, status]);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setInterval(() => {
      setResendCooldown((current) => Math.max(current - 1, 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [resendCooldown]);

  function validate(): boolean {
    if (!email.trim() || !/^\S+@\S+\.\S+$/.test(email.trim())) {
      setFieldError("Enter a valid work email address.");
      return false;
    }
    if (
      password.length < 8 ||
      !/[A-Z]/.test(password) ||
      !/[0-9]/.test(password) ||
      !/[^A-Za-z0-9]/.test(password)
    ) {
      setFieldError(
        "Use at least 8 characters with one uppercase letter, number, and symbol.",
      );
      return false;
    }
    if (password !== confirmation) {
      setFieldError("Passwords do not match. Please verify both entries.");
      return false;
    }
    if (!termsAccepted) {
      setFieldError("Accept the Terms of Service and Privacy Notice to continue.");
      return false;
    }
    return true;
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFieldError(null);
    setSubmitError(null);
    if (!validate() || !supabase) return;

    setIsSubmitting(true);
    const { data, error } = await supabase.auth.signUp({
      email: email.trim(),
      password,
      options: { emailRedirectTo: authCallbackUrl(nextPath) },
    });

    if (error) {
      setIsSubmitting(false);
      setSubmitError(authErrorMessage(error, "signup"));
      return;
    }

    if (data.user?.identities && data.user.identities.length === 0) {
      setIsSubmitting(false);
      setSubmitError(
        isDuplicateEmailError(error)
          ? authErrorMessage(error, "signup")
          : "An account with this email already exists. Try signing in instead.",
      );
      return;
    }

    if (data.session) {
      router.replace(nextPath);
      router.refresh();
      return;
    }

    setIsSubmitting(false);
    setConfirmationSent(true);
  }

  async function resendConfirmation() {
    if (!supabase || resendCooldown > 0) return;
    setResendMessage(null);
    const { error } = await supabase.auth.resend({ type: "signup", email: email.trim() });
    if (error) {
      setResendMessage(authErrorMessage(error, "resend"));
      return;
    }
    setResendMessage("Confirmation email sent again.");
    setResendCooldown(30);
  }

  if (status === "loading")
    return <AuthStatusMessage title="Loading" message="Restoring your session…" />;
  if (status === "unconfigured" || !supabase) return <AuthUnavailableMessage />;

  return (
    <AuthPageShell showBrand>
      <section className="auth-content">
        <header className="auth-title-block">
          <div className="auth-eyebrow">
            <span aria-hidden="true" className="auth-dot" />
            INSIGHTFLOW INTELLIGENCE
          </div>
          <h1 className="auth-title auth-display">Create your account</h1>
          <p className="auth-subtitle">
            Start turning raw sales data into actionable answers.
          </p>
        </header>

        <div className="auth-card">
          {confirmationSent ? (
            <ConfirmationView
              email={email}
              onResend={() => void resendConfirmation()}
              resendCooldown={resendCooldown}
              resendMessage={resendMessage}
            />
          ) : (
            <>
              {submitError ? (
                <div
                  aria-live="assertive"
                  className="auth-banner auth-banner-error"
                  role="alert"
                >
                  <span aria-hidden="true" className="auth-icon">
                    error
                  </span>
                  <div>
                    <strong>Account creation failed</strong>
                    <p>{submitError}</p>
                  </div>
                </div>
              ) : null}
              <form
                aria-busy={isSubmitting}
                className="auth-form"
                onSubmit={(event) => void handleSubmit(event)}
              >
                <div className="auth-field">
                  <div className="auth-label-row">
                    <label className="auth-label" htmlFor="signup-email">
                      Work email
                    </label>
                    <span className="auth-helper">Corporate domain preferred</span>
                  </div>
                  <div className="auth-input-wrap">
                    <input
                      autoComplete="email"
                      aria-invalid={Boolean(fieldError)}
                      className="auth-input has-toggle"
                      id="signup-email"
                      onChange={(event) => {
                        setEmail(event.target.value);
                        setFieldError(null);
                        setSubmitError(null);
                      }}
                      placeholder="you@company.com"
                      required
                      type="email"
                      value={email}
                    />
                    <span
                      aria-hidden="true"
                      className="auth-input-icon auth-icon"
                      style={{ left: "auto", right: "14px" }}
                    >
                      mail
                    </span>
                  </div>
                </div>

                <div className="auth-field">
                  <div className="auth-label-row">
                    <label className="auth-label" htmlFor="signup-password">
                      Password
                    </label>
                    <span className="auth-helper">Min. 8 characters</span>
                  </div>
                  <div className="auth-input-wrap">
                    <input
                      aria-invalid={Boolean(fieldError)}
                      className="auth-input has-toggle"
                      id="signup-password"
                      onChange={(event) => {
                        setPassword(event.target.value);
                        setFieldError(null);
                      }}
                      placeholder="Enter password"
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
                  <p className="auth-password-helper">
                    Include at least one uppercase letter, number, and symbol.
                  </p>
                </div>

                <div className="auth-field">
                  <label className="auth-label" htmlFor="signup-confirmation">
                    Confirm password
                  </label>
                  <div className="auth-input-wrap">
                    <input
                      aria-invalid={Boolean(fieldError)}
                      className="auth-input has-toggle"
                      id="signup-confirmation"
                      onChange={(event) => {
                        setConfirmation(event.target.value);
                        setFieldError(null);
                      }}
                      placeholder="Re-enter password"
                      required
                      type={showConfirmation ? "text" : "password"}
                      value={confirmation}
                    />
                    <button
                      aria-label={
                        showConfirmation
                          ? "Hide confirmation password"
                          : "Show confirmation password"
                      }
                      className="auth-toggle auth-focus"
                      disabled={isSubmitting}
                      onClick={() => setShowConfirmation((visible) => !visible)}
                      type="button"
                    >
                      <span aria-hidden="true" className="auth-icon">
                        {showConfirmation ? "visibility_off" : "visibility"}
                      </span>
                    </button>
                  </div>
                </div>

                {fieldError ? (
                  <p aria-live="polite" className="auth-field-error" role="alert">
                    <span aria-hidden="true" className="auth-icon">
                      error
                    </span>
                    {fieldError}
                  </p>
                ) : null}

                <label className="auth-terms">
                  <input
                    checked={termsAccepted}
                    className="auth-checkbox"
                    disabled={isSubmitting}
                    onChange={(event) => {
                      setTermsAccepted(event.target.checked);
                      setFieldError(null);
                    }}
                    type="checkbox"
                  />
                  <span>
                    I agree to the <Link href="/#footer">Terms of Service</Link> and{" "}
                    <Link href="/#footer">Privacy Notice</Link> regarding revenue data
                    processing.
                  </span>
                </label>

                <button
                  className="auth-submit auth-focus"
                  disabled={isSubmitting}
                  type="submit"
                >
                  {isSubmitting ? (
                    <span aria-hidden="true" className="auth-spinner" />
                  ) : null}
                  {isSubmitting ? "Creating account…" : "Create account"}
                  {!isSubmitting ? (
                    <span aria-hidden="true" className="auth-icon">
                      arrow_forward
                    </span>
                  ) : null}
                </button>
              </form>

              <div className="auth-card-footer">
                Already have an account?{" "}
                <Link href={`/login?next=${encodeURIComponent(nextPath)}`}>Sign in</Link>
              </div>
            </>
          )}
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
          Supabase manages identity securely. Your account session is used only to protect
          your InsightFlow workspace.
        </p>
      </section>
    </AuthPageShell>
  );
}

function ConfirmationView({
  email,
  onResend,
  resendCooldown,
  resendMessage,
}: {
  email: string;
  onResend: () => void;
  resendCooldown: number;
  resendMessage: string | null;
}) {
  return (
    <section aria-live="polite" className="auth-confirmation">
      <div aria-hidden="true" className="auth-confirmation-icon">
        <span className="auth-icon">mark_email_read</span>
      </div>
      <div>
        <div className="auth-confirmation-badge">
          <span aria-hidden="true" className="auth-dot" />
          Verification Link Dispatched
        </div>
        <h2 className="auth-confirmation-heading auth-display">Check your email</h2>
        <p className="auth-confirmation-copy">
          We sent a confirmation link to <strong>{email}</strong>. Click it to activate
          your account and continue to your workspace.
        </p>
      </div>
      <div className="auth-confirmation-guidance">
        <span aria-hidden="true" className="auth-icon">
          info
        </span>
        <span>
          Check your corporate spam folder if the message does not arrive shortly.
        </span>
      </div>
      <div className="auth-confirmation-actions">
        <button
          className="auth-inline-link auth-focus"
          disabled={resendCooldown > 0}
          onClick={onResend}
          type="button"
        >
          {resendCooldown > 0
            ? `Resend in ${resendCooldown}s`
            : "Resend confirmation email"}
        </button>
        {resendMessage ? (
          <span className="auth-confirmation-copy">{resendMessage}</span>
        ) : null}
        <Link className="auth-inline-link" href="/signup">
          ← Return to registration
        </Link>
      </div>
    </section>
  );
}

function AuthStatusMessage({ title, message }: { title: string; message: string }) {
  return (
    <AuthPageShell>
      <section aria-live="polite" className="auth-content auth-status-content">
        <div className="auth-eyebrow">
          <span aria-hidden="true" className="auth-dot" />
          InsightFlow Intelligence
        </div>
        <h1 className="auth-title auth-display">{title}</h1>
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
