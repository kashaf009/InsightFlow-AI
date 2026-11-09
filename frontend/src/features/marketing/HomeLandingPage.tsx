"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { Session } from "@supabase/supabase-js";

import { useAuth } from "@/features/auth/AuthProvider";

const revenueRows = [
  ["July", "$24,800", "3,120", "18.4%"],
  ["August", "$29,420", "3,490", "19.8%"],
  ["September", "$36,130", "3,810", "21.2%"],
  ["October", "$38,100", "3,870", "22.6%"],
] as const;

export function HomeLandingPage() {
  const [showTable, setShowTable] = useState(false);
  const { session, status } = useAuth();
  const isSignedIn = status === "signed-in" && Boolean(session);
  const startHref = isSignedIn ? "/chat" : "/signup?next=%2Fchat";

  return (
    <div className="home-page">
      <HomeHeader isSignedIn={isSignedIn} />

      <main className="home-main">
        <section className="home-hero home-brief" id="platform">
          <p className="home-eyebrow">
            <span aria-hidden="true" className="home-status-dot" />
            Conversational data intelligence
          </p>
          <h1 className="home-display">Two agents. One source of truth.</h1>
          <p className="home-hero-copy">
            Data Analysis turns raw files into cleaned, validated dashboards and reports.
            Blog Generation writes from that same verified evidence.
          </p>
          <ul className="home-brief-points">
            <li>
              <span aria-hidden="true" className="home-icon">
                check_circle
              </span>
              Clean, validated data
            </li>
            <li>
              <span aria-hidden="true" className="home-icon">
                check_circle
              </span>
              Dashboards &amp; reports
            </li>
            <li>
              <span aria-hidden="true" className="home-icon">
                check_circle
              </span>
              Evidence-grounded writing
            </li>
          </ul>
        </section>

        <section aria-labelledby="agents-title" className="home-agents" id="agents">
          <div className="home-agents-header">
            <p className="home-agents-eyebrow">Agents</p>
            <h2 className="home-agents-title home-display" id="agents-title">
              Pick an agent to get started
            </h2>
            <p className="home-agents-copy">
              Every agent runs on the same evidence-first pipeline: your data is cleaned,
              validated, and analyzed before anything is written.
            </p>
          </div>

          <div className="home-agent-grid">
            <Link
              className="home-agent-card home-focus"
              href={startHref}
              aria-label="Open the Data Analysis workspace"
            >
              <span aria-hidden="true" className="home-agent-icon">
                <span className="home-icon">query_stats</span>
              </span>
              <span className="home-agent-body">
                <span className="home-agent-heading">
                  <span className="home-agent-title">Data Analysis</span>
                  <span className="home-agent-status home-agent-status--ready">
                    Available
                  </span>
                </span>
                <span className="home-agent-description">
                  Upload a spreadsheet, document, or export. Get cleaned data, verified
                  KPIs, dashboards, and reports.
                </span>
                <span className="home-agent-cta">
                  Open workspace
                  <span aria-hidden="true" className="home-icon">
                    arrow_forward
                  </span>
                </span>
              </span>
            </Link>

            <article className="home-agent-card home-agent-card--soon">
              <span aria-hidden="true" className="home-agent-icon">
                <span className="home-icon">edit_note</span>
              </span>
              <span className="home-agent-body">
                <span className="home-agent-heading">
                  <span className="home-agent-title">Blog Generation</span>
                  <span className="home-agent-status home-agent-status--soon">
                    Coming soon
                  </span>
                </span>
                <span className="home-agent-description">
                  Turn verified analysis into long-form articles and posts, grounded in
                  the same evidence as your dashboards.
                </span>
                <span className="home-agent-cta home-agent-cta--muted">
                  In development
                </span>
              </span>
            </article>
          </div>
        </section>

        <section
          aria-labelledby="sample-preview-title"
          className="home-preview-section"
          id="preview"
        >
          <div className="home-preview-card">
            <div className="home-preview-meta">
              <div className="home-file-meta">
                <span className="home-file-chip">
                  <span aria-hidden="true" className="home-icon">
                    description
                  </span>
                  Q3_Regional_Sales_Final.csv
                </span>
                <span className="home-sample-chip">Sample data</span>
              </div>
              <div className="home-pipeline-status">
                <span aria-hidden="true" className="home-status-dot" />
                Pipeline verified
              </div>
            </div>

            <h2 className="sr-only" id="sample-preview-title">
              Sample sales intelligence preview
            </h2>

            <div className="home-kpis">
              <Kpi
                label="Total Revenue"
                value="$128,450"
                badge="+14.2%"
                detail="vs last month"
              />
              <Kpi
                label="Cleaned Rows"
                value="14,290"
                badge="100% valid"
                detail="0 null discrepancies"
              />
              <Kpi
                comparison="+$3.40"
                detail="Indexed across 8 territories"
                label="Average Order Value"
                value="$84.20"
              />
            </div>

            <div className="home-visualization">
              <div className="home-visualization-header">
                <span className="home-visualization-title">Revenue Progression</span>
                <button
                  aria-pressed={showTable}
                  className="home-view-toggle home-focus"
                  onClick={() => setShowTable((current) => !current)}
                  type="button"
                >
                  <span aria-hidden="true" className="home-icon">
                    {showTable ? "show_chart" : "table_chart"}
                  </span>
                  <span>{showTable ? "View as chart" : "View as table"}</span>
                </button>
              </div>

              {showTable ? <RevenueTable /> : <RevenueChart />}
            </div>
          </div>
        </section>

        <section aria-label="Product benefits" className="home-benefits" id="benefits">
          <Benefit
            description="The agent inspects every upload and only cleans what actually needs fixing."
            icon="auto_fix_high"
            title="Clean automatically"
          />
          <Benefit
            description="KPIs, trends, and breakdowns come from deterministic analysis, never guesses."
            icon="insights"
            title="See clearly"
          />
          <Benefit
            description="Ask for a dashboard, a report, or both, then reopen them any time."
            icon="file_upload"
            title="Keep everything"
          />
        </section>
      </main>

      <footer className="home-footer" id="footer">
        <div className="home-footer-inner">
          <span>© 2025 InsightFlow AI Inc. All rights reserved.</span>
          <div className="home-footer-links">
            <a className="home-footer-link" href="#footer">
              Privacy
            </a>
            <a className="home-footer-link" href="#footer">
              Terms
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}

function HomeHeader({ isSignedIn }: { isSignedIn: boolean }) {
  const { session, signOut } = useAuth();
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const profileRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isProfileOpen) return;

    function handlePointerDown(event: MouseEvent) {
      if (!profileRef.current?.contains(event.target as Node)) {
        setIsProfileOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setIsProfileOpen(false);
      }
    }

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isProfileOpen]);

  const displayName = getDisplayName(session);
  const email = session?.user.email ?? "";

  return (
    <header className="home-header">
      <div className="home-header-inner">
        <Link className="home-wordmark home-display" href="#platform">
          InsightFlow AI
        </Link>

        <nav aria-label="Main navigation" className="home-nav">
          <a aria-current="page" className="home-nav-link" href="#platform">
            Platform
          </a>
          <a className="home-nav-link" href="#agents">
            Agents
          </a>
          <a className="home-nav-link" href="#benefits">
            Methodology
          </a>
          <a className="home-nav-link" href="#footer">
            Pricing
          </a>
        </nav>

        <div className="home-header-actions">
          {isSignedIn ? null : (
            <Link className="home-sign-in-link" href="/login?next=%2Fchat">
              Sign in
            </Link>
          )}
          <div className="home-profile" ref={profileRef}>
            <button
              aria-expanded={isProfileOpen}
              aria-label={isSignedIn ? "Open account menu" : "Account menu"}
              className="home-user-mark home-profile-button"
              onClick={() => setIsProfileOpen((current) => !current)}
              type="button"
            >
              <span aria-hidden="true" className="home-icon">
                person
              </span>
            </button>

            {isProfileOpen ? (
              <div className="home-profile-menu">
                {isSignedIn && session ? (
                  <>
                    <div className="home-profile-identity">
                      <span className="home-profile-name">{displayName}</span>
                      <span className="home-profile-email">{email}</span>
                    </div>
                    <button
                      className="home-profile-action"
                      onClick={() => {
                        setIsProfileOpen(false);
                        void signOut();
                      }}
                      type="button"
                    >
                      <span aria-hidden="true" className="home-icon">
                        logout
                      </span>
                      Sign out
                    </button>
                  </>
                ) : (
                  <Link className="home-profile-action" href="/login?next=%2Fchat">
                    <span aria-hidden="true" className="home-icon">
                      login
                    </span>
                    Sign in
                  </Link>
                )}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </header>
  );
}

function getDisplayName(session: Session | null): string {
  const metadata = session?.user.user_metadata as Record<string, unknown> | undefined;
  const candidate = metadata?.full_name ?? metadata?.name ?? metadata?.display_name;
  if (typeof candidate === "string" && candidate.trim()) {
    return candidate.trim();
  }

  const localPart = session?.user.email?.split("@")[0] ?? "";
  const words = localPart.split(/[._-]+/).filter(Boolean);
  if (words.length === 0) {
    return "Your account";
  }

  return words.map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(" ");
}

function Kpi({
  badge,
  comparison,
  detail,
  label,
  value,
}: {
  badge?: string;
  comparison?: string;
  detail: string;
  label: string;
  value: string;
}) {
  return (
    <div className="home-kpi">
      <div className="home-kpi-label">{label}</div>
      <div className="home-kpi-value-row">
        <span className="home-kpi-value home-display">{value}</span>
        {badge ? <span className="home-kpi-badge">{badge}</span> : null}
        {comparison ? <span className="home-kpi-comparison">{comparison}</span> : null}
      </div>
      <div className="home-kpi-detail">{detail}</div>
    </div>
  );
}

function Benefit({
  description,
  icon,
  title,
}: {
  description: string;
  icon: string;
  title: string;
}) {
  return (
    <article className="home-benefit">
      <span aria-hidden="true" className="home-benefit-icon">
        <span className="home-icon">{icon}</span>
      </span>
      <h2>{title}</h2>
      <p>{description}</p>
    </article>
  );
}

function RevenueChart() {
  return (
    <div aria-label="Sample revenue progression chart" role="img">
      <svg
        aria-hidden="true"
        className="home-chart"
        preserveAspectRatio="none"
        viewBox="0 0 800 200"
      >
        <line
          className="home-chart-grid"
          strokeDasharray="3 3"
          x1="0"
          x2="800"
          y1="20"
          y2="20"
        />
        <line
          className="home-chart-grid"
          strokeDasharray="3 3"
          x1="0"
          x2="800"
          y1="75"
          y2="75"
        />
        <line
          className="home-chart-grid"
          strokeDasharray="3 3"
          x1="0"
          x2="800"
          y1="130"
          y2="130"
        />
        <line className="home-chart-grid" x1="0" x2="800" y1="185" y2="185" />
        <polygon
          className="home-chart-area"
          points="40,150 260,110 500,65 740,28 740,185 40,185"
        />
        <polyline className="home-chart-line" points="40,150 260,110 500,65 740,28" />
        <circle className="home-chart-point" cx="40" cy="150" r="4.5" />
        <circle className="home-chart-point" cx="260" cy="110" r="4.5" />
        <circle className="home-chart-point" cx="500" cy="65" r="4.5" />
        <circle className="home-chart-point" cx="740" cy="28" r="4.5" />
      </svg>
      <div className="home-axis-labels">
        <span>Jul ($24.8k)</span>
        <span>Aug ($29.4k)</span>
        <span>Sep ($36.1k)</span>
        <strong>Oct ($38.1k)</strong>
      </div>
    </div>
  );
}

function RevenueTable() {
  return (
    <div className="home-table-wrap">
      <table className="home-table">
        <thead>
          <tr>
            <th scope="col">Month</th>
            <th scope="col">Revenue</th>
            <th scope="col">Valid Rows</th>
            <th scope="col">Net Conversion</th>
          </tr>
        </thead>
        <tbody>
          {revenueRows.map(([month, revenue, rows, conversion]) => (
            <tr key={month}>
              <td>{month}</td>
              <td>{revenue}</td>
              <td>{rows}</td>
              <td>{conversion}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
