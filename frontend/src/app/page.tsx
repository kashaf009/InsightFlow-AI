import { healthContract } from "@/lib/health-contract";

export default function Home() {
  return (
    <div className="min-h-screen overflow-hidden bg-paper text-ink">
      <header className="mx-auto flex w-full max-w-7xl items-center justify-between px-6 py-6 sm:px-10 lg:px-12">
        <a
          className="flex items-center gap-3 rounded-full text-sm font-bold tracking-tight focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-4 focus:ring-offset-paper"
          href="#main-content"
        >
          <span
            aria-hidden="true"
            className="flex h-9 w-9 items-center justify-center rounded-full bg-ink text-sm text-mint"
          >
            IF
          </span>
          <span>InsightFlow AI</span>
        </a>
        <a
          className="rounded-full border border-ink/15 px-4 py-2 text-sm font-semibold transition hover:border-ink/40 focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-4 focus:ring-offset-paper"
          href="#health-contract"
        >
          System status
        </a>
      </header>

      <main id="main-content">
        <section className="relative mx-auto grid w-full max-w-7xl gap-14 px-6 pb-24 pt-14 sm:px-10 sm:pt-20 lg:grid-cols-[1.2fr_0.8fr] lg:gap-20 lg:px-12 lg:pb-32 lg:pt-24">
          <div className="relative z-10 max-w-3xl">
            <p className="eyebrow mb-7 text-xs font-bold uppercase text-moss">
              Business intelligence, with evidence
            </p>
            <h1 className="max-w-3xl font-display text-6xl leading-[0.98] tracking-[-0.045em] sm:text-7xl lg:text-8xl">
              Make the next decision <span className="text-moss">clear.</span>
            </h1>
            <p className="mt-8 max-w-xl text-lg leading-8 text-ink/70 sm:text-xl">
              InsightFlow AI is being built to turn messy business data into traceable
              answers, useful dashboards, and decisions you can explain.
            </p>
            <div className="mt-10 flex flex-wrap items-center gap-4">
              <a
                className="rounded-full bg-ink px-6 py-3 text-sm font-bold text-paper transition hover:bg-moss focus:outline-none focus:ring-2 focus:ring-moss focus:ring-offset-4 focus:ring-offset-paper"
                href="#health-contract"
              >
                Explore the foundation
              </a>
              <span className="text-sm text-ink/55">Phase 0.2 · Frontend skeleton</span>
            </div>
          </div>

          <div className="grid-texture relative flex min-h-[360px] items-end overflow-hidden rounded-[2rem] bg-mint p-6 sm:p-8 lg:min-h-[440px]">
            <div
              aria-hidden="true"
              className="absolute -right-16 -top-20 h-64 w-64 rounded-full border-[32px] border-paper/70"
            />
            <div
              aria-hidden="true"
              className="absolute right-16 top-20 h-28 w-28 rounded-full bg-moss/80 blur-[1px]"
            />
            <div className="relative w-full rounded-3xl border border-ink/10 bg-paper/90 p-5 shadow-soft backdrop-blur sm:p-6">
              <div className="mb-8 flex items-center justify-between border-b border-ink/10 pb-4">
                <span className="text-xs font-bold uppercase tracking-[0.16em] text-ink/55">
                  Signal / 01
                </span>
                <span className="flex items-center gap-2 text-xs font-semibold text-moss">
                  <span className="h-2 w-2 rounded-full bg-moss" />
                  Foundation online
                </span>
              </div>
              <p className="max-w-xs font-display text-3xl leading-tight tracking-[-0.03em]">
                Every number should have a source.
              </p>
              <div className="mt-8 flex items-end gap-2" aria-hidden="true">
                <span className="h-8 w-1/5 rounded-t bg-moss/25" />
                <span className="h-14 w-1/5 rounded-t bg-moss/40" />
                <span className="h-11 w-1/5 rounded-t bg-moss/55" />
                <span className="h-20 w-1/5 rounded-t bg-moss/75" />
                <span className="h-28 w-1/5 rounded-t bg-moss" />
              </div>
            </div>
          </div>
        </section>

        <section
          aria-labelledby="health-contract-heading"
          className="border-y border-ink/10 bg-white/45"
          id="health-contract"
        >
          <div className="mx-auto grid w-full max-w-7xl gap-12 px-6 py-20 sm:px-10 lg:grid-cols-[0.8fr_1.2fr] lg:gap-24 lg:px-12 lg:py-24">
            <div>
              <p className="eyebrow mb-5 text-xs font-bold uppercase text-moss">
                Contract 01
              </p>
              <h2
                className="max-w-md font-display text-4xl leading-tight tracking-[-0.035em] sm:text-5xl"
                id="health-contract-heading"
              >
                A small, honest beginning.
              </h2>
              <p className="mt-6 max-w-md leading-7 text-ink/65">
                The backend health check is public and does not require credentials. It
                confirms that the API is available before authenticated workflows arrive
                in a later phase.
              </p>
            </div>

            <div className="rounded-[1.75rem] bg-ink p-6 text-paper shadow-soft sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-paper/15 pb-5">
                <code className="text-sm font-semibold text-mint">
                  {healthContract.method} {healthContract.path}
                </code>
                <span className="rounded-full border border-mint/30 px-3 py-1 text-xs font-bold uppercase tracking-[0.14em] text-mint">
                  {healthContract.access}
                </span>
              </div>
              <pre
                className="mt-7 overflow-x-auto text-sm leading-7 text-paper/80"
                tabIndex={0}
              >
                <code>{JSON.stringify(healthContract.response, null, 2)}</code>
              </pre>
              <dl className="mt-8 grid gap-5 border-t border-paper/15 pt-6 sm:grid-cols-2">
                <div>
                  <dt className="text-xs font-bold uppercase tracking-[0.14em] text-paper/45">
                    Availability
                  </dt>
                  <dd className="mt-2 text-sm text-paper/80">HTTP 200 when available</dd>
                </div>
                <div>
                  <dt className="text-xs font-bold uppercase tracking-[0.14em] text-paper/45">
                    Authentication
                  </dt>
                  <dd className="mt-2 text-sm text-paper/80">Not required for health</dd>
                </div>
              </dl>
            </div>
          </div>
        </section>

        <section className="mx-auto w-full max-w-7xl px-6 py-20 sm:px-10 lg:px-12 lg:py-24">
          <div className="flex flex-col justify-between gap-8 border-b border-ink/10 pb-10 sm:flex-row sm:items-end">
            <div>
              <p className="eyebrow mb-5 text-xs font-bold uppercase text-moss">
                Scope, clearly marked
              </p>
              <h2 className="max-w-2xl font-display text-4xl leading-tight tracking-[-0.035em] sm:text-5xl">
                Built in layers. Measured at every step.
              </h2>
            </div>
            <p className="max-w-sm text-sm leading-6 text-ink/60">
              Authentication, data upload, analytics, and agent workflows are not enabled
              in this foundation build yet.
            </p>
          </div>
          <div className="grid gap-6 pt-8 sm:grid-cols-3">
            <article className="rounded-3xl border border-ink/10 bg-white/55 p-6">
              <p className="text-sm font-bold text-moss">01</p>
              <h3 className="mt-12 text-lg font-bold">Reliable foundations</h3>
              <p className="mt-3 text-sm leading-6 text-ink/60">
                A typed, accessible interface with a documented service boundary.
              </p>
            </article>
            <article className="rounded-3xl border border-ink/10 bg-white/55 p-6">
              <p className="text-sm font-bold text-moss">02</p>
              <h3 className="mt-12 text-lg font-bold">Deterministic analysis</h3>
              <p className="mt-3 text-sm leading-6 text-ink/60">
                Business metrics will come from tested tools, not invented answers.
              </p>
            </article>
            <article className="rounded-3xl border border-ink/10 bg-white/55 p-6">
              <p className="text-sm font-bold text-moss">03</p>
              <h3 className="mt-12 text-lg font-bold">Evidence you can follow</h3>
              <p className="mt-3 text-sm leading-6 text-ink/60">
                Results will keep their assumptions, limitations, and source in view.
              </p>
            </article>
          </div>
        </section>
      </main>

      <footer className="mx-auto flex w-full max-w-7xl flex-col gap-3 border-t border-ink/10 px-6 py-8 text-sm text-ink/55 sm:flex-row sm:items-center sm:justify-between sm:px-10 lg:px-12">
        <span>InsightFlow AI · Foundation build</span>
        <span>Public health contract documented above</span>
      </footer>
    </div>
  );
}
