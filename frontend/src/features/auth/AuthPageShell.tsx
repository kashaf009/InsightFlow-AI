import Link from "next/link";

const BRAND_POINTS = [
  { icon: "verified", label: "Verified KPIs, not guesses" },
  { icon: "bolt", label: "Streaming analysis, end to end" },
  { icon: "history", label: "Every step in the evidence trail" },
];

export function AuthPageShell({
  children,
  footer = true,
  showBrand = false,
}: {
  children: React.ReactNode;
  footer?: boolean;
  showBrand?: boolean;
}) {
  const main = <main className="auth-main">{children}</main>;

  return (
    <div className="auth-page">
      <div aria-hidden="true" className="auth-ambient" />
      <header className="auth-header">
        <div className="auth-header-inner">
          <Link className="auth-wordmark" href="/">
            <span aria-hidden="true" className="auth-wordmark-mark">
              <span className="auth-icon">water</span>
            </span>
            InsightFlow AI
          </Link>
          <Link className="auth-header-link" href="/">
            Back to home
          </Link>
        </div>
      </header>
      {showBrand ? (
        <div className="auth-layout">
          <aside aria-hidden="true" className="auth-brand">
            <div className="auth-brand-inner">
              <div className="auth-brand-kicker">
                <span className="auth-dot" />
                Deep Current · Intelligence
              </div>
              <h2 className="auth-brand-title auth-display">
                Answers you can trace back to the source.
              </h2>
              <p className="auth-brand-copy">
                InsightFlow cleans, validates, and analyzes your sales data, then shows
                the evidence behind every number.
              </p>
              <ul className="auth-brand-points">
                {BRAND_POINTS.map((point) => (
                  <li className="auth-brand-point" key={point.label}>
                    <span className="auth-icon">{point.icon}</span>
                    {point.label}
                  </li>
                ))}
              </ul>
              <div className="auth-brand-meter">
                <span>Evidence first</span>
                <span className="auth-brand-track">
                  <span className="auth-brand-fill" />
                </span>
                <span>01 / 03</span>
              </div>
            </div>
          </aside>
          {main}
        </div>
      ) : (
        main
      )}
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
