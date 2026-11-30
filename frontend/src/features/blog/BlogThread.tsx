"use client";

import React from "react";

import type { BlogMessage, BlogTaskSnapshot, BlogThought } from "@/lib/api/blog";

import {
  blogTaskStatusLabel,
  latestBlogThought,
  liveBlogTimeline,
  safeHttpUrl,
  thoughtPhase,
} from "./blog-model";

function timelineIcon(thought: BlogThought): string {
  const phase = thoughtPhase(thought);
  if (phase === "search_query") return "search";
  if (phase === "source_found") return "link";
  if (phase === "search_result") return "travel_explore";
  return "chevron_right";
}

function TimelineLine({
  thought,
  isLatest = false,
}: {
  thought: BlogThought;
  isLatest?: boolean;
}) {
  const url = safeHttpUrl(thought.metadata_json.url);
  return (
    <li
      className={`flex items-start gap-2 text-[11.5px] leading-relaxed ${
        isLatest ? "text-blog-foam" : "text-blog-mist"
      }`}
    >
      <span
        aria-hidden="true"
        className="ws-icon mt-px shrink-0 text-[14px] text-blog-glow"
      >
        {timelineIcon(thought)}
      </span>
      <span className="min-w-0 flex-1 break-words">
        {url ? (
          <a
            className="underline decoration-blog-glow/40 underline-offset-2 hover:text-blog-foam"
            href={url}
            rel="noreferrer"
            target="_blank"
          >
            {thought.content}
          </a>
        ) : (
          thought.content
        )}
      </span>
    </li>
  );
}

