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
      className="rounded-xl border border-[#ffdad6] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8"
      role="alert"
    >
      <div className="flex items-start gap-4">
        <span className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[#ffdad6]/70 text-[#932a22]">
          <span aria-hidden="true" className="home-icon text-[24px]">
            error_outline
          </span>
        </span>
        <div className="min-w-0">
          <p className="inline-flex rounded bg-[#ffdad6]/60 px-2 py-1 text-[12px] font-medium text-[#932a22]">
            {title}
          </p>
          <h2 className="mt-2 font-display text-[22px] leading-7 text-[#1b1c19]">
            {failure.message}
          </h2>
          <p className="mt-2 text-[14px] leading-6 text-[#414943]">{failure.nextStep}</p>
        </div>
      </div>
      {failure.requestId ? (
        <div className="mt-6 rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] p-4">
          <span className="block text-[12px] text-[#717973]">Trace reference</span>
          <code className="mt-1 block select-all font-mono text-[12px] text-[#414943]">
            Request ID: {failure.requestId}
          </code>
        </div>
      ) : null}
      <div className="mt-6 flex justify-end border-t border-[#e3e3dd] pt-5">
        <button
          className="inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
          onClick={onRetry}
          type="button"
        >
          <span aria-hidden="true" className="home-icon text-[18px]">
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
    <section className="flex flex-col items-center rounded-xl border border-dashed border-[#c1c8c1] bg-white/60 px-6 py-16 text-center">
      <span
        aria-hidden="true"
        className="mb-4 inline-flex h-14 w-14 items-center justify-center rounded-full bg-[#d2e8d8]/60 text-[#2f5844]"
      >
        <span className="home-icon text-[28px]">{icon}</span>
      </span>
      <h2 className="font-display text-[24px] leading-8 text-[#1b1c19]">{title}</h2>
      <p className="mt-2 max-w-md text-[14px] leading-6 text-[#414943]">{message}</p>
    </section>
  );
}

export function SkeletonBlock({ className }: { className: string }) {
  return (
    <div
      aria-hidden="true"
      className={`animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70 ${className}`}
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
    neutral: "border border-[#e3e3dd] bg-[#f5f4ee] text-[#414943]",
    positive: "bg-[#d2e8d8] text-[#2f5844]",
    warning: "border border-[#fadcd9] bg-[#fdf0ee] text-[#932a22]",
    muted: "bg-[#e9e8e2] text-[#717973]",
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
