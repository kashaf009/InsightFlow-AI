import React from "react";

import type { BlogSectionItem, BlogSectionStatus } from "./blog-model";

const STATUS_ICONS: Record<BlogSectionStatus, string> = {
  queued: "radio_button_unchecked",
  writing: "progress_activity",
  done: "check_circle",
  failed: "error",
};

const STATUS_LABELS: Record<BlogSectionStatus, string> = {
  queued: "Queued",
  writing: "Writing",
  done: "Done",
  failed: "Needs attention",
};

export function BlogSectionChecklist({ items }: { items: BlogSectionItem[] }) {
  if (items.length === 0) return null;

  const done = items.filter((item) => item.status === "done").length;

  return (
    <section
      aria-label="Section progress"
      className="ws-blog-panel ws-blog-checklist !rounded-2xl !border !border-blog-glow/15 !bg-gradient-to-b !from-[#0a1f40]/80 !to-blog-deep/80 !shadow-[inset_0_1px_0_rgba(186,230,253,0.06),0_14px_36px_rgba(2,10,26,0.24)] !backdrop-blur-xl"
      data-blog-reveal
    >
      <header className="ws-blog-panel-head !border-b !border-blog-glow/10 !px-4 !py-3">
        <h3 className="ws-blog-panel-title font-display text-[15px] font-medium text-[#f4faff]">
          Sections
        </h3>
        <span className="ws-blog-panel-count">
          {done}/{items.length}
        </span>
      </header>
      <ol className="ws-blog-checklist-list">
        {items.map((item) => (
          <li className="ws-blog-checklist-item" data-status={item.status} key={item.id}>
            <span
              aria-hidden="true"
              className="ws-blog-checklist-icon"
              data-running={item.status === "writing" ? "true" : "false"}
            >
              <span className="ws-icon text-[16px]">{STATUS_ICONS[item.status]}</span>
            </span>
            <span className="ws-blog-checklist-heading">{item.heading}</span>
            <span className="sr-only">{STATUS_LABELS[item.status]}</span>
            {item.wordCount > 0 ? (
              <span className="ws-blog-checklist-words">{item.wordCount}w</span>
            ) : null}
          </li>
        ))}
      </ol>
    </section>
  );
}