export function BlogThread({
  messages,
  task,
  thoughts = [],
  isGenerating,
  isQueued = false,
  hasDocument,
  onPreview,
  onPause,
  onResume,
  isPausing = false,
  isResuming = false,
}: {
  messages: BlogMessage[];
  task: BlogTaskSnapshot | null;
  thoughts?: BlogThought[];
  isGenerating: boolean;
  isQueued?: boolean;
  hasDocument: boolean;
  onPreview?: () => void;
  onPause?: () => void;
  onResume?: () => void;
  isPausing?: boolean;
  isResuming?: boolean;
}) {
  const latestThought = latestBlogThought(thoughts, task?.id);
  const timeline = liveBlogTimeline(thoughts, task?.id);
  const progress = Math.max(0, Math.min(100, task?.progress_percent ?? 0));
  const statusLabel = isQueued ? "Queued" : blogTaskStatusLabel(task?.status);
  const stepLabel = isQueued ? "Queued" : (task?.current_step ?? "Not started");
  const eta =
    task?.estimate_range_label?.trim() ||
    (task?.estimated_remaining_seconds
      ? `About ${task.estimated_remaining_seconds}s left`
      : "");

  return (
    <div className="ws-blog-thread flex w-full flex-col gap-[18px] px-4 py-6 lg:px-8">
      {messages.map((message) =>
        message.role === "user" ? (
          <div className="flex justify-end" key={message.id}>
            <div
              className="ws-blog-bubble ws-blog-bubble--user !rounded-2xl !border-blog-aqua/35 !bg-gradient-to-br !from-[#135485]/90 !to-[#0d3760]/90 !px-4 !py-3.5 !text-sm !leading-relaxed !text-[#f4faff] !shadow-[0_12px_32px_rgba(2,10,26,0.26)]"
              data-blog-reveal
            >
              {message.content}
            </div>
          </div>
        ) : (
          <div className="flex justify-start" key={message.id}>
            <div
              className="ws-blog-bubble ws-blog-bubble--assistant !rounded-2xl !border-blog-glow/15 !bg-gradient-to-br !from-[#0b2244]/95 !to-blog-deep/95 !px-4 !py-3.5 !text-sm !leading-relaxed !text-[#c7d8ec]"
              data-blog-reveal
            >
              <span
                aria-hidden="true"
                className="ws-icon mr-2 text-[16px] text-blog-glow"
              >
                auto_stories
              </span>
              {message.content}
            </div>
          </div>
        ),
      )}

      {isGenerating ? (
        <div
          aria-live="polite"
          className="ws-blog-live-status !rounded-2xl !border-blog-glow/20 !bg-gradient-to-br !from-[#0d2d54]/80 !to-blog-deep/85 !p-4 !shadow-[0_16px_40px_rgba(2,10,26,0.3)]"
          data-blog-reveal
          role="status"
        >
          <span
            aria-hidden="true"
            className="ws-blog-spinner !border-blog-glow/25 !border-t-blog-glow"
          />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <p className="text-sm font-semibold text-blog-foam">{statusLabel}</p>
              {eta ? (
                <span className="rounded-full border border-blog-glow/20 bg-blog-glow/10 px-2 py-0.5 text-[11px] font-medium text-blog-glow">
                  {eta}
                </span>
              ) : null}
            </div>
            <p className="mt-0.5 text-xs text-blog-mist">
              {stepLabel}
              {task && !isQueued ? ` · ${progress}%` : ""}
            </p>
            <div
              aria-label="Generation progress"
              aria-valuemax={100}
              aria-valuemin={0}
              aria-valuenow={progress}
              className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/10"
              role="progressbar"
            >
              <div
                className="h-full rounded-full bg-gradient-to-r from-blog-aqua to-blog-glow transition-[width] duration-500 ease-out"
                style={{ width: `${progress}%` }}
              />
            </div>
            {timeline.length > 0 ? (
              <ul
                aria-live="polite"
                className="mt-2.5 space-y-1.5 border-t border-blog-glow/10 pt-2.5"
              >
                {timeline.map((thought) => (
                  <TimelineLine
                    isLatest={thought.id === latestThought?.id}
                    key={thought.id}
                    thought={thought}
                  />
                ))}
              </ul>
            ) : null}
          </div>
          {onPause ? (
            <button
              aria-label="Pause generation"
              className="ws-btn3d ws-btn3d--ghost inline-flex shrink-0 items-center gap-2 !rounded-xl !border-red-300/25 !px-3 !py-2 text-[12.5px] font-semibold text-red-200 disabled:opacity-60"
              disabled={isPausing}
              onClick={onPause}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[16px] leading-none">
                pause
              </span>
              {isPausing ? "Pausing" : "Pause"}
            </button>
          ) : null}
        </div>
      ) : null}

      {!isGenerating && task?.status === "completed" ? (
        <div
          className="ws-blog-complete !rounded-2xl !border-blog-glow/20 !bg-gradient-to-br !from-[#0d2d54]/80 !to-blog-deep/85 !p-4 !shadow-[0_16px_40px_rgba(2,10,26,0.3)]"
          data-blog-reveal
        >
          <span aria-hidden="true" className="ws-icon text-[20px] text-blog-glow">
            check_circle
          </span>
          <div className="flex-1">
            <p className="text-sm font-semibold text-blog-foam">Article ready</p>
            <p className="mt-0.5 text-xs text-blog-mist">
              The draft is complete. Open the preview to read it and export a PDF.
            </p>
          </div>
          {hasDocument && onPreview ? (
            <button
              className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3.5 !py-2 text-[12.5px] font-semibold"
              data-blog-magnetic
              onClick={onPreview}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[16px]">
                visibility
              </span>
              Preview
            </button>
          ) : null}
        </div>
      ) : null}

      {!isGenerating && task?.status === "failed" ? (
        <div
          className="ws-blog-complete !rounded-2xl !border-red-300/20 !bg-gradient-to-br !from-[#3b1220]/80 !to-blog-deep/85 !p-4 !shadow-[0_16px_40px_rgba(2,10,26,0.3)]"
          data-blog-reveal
          role="alert"
        >
          <span aria-hidden="true" className="ws-icon text-[20px] text-red-300">
            error
          </span>
          <div className="flex-1">
            <p className="text-sm font-semibold text-blog-foam">Generation stopped</p>
            <p className="mt-0.5 text-xs text-blog-mist">
              You can refine the brief and try again. Previous drafts stay available.
            </p>
          </div>
        </div>
      ) : null}

      {!isGenerating && task?.status === "paused" ? (
        <div
          className="ws-blog-complete !rounded-2xl !border-blog-glow/20 !bg-gradient-to-br !from-[#0d2d54]/80 !to-blog-deep/85 !p-4 !shadow-[0_16px_40px_rgba(2,10,26,0.3)]"
          data-blog-reveal
          role="status"
        >
          <span aria-hidden="true" className="ws-icon text-[20px] text-blog-glow">
            pause_circle
          </span>
          <div className="flex-1">
            <p className="text-sm font-semibold text-blog-foam">Paused by you</p>
            <p className="mt-0.5 text-xs text-blog-mist">
              Your draft, sources, images, and checkpoint are saved. Resume to continue
              from here.
            </p>
          </div>
          {hasDocument && onPreview ? (
            <button
              className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3.5 !py-2 text-[12.5px] font-semibold"
              data-blog-magnetic
              onClick={onPreview}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[16px]">
                visibility
              </span>
              Preview
            </button>
          ) : null}
          {onResume ? (
            <button
              aria-label="Resume generation"
              className="ws-btn3d ws-btn3d--primary !gap-2 !rounded-xl !px-3.5 !py-2 text-[12.5px] font-semibold"
              data-blog-magnetic
              disabled={isResuming}
              onClick={onResume}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[16px]">
                play_arrow
              </span>
              {isResuming ? "Resuming" : "Resume"}
            </button>
          ) : null}
        </div>
      ) : null}

      {!isGenerating && task?.status === "cancelled" ? (
        <div
          className="ws-blog-complete !rounded-2xl !border-blog-glow/20 !bg-gradient-to-br !from-[#0d2d54]/80 !to-blog-deep/85 !p-4 !shadow-[0_16px_40px_rgba(2,10,26,0.3)]"
          data-blog-reveal
          role="status"
        >
          <span aria-hidden="true" className="ws-icon text-[20px] text-blog-glow">
            stop_circle
          </span>
          <div className="flex-1">
            <p className="text-sm font-semibold text-blog-foam">Stopped by you</p>
            <p className="mt-0.5 text-xs text-blog-mist">
              The draft was not published. Earlier versions stay available.
            </p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
