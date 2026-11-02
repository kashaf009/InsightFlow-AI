"use client";

import { Suspense } from "react";

import { AnalysesRoute } from "@/features/analyses/AnalysesRoute";

export default function AnalysesPage() {
  return (
    <Suspense fallback={<AnalysesRouteFallback />}>
      <AnalysesRoute />
    </Suspense>
  );
}

function AnalysesRouteFallback() {
  return (
    <main
      aria-busy="true"
      aria-label="Loading analysis"
      className="min-h-screen bg-[#faf9f3]"
    >
      <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-5 py-8 sm:px-6 lg:px-8 lg:py-10">
        <div className="h-6 w-40 animate-pulse rounded bg-[#e3e3dd]" />
        <div className="h-56 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
        <div className="h-40 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
      </div>
    </main>
  );
}
