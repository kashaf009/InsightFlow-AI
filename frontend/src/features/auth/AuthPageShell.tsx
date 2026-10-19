import Link from "next/link";

export function AuthPageShell({
  children,
  footer = true,
}: {
  children: React.ReactNode;
  footer?: boolean;
}) {
  return (
    <div className="auth-page">
      <header className="auth-header">
        <div className="auth-header-inner">
          <Link className="auth-wordmark home-display" href="/">
            InsightFlow AI
          </Link>
          <Link className="auth-header-link" href="/">
            Back to home
          </Link>
        </div>
      </header>
      <main className="auth-main">{children}</main>
      {footer ? (
        <footer className="auth-footer">
          <div className="auth-footer-inner">
            <span>© 2025 InsightFlow AI Inc. All rights reserved.</span>
            <div className="auth-footer-links">
              <Link href="/#footer">Privacy Policy</Link>
              <Link href="/#footer">Terms of Service</Link>
            </div>
          </div>
        </footer>
      ) : null}
    </div>
  );
}

export function AuthUnavailable() {
  return (
    <AuthPageShell>
      <section className="auth-content auth-status-content" aria-live="polite">
        <div className="auth-eyebrow">
          <span className="auth-dot" aria-hidden="true" />
          InsightFlow Intelligence
        </div>
        <h1 className="auth-title home-display">Authentication is not configured</h1>
        <p className="auth-subtitle">
          Add the public Supabase URL and anon key to <code>frontend/.env.local</code>,
          then restart the frontend.
        </p>
      </section>
    </AuthPageShell>
  );
}
