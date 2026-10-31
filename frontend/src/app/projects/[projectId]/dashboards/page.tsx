"use client";

import { Suspense } from "react";

import { DashboardRoute } from "@/features/dashboards/DashboardRoute";

export default function DashboardsRoute() {
  return (
    <Suspense fallback={<DashboardRouteFallback />}>
      <DashboardRoute />
    </Suspense>
  );
}

function DashboardRouteFallback() {
  return (
    <main
      className="min-h-screen bg-[#faf9f3]"
      aria-busy="true"
      aria-label="Loading dashboards"
    >
      <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-5 py-8 sm:px-6 lg:px-8 lg:py-10">
        <div className="h-6 w-40 animate-pulse rounded bg-[#e3e3dd]" />
        <div className="h-28 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3">
          <div className="h-52 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
          <div className="h-52 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
          <div className="h-52 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
        </div>
      </div>
    </main>
  );
}
