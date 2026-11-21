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
    <section aria-label="Section progress" className="ws-blog-panel ws-blog-checklist">
      <header className="ws-blog-panel-head">
        <h3 className="ws-blog-panel-title">Sections</h3>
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
