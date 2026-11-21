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
      <div className="drop-shadow-[0_0_18px_rgba(56,189,248,0.25)]">
        <WorkspaceEmblem3D className="ws-emblem--header" variant="blog" />
      </div>
      <div data-blog-reveal>
        <h1 className="font-display text-4xl font-normal leading-[1.08] tracking-[-0.03em] text-[#f6fbff] lg:text-[46px]">
          What should we write?
        </h1>
        <p className="mx-auto mt-3 max-w-xl text-[15px] leading-[1.7] text-blog-mist">
          Give the agent a topic and a little direction. It will research, outline, draft,
          and polish a grounded article while you watch the work unfold.
        </p>
      </div>
      <div className="grid w-full gap-3 sm:grid-cols-3" data-blog-reveal>
        {BLOG_EXAMPLE_BRIEFS.map((brief) => (
          <button
            className="ws-card group h-full rounded-2xl border border-blog-glow/15 bg-gradient-to-br from-[#0b2244]/80 to-blog-deep/85 p-4 text-left text-[13px] leading-relaxed text-[#c7d8ec] shadow-[0_14px_36px_rgba(2,10,26,0.26)] transition-all duration-200 hover:-translate-y-1 hover:border-blog-aqua/45 hover:text-blog-foam hover:shadow-[0_20px_46px_rgba(2,10,26,0.38),0_0_26px_rgba(56,189,248,0.12)] focus:outline-none focus:ring-2 focus:ring-blog-aqua focus:ring-offset-2 focus:ring-offset-blog-abyss"
            data-blog-magnetic
            key={brief}
            onClick={() => onPickBrief(brief)}
            type="button"
          >
            <span
              aria-hidden="true"
              className="ws-icon mb-2 block text-[18px] text-blog-glow transition-transform duration-200 group-hover:scale-110"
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
