"use client";

import React from "react";

import type { BlogMessage, BlogTaskSnapshot, BlogThought } from "@/lib/api/blog";

import { blogTaskStatusLabel, latestBlogThought } from "./blog-model";

export function BlogThread({
  messages,
  task,
  thoughts = [],
  isGenerating,
  hasDocument,
  onPreview,
}: {
  messages: BlogMessage[];
  task: BlogTaskSnapshot | null;
  thoughts?: BlogThought[];
  isGenerating: boolean;
  hasDocument: boolean;
  onPreview?: () => void;
}) {
  const latestThought = latestBlogThought(thoughts, task?.id);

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
          <div>
            <p className="text-sm font-semibold text-blog-foam">
              {blogTaskStatusLabel(task?.status)}
            </p>
            <p className="mt-0.5 text-xs text-blog-mist">
              {task?.current_step ?? "Getting the workspace ready"}
              {task ? ` · ${task.progress_percent}%` : ""}
            </p>
            {latestThought ? (
              <p
                aria-live="polite"
                className="mt-1.5 line-clamp-2 text-[11.5px] leading-relaxed text-blog-mist"
                key={latestThought.id}
              >
                {latestThought.content}
              </p>
            ) : null}
          </div>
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
    </div>
  );
}
