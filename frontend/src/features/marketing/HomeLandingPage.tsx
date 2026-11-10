"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

import { useAuth } from "@/features/auth/AuthProvider";

import { AgentEmblem3D } from "./AgentEmblem3D";
import { Chart3D } from "./Chart3D";
import { UnderwaterScene } from "./UnderwaterScene";

const heroWords = [
  { text: "Two", accent: false },
  { text: "agents.", accent: false },
  { text: "One", accent: false },
  { text: "source", accent: true },
  { text: "of", accent: true },
  { text: "truth.", accent: true },
] as const;

const heroStats = [
  { label: "Rows cleaned", value: 14290, suffix: "", prefix: "" },
  { label: "KPIs verified", value: 42, suffix: "", prefix: "" },
  { label: "Evidence trail", value: 100, suffix: "%", prefix: "" },
] as const;

const dataAnalysisFeatures = [
  "Clean & validate",
  "Verified KPIs",
  "Dashboards",
  "Reports",
] as const;

const blogFeatures = [
  "Evidence outlines",
  "Grounded drafts",
  "Citation trail",
  "SEO ready",
] as const;

const pipelineSteps = [
  {
    icon: "cloud_upload",
    title: "Ingest",
    copy: "Drop a spreadsheet, export, or document. CSV, XLSX, JSON, PDF, and plain text are accepted.",
    tag: "CSV · XLSX · JSON · PDF",
  },
  {
    icon: "cleaning_services",
    title: "Clean & validate",
    copy: "The agent inspects every column, repairs types, audits nulls, and versions the raw file.",
    tag: "Deterministic fixes",
  },
  {
    icon: "query_stats",
    title: "Analyze",
    copy: "Revenue, margin, conversion, and territory KPIs are computed from the cleaned dataset.",
    tag: "No guesses",
  },
  {
    icon: "rocket_launch",
    title: "Publish",
    copy: "Turn the same verified evidence into a dashboard, a report, or a grounded blog draft.",
    tag: "One source of truth",
  },
] as const;

const capabilities = [
  {
    icon: "upload_file",
    title: "Bring any file",
    copy: "CSV, XLSX, JSON, NDJSON, PDF, TXT, and Markdown uploads land in one workspace.",
  },
  {
    icon: "auto_fix_high",
    title: "Deterministic cleaning",
    copy: "Type repair, duplicate removal, and a null audit run before any number is trusted.",
  },
  {
    icon: "monitoring",
    title: "Verified KPI engine",
    copy: "Revenue, AOV, conversion, and territory intelligence computed from the same data.",
  },
  {
    icon: "dashboard",
    title: "Saved dashboards",
    copy: "Build once, reopen any time. Every chart stays tied to its evidence and version.",
  },
  {
    icon: "description",
    title: "Reports & exports",
    copy: "Standalone HTML reports and formula-safe CSV exports with short-lived links.",
  },
  {
    icon: "edit_note",
    title: "Grounded writing",
    copy: "Blog drafts that cite the verified analysis instead of inventing their own numbers.",
  },
] as const;

const methodPoints = [
  {
    title: "Evidence first",
    copy: "Nothing is written or charted until the upload is cleaned and validated.",
  },
  {
    title: "Traceable by default",
    copy: "Every KPI and paragraph keeps a link back to the rows that produced it.",
  },
  {
    title: "No invented numbers",
    copy: "Deterministic analysis powers the dashboard, the report, and the writing.",
  },
] as const;

type ChartViewMode = "bar3d" | "line" | "table";

const chartViews: Array<{ id: ChartViewMode; label: string; icon: string }> = [
  { id: "bar3d", label: "3D", icon: "view_in_ar" },
  { id: "line", label: "Line", icon: "show_chart" },
  { id: "table", label: "Table", icon: "table_chart" },
];

