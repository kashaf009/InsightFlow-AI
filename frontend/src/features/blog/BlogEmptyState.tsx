"use client";

import React from "react";

import { WorkspaceEmblem3D } from "@/features/workspace/WorkspaceEmblem3D";

import { BLOG_EXAMPLE_BRIEFS } from "./blog-workspace-model";

export function BlogEmptyState({
  onPickBrief,
}: {
  onPickBrief: (brief: string) => void;
}) {
  return (
    <section className="mx-auto flex w-full max-w-3xl flex-col items-center gap-8 px-5 py-12 text-center">
      <WorkspaceEmblem3D className="ws-emblem--header" variant="blog" />
      <div data-ws-reveal>
        <h1 className="font-display text-3xl text-[#eef7ff] lg:text-4xl">
          What should we write?
        </h1>
        <p className="mx-auto mt-3 max-w-xl text-[15px] leading-relaxed text-[#93aac8]">
          Give the agent a topic and a little direction. It will research, outline, draft,
          and polish a grounded article while you watch the work unfold.
        </p>
      </div>
      <div className="grid w-full gap-3 sm:grid-cols-3" data-ws-reveal>
        {BLOG_EXAMPLE_BRIEFS.map((brief) => (
          <button
            className="ws-card h-full rounded-xl p-4 text-left text-[13px] leading-relaxed text-[#b6c9e2] transition-colors hover:text-[#eef7ff] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
            key={brief}
            onClick={() => onPickBrief(brief)}
            type="button"
          >
            <span
              aria-hidden="true"
              className="ws-icon mb-2 block text-[18px] text-[#7dd3fc]"
            >
              auto_stories
            </span>
            {brief}
          </button>
        ))}
      </div>
    </section>
  );
}
