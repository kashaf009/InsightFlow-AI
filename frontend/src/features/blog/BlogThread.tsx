"use client";

import React from "react";

import type { BlogMessage, BlogTaskSnapshot } from "@/lib/api/blog";

import { blogTaskStatusLabel } from "./blog-model";

export function BlogThread({
  messages,
  task,
  isGenerating,
  hasDocument,
  onPreview,
}: {
  messages: BlogMessage[];
  task: BlogTaskSnapshot | null;
  isGenerating: boolean;
  hasDocument: boolean;
  onPreview?: () => void;
}) {
  return (
    <div className="ws-blog-thread flex w-full flex-col gap-4 px-4 py-6 lg:px-8">
      {messages.map((message) =>
        message.role === "user" ? (
          <div className="flex justify-end" key={message.id}>
            <div className="ws-blog-bubble ws-blog-bubble--user">{message.content}</div>
          </div>
        ) : (
          <div className="flex justify-start" key={message.id}>
            <div className="ws-blog-bubble ws-blog-bubble--assistant">
              <span className="ws-icon mr-2 text-[16px] text-[#7dd3fc]">
                auto_stories
              </span>
              {message.content}
            </div>
          </div>
        ),
      )}

      {isGenerating ? (
        <div aria-live="polite" className="ws-blog-live-status" role="status">
          <span aria-hidden="true" className="ws-blog-spinner" />
          <div>
            <p className="text-[14px] font-medium text-[#eef7ff]">
              {blogTaskStatusLabel(task?.status)}
            </p>
            <p className="mt-0.5 text-[12px] text-[#93aac8]">
              {task?.current_step ?? "Getting the workspace ready"}
              {task ? ` · ${task.progress_percent}%` : ""}
            </p>
          </div>
        </div>
      ) : null}

      {!isGenerating && task?.status === "completed" ? (
        <div className="ws-blog-complete" data-ws-reveal>
          <span aria-hidden="true" className="ws-icon text-[20px] text-[#7dd3fc]">
            check_circle
          </span>
          <div className="flex-1">
            <p className="text-[14px] font-semibold text-[#eef7ff]">Article ready</p>
            <p className="mt-0.5 text-[12px] text-[#93aac8]">
              The draft is complete. Open the preview to read it and export a PDF.
            </p>
          </div>
          {hasDocument && onPreview ? (
            <button
              className="ws-btn3d ws-btn3d--ghost"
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
        <div className="ws-blog-complete" data-ws-reveal role="alert">
          <span aria-hidden="true" className="ws-icon text-[20px] text-[#fca5a5]">
            error
          </span>
          <div className="flex-1">
            <p className="text-[14px] font-semibold text-[#eef7ff]">Generation stopped</p>
            <p className="mt-0.5 text-[12px] text-[#93aac8]">
              You can refine the brief and try again. Previous drafts stay available.
            </p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