function formatCounter(value: number, decimals: number): string {
  return value.toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function HomeLandingPage() {
  const [viewMode, setViewMode] = useState<ChartViewMode>("bar3d");
  const { session, status } = useAuth();
  const isSignedIn = status === "signed-in" && Boolean(session);
  const startHref = isSignedIn ? "/chat" : "/signup?next=%2Fchat";
  const pageRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const root = pageRef.current;
    if (!root || typeof window === "undefined") return;

    gsap.registerPlugin(ScrollTrigger);
    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const hasFinePointer = window.matchMedia("(pointer: fine)").matches;
    const cleanups: Array<() => void> = [];

    const context = gsap.context(() => {
      if (prefersReducedMotion) {
        gsap.set(".home-chart-line", { strokeDashoffset: 0 });
        return;
      }

      const intro = gsap.timeline({
        defaults: { ease: "power3.out", duration: 0.9 },
      });

      intro
        .from(".home-nav", { y: -26, opacity: 0, duration: 0.7 })
        .from(".home-eyebrow", { y: 16, opacity: 0, duration: 0.5 }, "-=0.35")
        .from(
          ".home-word",
          { yPercent: 118, opacity: 0, stagger: 0.07, duration: 0.95 },
          "-=0.2",
        )
        .from(".home-hero-copy", { y: 22, opacity: 0, duration: 0.6 }, "-=0.55")
        .from(
          ".home-hero-actions > *",
          { y: 18, opacity: 0, stagger: 0.1, duration: 0.55 },
          "-=0.4",
        )
        .from(".home-hero-stats", { y: 24, opacity: 0, duration: 0.6 }, "-=0.35")
        .from(".home-scroll-cue", { opacity: 0, duration: 0.5 }, "-=0.25");

      gsap.utils.toArray<HTMLElement>("[data-reveal]").forEach((element) => {
        gsap.fromTo(
          element,
          { y: 46, opacity: 0 },
          {
            y: 0,
            opacity: 1,
            duration: 1,
            ease: "power3.out",
            clearProps: "all",
            scrollTrigger: {
              trigger: element,
              start: "top 88%",
              once: true,
            },
          },
        );
      });

      gsap.utils.toArray<HTMLElement>("[data-reveal-group]").forEach((group) => {
        gsap.fromTo(
          Array.from(group.children),
          { y: 38, opacity: 0 },
          {
            y: 0,
            opacity: 1,
            duration: 0.8,
            stagger: 0.09,
            ease: "power3.out",
            clearProps: "all",
            scrollTrigger: {
              trigger: group,
              start: "top 85%",
              once: true,
            },
          },
        );
      });

      gsap.fromTo(
        ".home-pipeline-progress",
        { scaleX: 0 },
        {
          scaleX: 1,
          ease: "none",
          scrollTrigger: {
            trigger: ".home-pipeline-track",
            start: "top 80%",
            end: "bottom 62%",
            scrub: 0.6,
          },
        },
      );

      gsap.utils.toArray<HTMLElement>(".home-pipeline-step").forEach((step) => {
        ScrollTrigger.create({
          trigger: step,
          start: "top 74%",
          once: true,
          onEnter: () => step.classList.add("is-lit"),
        });
      });

      const chartPath = root.querySelector<SVGPathElement>(".home-chart-line");
      if (chartPath) {
        gsap.fromTo(
          chartPath,
          { strokeDashoffset: 1 },
          {
            strokeDashoffset: 0,
            duration: 1.9,
            ease: "power2.inOut",
            scrollTrigger: {
              trigger: ".home-preview-card",
              start: "top 72%",
              once: true,
            },
          },
        );
      }

      gsap.from(".home-chart-point", {
        scale: 0,
        transformOrigin: "50% 50%",
        stagger: 0.12,
        duration: 0.55,
        delay: 0.5,
        ease: "back.out(2)",
        scrollTrigger: {
          trigger: ".home-preview-card",
          start: "top 72%",
          once: true,
        },
      });

      gsap.utils.toArray<HTMLElement>("[data-counter]").forEach((element) => {
        const target = Number(element.dataset.counter ?? "0");
        const prefix = element.dataset.prefix ?? "";
        const suffix = element.dataset.suffix ?? "";
        const decimals = Number(element.dataset.decimals ?? "0");
        const state = { value: 0 };

        gsap.to(state, {
          value: target,
          duration: 1.6,
          ease: "power2.out",
          scrollTrigger: {
            trigger: element,
            start: "top 90%",
            once: true,
          },
          onUpdate: () => {
            element.textContent = `${prefix}${formatCounter(state.value, decimals)}${suffix}`;
          },
          onComplete: () => {
            element.textContent = `${prefix}${formatCounter(target, decimals)}${suffix}`;
          },
        });
      });

      if (!hasFinePointer) return;

      gsap.utils.toArray<HTMLElement>(".home-tilt").forEach((card) => {
        const setRotateX = gsap.quickTo(card, "rotationX", {
          duration: 0.6,
          ease: "power3.out",
        });
        const setRotateY = gsap.quickTo(card, "rotationY", {
          duration: 0.6,
          ease: "power3.out",
        });
        const setX = gsap.quickTo(card, "x", {
          duration: 0.6,
          ease: "power3.out",
        });
        const setY = gsap.quickTo(card, "y", {
          duration: 0.6,
          ease: "power3.out",
        });

        const handlePointerMove = (event: PointerEvent) => {
          const rect = card.getBoundingClientRect();
          const ratioX = (event.clientX - rect.left) / rect.width - 0.5;
          const ratioY = (event.clientY - rect.top) / rect.height - 0.5;
          setRotateX(-ratioY * 7);
          setRotateY(ratioX * 9);
          setX(ratioX * 8);
          setY(ratioY * 8);
          card.style.setProperty("--glow-x", `${(ratioX + 0.5) * 100}%`);
          card.style.setProperty("--glow-y", `${(ratioY + 0.5) * 100}%`);
        };

        const handlePointerLeave = () => {
          setRotateX(0);
          setRotateY(0);
          setX(0);
          setY(0);
        };

        card.addEventListener("pointermove", handlePointerMove);
        card.addEventListener("pointerleave", handlePointerLeave);
        cleanups.push(() => {
          card.removeEventListener("pointermove", handlePointerMove);
          card.removeEventListener("pointerleave", handlePointerLeave);
        });
      });

      gsap.utils.toArray<HTMLElement>(".home-magnetic").forEach((element) => {
        const setX = gsap.quickTo(element, "x", {
          duration: 0.5,
          ease: "power3.out",
        });
        const setY = gsap.quickTo(element, "y", {
          duration: 0.5,
          ease: "power3.out",
        });

        const handlePointerMove = (event: PointerEvent) => {
          const rect = element.getBoundingClientRect();
          const ratioX = (event.clientX - rect.left) / rect.width - 0.5;
          const ratioY = (event.clientY - rect.top) / rect.height - 0.5;
          setX(ratioX * 14);
          setY(ratioY * 10);
        };

        const handlePointerLeave = () => {
          setX(0);
          setY(0);
        };

        element.addEventListener("pointermove", handlePointerMove);
        element.addEventListener("pointerleave", handlePointerLeave);
        cleanups.push(() => {
          element.removeEventListener("pointermove", handlePointerMove);
          element.removeEventListener("pointerleave", handlePointerLeave);
        });
      });
    }, root);

    const depthFill = root.querySelector<HTMLElement>("[data-depth-fill]");
    const depthValue = root.querySelector<HTMLElement>("[data-depth-value]");
    const depthTrigger = ScrollTrigger.create({
      start: 0,
      end: "max",
      onUpdate: (self) => {
        if (depthFill) {
          depthFill.style.transform = `scaleY(${Math.max(self.progress, 0.02)})`;
        }
        if (depthValue) {
          const metres = Math.round(120 + self.progress * 3760);
          depthValue.textContent = `${String(metres).padStart(4, "0")} m`;
        }
      },
    });

    return () => {
      cleanups.forEach((cleanup) => cleanup());
      depthTrigger.kill();
      context.revert();
    };
  }, []);

  return (
    <div className="home-page" ref={pageRef}>
      <UnderwaterScene />
      <div aria-hidden="true" className="home-atmosphere" />

      <HomeHeader isSignedIn={isSignedIn} />

      <div aria-hidden="true" className="home-depth-rail">
        <span className="home-depth-label">Depth</span>
        <span className="home-depth-track">
          <span className="home-depth-fill" data-depth-fill />
        </span>
        <span className="home-depth-value" data-depth-value>
          0120 m
        </span>
      </div>

      <main className="home-main">
        <section className="home-hero" id="platform">
          <div className="home-hero-inner">
            <p className="home-eyebrow">
              <span aria-hidden="true" className="home-status-dot" />
              Conversational data intelligence
            </p>

            <h1
              aria-label="Two agents. One source of truth."
              className="home-display home-hero-title"
            >
              {heroWords.map((word) => (
                <span aria-hidden="true" className="home-word-mask" key={word.text}>
                  <span
                    className={
                      word.accent ? "home-word home-word--accent" : "home-word"
                    }
                  >
                    {word.text}
                  </span>
                </span>
              ))}
            </h1>

            <p className="home-hero-copy">
              Data Analysis turns raw files into cleaned, validated dashboards and
              reports. Blog Generation writes from that same verified evidence.
            </p>

            <div className="home-hero-actions">
              <Link
                className="home-btn home-btn--primary home-magnetic home-focus"
                href={startHref}
              >
                Open the workspace
                <span aria-hidden="true" className="home-icon">
                  arrow_forward
                </span>
              </Link>
              <a
                className="home-btn home-btn--ghost home-magnetic home-focus"
                href="#preview"
              >
                See a live sample
                <span aria-hidden="true" className="home-icon">
                  play_circle
                </span>
              </a>
            </div>

            <dl className="home-hero-stats">
              {heroStats.map((stat) => (
                <div className="home-hero-stat" key={stat.label}>
                  <dt>{stat.label}</dt>
                  <dd className="home-display">
                    <span
                      data-counter={stat.value}
                      data-prefix={stat.prefix}
                      data-suffix={stat.suffix}
                    >
                      {formatCounter(stat.value, 0)}
                      {stat.suffix}
                    </span>
                  </dd>
                </div>
              ))}
            </dl>
          </div>

          <a className="home-scroll-cue home-focus" href="#agents">
            <span>Descend to the agents</span>
            <span aria-hidden="true" className="home-scroll-line" />
          </a>
        </section>

        <section
          aria-labelledby="agents-title"
          className="home-section home-agents"
          id="agents"
        >
          <div className="home-section-head" data-reveal>
            <p className="home-section-kicker">01 — Agents</p>
            <h2 className="home-display home-section-title" id="agents-title">
              Pick an agent to get started
            </h2>
            <p className="home-section-copy">
              Every agent runs on the same evidence-first pipeline: your data is
              cleaned, validated, and analyzed before anything is written.
            </p>
          </div>

          <div className="home-agent-grid" data-reveal-group>
            <Link
              aria-label="Open the Data Analysis workspace"
              className="home-agent-card home-agent-card--live home-tilt home-focus"
              href={startHref}
            >
              <span aria-hidden="true" className="home-agent-glow" />
              <span aria-hidden="true" className="home-agent-scan" />
              <span className="home-agent-top">
                <span aria-hidden="true" className="home-agent-emblem">
                  <AgentEmblem3D variant="analysis" />
                </span>
                <span className="home-agent-status home-agent-status--ready">
                  <span className="home-status-dot" />
                  Available
                </span>
              </span>
              <span className="home-agent-title-row">
                <span className="home-agent-title">Data Analysis</span>
                <span className="home-agent-index">01</span>
              </span>
              <span className="home-agent-description">
                Upload a spreadsheet, document, or export. Get cleaned data,
                verified KPIs, dashboards, and reports from one traceable source.
              </span>
              <span className="home-agent-features">
                {dataAnalysisFeatures.map((feature) => (
                  <span className="home-chip" key={feature}>
                    {feature}
                  </span>
                ))}
              </span>
              <span className="home-agent-footer">
                <span className="home-agent-cta">
                  Open workspace
                  <span aria-hidden="true" className="home-icon">
                    arrow_forward
                  </span>
                </span>
                <span className="home-agent-meta">CSV · XLSX · JSON · PDF</span>
              </span>
            </Link>

            <article className="home-agent-card home-agent-card--soon home-tilt">
              <span aria-hidden="true" className="home-agent-glow" />
              <span className="home-agent-top">
                <span aria-hidden="true" className="home-agent-emblem">
                  <AgentEmblem3D variant="blog" />
                </span>
                <span className="home-agent-status home-agent-status--soon">
                  Coming soon
                </span>
              </span>
              <span className="home-agent-title-row">
                <span className="home-agent-title">Blog Generation</span>
                <span className="home-agent-index">02</span>
              </span>
              <span className="home-agent-description">
                Turn verified analysis into long-form articles and posts, grounded
                in the same evidence as your dashboards — never invented numbers.
              </span>
              <span className="home-agent-features">
                {blogFeatures.map((feature) => (
                  <span className="home-chip" key={feature}>
                    {feature}
                  </span>
                ))}
              </span>
              <span className="home-agent-footer">
                <Link
                  className="home-agent-cta home-agent-cta--muted home-focus"
                  href="/signup?next=%2Fchat"
                >
                  Get early access
                  <span aria-hidden="true" className="home-icon">
                    hourglass_top
                  </span>
                </Link>
                <span className="home-agent-meta">In development</span>
              </span>
            </article>
          </div>
        </section>

        <section
          aria-labelledby="pipeline-title"
          className="home-section home-pipeline"
          id="pipeline"
        >
          <div className="home-section-head" data-reveal>
            <p className="home-section-kicker">02 — Method</p>
            <h2 className="home-display home-section-title" id="pipeline-title">
              One current carries every answer
            </h2>
            <p className="home-section-copy">
              The same pipeline feeds the dashboard, the report, and the writing.
              Nothing skips the evidence.
            </p>
          </div>

          <div className="home-pipeline-track">
            <span aria-hidden="true" className="home-pipeline-line" />
            <span aria-hidden="true" className="home-pipeline-progress" />

            {pipelineSteps.map((step, index) => (
              <article
                className="home-pipeline-step"
                key={step.title}
                style={{ ["--step-index" as string]: index }}
              >
                <span className="home-pipeline-node">
                  <span aria-hidden="true" className="home-icon">
                    {step.icon}
                  </span>
                </span>
                <span className="home-pipeline-number">0{index + 1}</span>
                <h3>{step.title}</h3>
                <p>{step.copy}</p>
                <span className="home-pipeline-tag">{step.tag}</span>
              </article>
            ))}
          </div>
        </section>

        <section
          aria-labelledby="sample-preview-title"
          className="home-section home-preview-section"
          id="preview"
        >
          <div className="home-section-head" data-reveal>
            <p className="home-section-kicker">03 — Live sample</p>
            <h2
              className="home-display home-section-title"
              id="sample-preview-title"
            >
              A dashboard with a paper trail
            </h2>
            <p className="home-section-copy">
              This is the shape of a verified run: cleaned rows, measured KPIs,
              and a chart you can trace back to the source file.
            </p>
          </div>

          <div className="home-preview-card home-tilt" data-reveal>
            <span aria-hidden="true" className="home-agent-glow" />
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

            <div className="home-kpis">
              <Kpi
                counter={128450}
                decimals={0}
                detail="vs last month"
                label="Total Revenue"
                prefix="$"
                badge="+14.2%"
              />
              <Kpi
                counter={14290}
                decimals={0}
                detail="0 null discrepancies"
                label="Cleaned Rows"
                badge="100% valid"
              />
              <Kpi
                counter={84.2}
                decimals={2}
                detail="Indexed across 8 territories"
                label="Average Order Value"
                prefix="$"
                comparison="+$3.40"
              />
            </div>

            <div className="home-visualization">
              <div className="home-visualization-header">
                <span className="home-visualization-title">
                  Revenue Progression
                </span>
                <div
                  aria-label="Chart view"
                  className="home-view-toggle-group"
                  role="group"
                >
                  {chartViews.map((view) => (
                    <button
                      aria-pressed={viewMode === view.id}
                      className={`home-view-toggle home-focus${
                        viewMode === view.id ? " is-active" : ""
                      }`}
                      key={view.id}
                      onClick={() => setViewMode(view.id)}
                      type="button"
                    >
                      <span aria-hidden="true" className="home-icon">
                        {view.icon}
                      </span>
                      <span>{view.label}</span>
                    </button>
                  ))}
                </div>
              </div>

              <p className="sr-only">
                Revenue by month: July $24,800; August $29,420; September
                $36,130; October $38,100.
              </p>

              {viewMode === "table" ? <RevenueTable /> : null}
              {viewMode === "line" ? <RevenueChart /> : null}

              <div
                aria-label="Interactive 3D bar chart of monthly revenue"
                className="home-chart-3d"
                data-active={viewMode === "bar3d" ? "true" : "false"}
              >
                <Chart3D />
                <span aria-hidden="true" className="home-chart-3d-hint">
                  <span className="home-icon">3d_rotation</span>
                  Drag to rotate
                </span>
              </div>
            </div>
          </div>
        </section>

        <section
          aria-labelledby="capabilities-title"
          className="home-section home-capabilities"
          id="capabilities"
        >
          <div className="home-section-head" data-reveal>
            <p className="home-section-kicker">04 — Capabilities</p>
            <h2
              className="home-display home-section-title"
              id="capabilities-title"
            >
              Everything the agents can do
            </h2>
            <p className="home-section-copy">
              The full workspace is designed around one rule: every output must be
              defensible from the upload that produced it.
            </p>
          </div>

          <div className="home-capability-grid" data-reveal-group>
            {capabilities.map((capability, index) => (
              <article
                className="home-capability home-tilt"
                key={capability.title}
              >
                <span className="home-capability-top">
                  <span aria-hidden="true" className="home-cap-3d">
                    <span className="home-cap-3d-glow" />
                    <span className="home-cap-3d-back" />
                    <span className="home-cap-3d-icon">
                      <span className="home-icon">{capability.icon}</span>
                    </span>
                  </span>
                  <span className="home-capability-index">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                </span>
                <h3>{capability.title}</h3>
                <p>{capability.copy}</p>
              </article>
            ))}
          </div>
        </section>

        <section
          aria-labelledby="method-title"
          className="home-section home-method"
          id="method"
        >
          <div className="home-method-panel" data-reveal>
            <div className="home-section-head home-section-head--compact">
              <p className="home-section-kicker">05 — Trust</p>
              <h2 className="home-display home-section-title" id="method-title">
                Built for decisions you can defend
              </h2>
            </div>
            <div className="home-method-grid">
              {methodPoints.map((point) => (
                <div className="home-method-point" key={point.title}>
                  <span aria-hidden="true" className="home-method-icon">
                    <span className="home-icon">verified</span>
                  </span>
                  <h3>{point.title}</h3>
                  <p>{point.copy}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section aria-labelledby="cta-title" className="home-section home-cta">
          <div className="home-cta-panel" data-reveal>
            <span aria-hidden="true" className="home-cta-glow" />
            <p className="home-section-kicker">Ready to dive in?</p>
            <h2 className="home-display home-cta-title" id="cta-title">
              Surface the answers hiding in your data.
            </h2>
            <p className="home-cta-copy">
              Upload a file, ask a question, and let the analysis agent build the
              evidence. Your first dashboard is a few minutes away.
            </p>
            <div className="home-hero-actions home-cta-actions">
              <Link
                className="home-btn home-btn--primary home-magnetic home-focus"
                href={startHref}
              >
                {isSignedIn ? "Continue analysis" : "Start free"}
                <span aria-hidden="true" className="home-icon">
                  arrow_forward
                </span>
              </Link>
              <a
                className="home-btn home-btn--ghost home-magnetic home-focus"
                href="#agents"
              >
                Explore the agents
                <span aria-hidden="true" className="home-icon">
                  explore
                </span>
              </a>
            </div>
          </div>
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
        <Link className="home-wordmark home-display home-focus" href="#platform">
          <span aria-hidden="true" className="home-wordmark-mark">
            <span className="home-icon">water</span>
          </span>
          InsightFlow AI
        </Link>

        <nav aria-label="Main navigation" className="home-nav">
          <a aria-current="page" className="home-nav-link" href="#platform">
            Platform
          </a>
          <a className="home-nav-link" href="#agents">
            Agents
          </a>
          <a className="home-nav-link" href="#pipeline">
            Method
          </a>
          <a className="home-nav-link" href="#capabilities">
            Capabilities
          </a>
        </nav>

        <div className="home-header-actions">
          {isSignedIn ? null : (
            <Link className="home-sign-in-link" href="/login?next=%2Fchat">
              Sign in
            </Link>
          )}
          <Link
            className="home-btn home-btn--small home-btn--primary home-magnetic home-focus"
            href={isSignedIn ? "/chat" : "/signup?next=%2Fchat"}
          >
            {isSignedIn ? "Workspace" : "Get started"}
          </Link>
          <div className="home-profile" ref={profileRef}>
            <button
              aria-expanded={isProfileOpen}
              aria-label={isSignedIn ? "Open account menu" : "Account menu"}
              className="home-user-mark home-profile-button home-focus"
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
  const metadata = session?.user.user_metadata as
    | Record<string, unknown>
    | undefined;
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
  counter,
  decimals,
  detail,
  label,
  prefix = "",
}: {
  badge?: string;
  comparison?: string;
  counter: number;
  decimals: number;
  detail: string;
  label: string;
  prefix?: string;
}) {
  return (
    <div className="home-kpi">
      <div className="home-kpi-label">{label}</div>
      <div className="home-kpi-value-row">
        <span className="home-kpi-value home-display">
          <span
            data-counter={counter}
            data-decimals={decimals}
            data-prefix={prefix}
          >
            {prefix}
            {formatCounter(counter, decimals)}
          </span>
        </span>
        {badge ? <span className="home-kpi-badge">{badge}</span> : null}
        {comparison ? (
          <span className="home-kpi-comparison">{comparison}</span>
        ) : null}
      </div>
      <div className="home-kpi-detail">{detail}</div>
    </div>
  );
}

function RevenueChart() {
  return (
    <div
      aria-label="Sample revenue progression chart"
      className="home-chart-wrap"
      role="img"
    >
      <svg
        aria-hidden="true"
        className="home-chart"
        preserveAspectRatio="none"
        viewBox="0 0 800 200"
      >
        <defs>
          <linearGradient id="homeRevenueArea" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="#7dd3fc" stopOpacity="0.32" />
            <stop offset="100%" stopColor="#38bdf8" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="homeRevenueStroke" x1="0" x2="1" y1="0" y2="0">
            <stop offset="0%" stopColor="#38bdf8" />
            <stop offset="100%" stopColor="#bae6fd" />
          </linearGradient>
          <filter id="homeRevenueGlow" height="160%" width="160%" x="-30%" y="-30%">
            <feGaussianBlur result="blur" stdDeviation="4" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>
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
        <path
          className="home-chart-area"
          d="M40,150 L260,110 L500,65 L740,28 L740,185 L40,185 Z"
        />
        <path
          className="home-chart-line"
          d="M40,150 L260,110 L500,65 L740,28"
          filter="url(#homeRevenueGlow)"
          pathLength={1}
        />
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
  const revenueRows = [
    ["July", "$24,800", "3,120", "18.4%"],
    ["August", "$29,420", "3,490", "19.8%"],
    ["September", "$36,130", "3,810", "21.2%"],
    ["October", "$38,100", "3,870", "22.6%"],
  ] as const;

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
