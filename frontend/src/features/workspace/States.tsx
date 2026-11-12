"use client";

import React from "react";

import { ApiError } from "@/lib/api/client";

export type RequestFailure = {
  code?: string;
  message: string;
  nextStep: string;
  requestId?: string;
};

export function isSessionError(error: unknown): boolean {
  return (
    error instanceof ApiError && (error.status === 401 || error.code === "AUTH_REQUIRED")
  );
}

export function toRequestFailure(error: unknown): RequestFailure {
  if (error instanceof ApiError) {
    return {
      code: error.code,
      message: error.message,
      nextStep: error.nextStep,
      requestId: error.requestId,
    };
  }
  return {
    message: "We could not complete this request.",
    nextStep: "Check your connection and try again.",
  };
}

export function ErrorState({
  failure,
  onRetry,
  title = "Unable to load this view",
}: {
  failure: RequestFailure;
  onRetry: () => void;
  title?: string;
}) {
  return (
    <section
      aria-live="assertive"
      className="rounded-xl border border-[#3a1620] bg-[#071733]/85 p-6 shadow-[0_1px_3px_rgba(0,8,14,0.35)] sm:p-8"
      role="alert"
    >
      <div className="flex items-start gap-4">
        <span className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[#3a1620]/70 text-[#fca5a5]">
          <span aria-hidden="true" className="ws-icon text-[24px]">
            error_outline
          </span>
        </span>
        <div className="min-w-0">
          <p className="inline-flex rounded bg-[#3a1620]/60 px-2 py-1 text-[12px] font-medium text-[#fca5a5]">
            {title}
          </p>
          <h2 className="mt-2 font-display text-[22px] leading-7 text-[#eef7ff]">
            {failure.message}
          </h2>
          <p className="mt-2 text-[14px] leading-6 text-[#b6c9e2]">{failure.nextStep}</p>
        </div>
      </div>
      {failure.requestId ? (
        <div className="mt-6 rounded-lg border border-[#1b3d6b] bg-[#0a1e3e] p-4">
          <span className="block text-[12px] text-[#7f9ab9]">Trace reference</span>
          <code className="mt-1 block select-all font-mono text-[12px] text-[#b6c9e2]">
            Request ID: {failure.requestId}
          </code>
        </div>
      ) : null}
      <div className="mt-6 flex justify-end border-t border-[#1b3d6b] pt-5">
        <button
          className="ws-btn3d ws-btn3d--primary inline-flex items-center gap-2 rounded-lg bg-[#38bdf8] px-5 py-2.5 text-[14px] font-semibold text-[#03202a] transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
          onClick={onRetry}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[18px]">
            refresh
          </span>
          Try again
        </button>
      </div>
    </section>
  );
}

export function EmptyState({
  message,
  title,
  icon = "inbox",
}: {
  message: string;
  title: string;
  icon?: string;
}) {
  return (
    <section className="flex flex-col items-center rounded-xl border border-dashed border-[#2a5486] bg-[#071733]/85 px-6 py-16 text-center">
      <span
        aria-hidden="true"
        className="mb-4 inline-flex h-14 w-14 items-center justify-center rounded-full bg-[#0f3a63]/60 text-[#7dd3fc]"
      >
        <span className="ws-icon text-[28px]">{icon}</span>
      </span>
      <h2 className="font-display text-[24px] leading-8 text-[#eef7ff]">{title}</h2>
      <p className="mt-2 max-w-md text-[14px] leading-6 text-[#b6c9e2]">{message}</p>
    </section>
  );
}

export function SkeletonBlock({ className }: { className: string }) {
  return (
    <div
      aria-hidden="true"
      className={`animate-pulse rounded-xl border border-[#1b3d6b] bg-[#071733]/80 ${className}`}
    />
  );
}

export function StatusChip({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: "neutral" | "positive" | "warning" | "muted";
}) {
  const tones = {
    neutral: "border border-[#1b3d6b] bg-[#0a1e3e] text-[#b6c9e2]",
    positive: "bg-[#0f3a63] text-[#7dd3fc]",
    warning: "border border-[#5a2830] bg-[#2a1119] text-[#fca5a5]",
    muted: "bg-[#12305c] text-[#7f9ab9]",
  };
  return (
    <span
      className={`inline-flex items-center rounded px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}
    >
      {children}
    </span>
  );
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

export function formatPercent(value: number): string {
  return `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value)}%`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "date unavailable";
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatPreviewValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return "[unavailable]";
    }
  }
  return String(value);
}
