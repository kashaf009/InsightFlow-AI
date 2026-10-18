"use client";

import { FormEvent, useEffect, useState } from "react";
import type { Session, SupabaseClient } from "@supabase/supabase-js";

import { ProjectsWorkspace } from "@/features/projects/ProjectsWorkspace";
import { getSupabaseClient } from "@/lib/supabase/client";

type AuthStatus = "loading" | "signed-out" | "signed-in" | "unconfigured";

export default function Home() {
  const [supabase] = useState<SupabaseClient | null>(() => getSupabaseClient());
  const [authStatus, setAuthStatus] = useState<AuthStatus>("loading");
  const [session, setSession] = useState<Session | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authMessage, setAuthMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!supabase) {
      setAuthStatus("unconfigured");
      return;
    }

    let isMounted = true;
    void supabase.auth.getSession().then(({ data, error }) => {
      if (!isMounted) return;
      if (error) {
        setAuthMessage(error.message);
        setAuthStatus("signed-out");
        return;
      }
      setSession(data.session);
      setAuthStatus(data.session ? "signed-in" : "signed-out");
    });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
      setAuthStatus(nextSession ? "signed-in" : "signed-out");
      if (nextSession) setAuthMessage(null);
    });

    return () => {
      isMounted = false;
      subscription.unsubscribe();
    };
  }, [supabase]);

  async function handleSignIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) return;

    setIsSubmitting(true);
    setAuthMessage(null);
    const { error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    });
    if (error) {
      setAuthMessage(error.message);
      setIsSubmitting(false);
      return;
    }
    setPassword("");
    setIsSubmitting(false);
  }

  async function handleSignOut() {
    if (!supabase) return;
    await supabase.auth.signOut();
    setSession(null);
    setAuthStatus("signed-out");
  }

  if (authStatus === "loading") {
    return <StatusShell label="Checking your session…" />;
  }

  if (authStatus === "unconfigured") {
    return (
      <StatusShell
        label="Supabase is not configured. Add NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY to frontend/.env.local, then restart the frontend."
        title="Connect your workspace"
      />
    );
  }

  if (authStatus === "signed-out" || !session) {
    return (
      <main className="min-h-screen bg-paper px-6 py-10 text-ink sm:px-10 lg:px-12">
        <div className="mx-auto flex min-h-[80vh] w-full max-w-6xl flex-col justify-between gap-16">
          <header className="flex items-center gap-3 text-sm font-bold tracking-tight">
            <span
              aria-hidden="true"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-ink text-mint"
            >
              IF
            </span>
            <span>InsightFlow AI</span>
          </header>
          <section className="grid items-center gap-12 lg:grid-cols-[1fr_0.8fr]">
            <div>
              <p className="eyebrow text-xs font-bold uppercase text-moss">
                Private workspace
              </p>
              <h1 className="mt-6 max-w-2xl font-display text-6xl leading-[0.95] tracking-[-0.05em] sm:text-7xl">
                Make the next decision clear.
              </h1>
              <p className="mt-7 max-w-xl text-lg leading-8 text-ink/65">
                Sign in to manage projects, keep analysis traceable, and connect each
                future dashboard to evidence you can inspect.
              </p>
            </div>
            <form
              className="rounded-[2rem] bg-ink p-6 text-paper shadow-soft sm:p-8"
              onSubmit={handleSignIn}
            >
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-mint">
                Sign in
              </p>
              <h2 className="mt-5 font-display text-3xl tracking-[-0.03em]">
                Welcome back.
              </h2>
              <label className="mt-8 block text-sm font-semibold" htmlFor="email">
                Email
              </label>
              <input
                autoComplete="email"
                className="mt-2 w-full rounded-2xl border border-paper/20 bg-paper/10 px-4 py-3 text-paper outline-none placeholder:text-paper/40 focus:border-mint focus:ring-2 focus:ring-mint/30"
                id="email"
                onChange={(event) => setEmail(event.target.value)}
                required
                type="email"
                value={email}
              />
              <label className="mt-5 block text-sm font-semibold" htmlFor="password">
                Password
              </label>
              <input
                autoComplete="current-password"
                className="mt-2 w-full rounded-2xl border border-paper/20 bg-paper/10 px-4 py-3 text-paper outline-none placeholder:text-paper/40 focus:border-mint focus:ring-2 focus:ring-mint/30"
                id="password"
                onChange={(event) => setPassword(event.target.value)}
                required
                type="password"
                value={password}
              />
              <button
                className="mt-6 w-full rounded-full bg-mint px-5 py-3 text-sm font-bold text-ink transition hover:bg-paper disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-mint focus:ring-offset-4 focus:ring-offset-ink"
                disabled={isSubmitting}
                type="submit"
              >
                {isSubmitting ? "Signing in…" : "Sign in"}
              </button>
              {authMessage ? (
                <p className="mt-4 text-sm leading-6 text-coral" role="alert">
                  {authMessage}
                </p>
              ) : null}
              <p className="mt-5 text-xs leading-5 text-paper/50">
                Accounts are managed through Supabase Auth. This browser only receives the
                public project URL and anon key.
              </p>
            </form>
          </section>
          <footer className="border-t border-ink/10 pt-6 text-sm text-ink/50">
            Phase 1.4 · Authentication and project workspace
          </footer>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-paper text-ink">
      <header className="mx-auto flex w-full max-w-7xl items-center justify-between px-6 py-6 sm:px-10 lg:px-12">
        <div className="flex items-center gap-3 text-sm font-bold tracking-tight">
          <span
            aria-hidden="true"
            className="flex h-9 w-9 items-center justify-center rounded-full bg-ink text-mint"
          >
            IF
          </span>
          <span>InsightFlow AI</span>
        </div>
        <span className="rounded-full border border-moss/30 bg-mint/50 px-3 py-1 text-xs font-bold uppercase tracking-[0.14em] text-moss">
          Authenticated
        </span>
      </header>
      <ProjectsWorkspace
        accessToken={session.access_token}
        email={session.user.email}
        onSessionExpired={() => void handleSignOut()}
      />
    </main>
  );
}

function StatusShell({
  label,
  title = "Loading workspace",
}: {
  label: string;
  title?: string;
}) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-paper px-6 text-ink">
      <section className="w-full max-w-lg rounded-[2rem] border border-ink/10 bg-white/60 p-8 shadow-soft">
        <div className="flex items-center gap-3 text-sm font-bold">
          <span
            aria-hidden="true"
            className="flex h-9 w-9 items-center justify-center rounded-full bg-ink text-mint"
          >
            IF
          </span>
          <span>InsightFlow AI</span>
        </div>
        <h1 className="mt-10 font-display text-4xl tracking-[-0.04em]">{title}</h1>
        <p className="mt-4 text-sm leading-6 text-ink/65">{label}</p>
      </section>
    </main>
  );
}
