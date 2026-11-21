import React from "react";

import type { BlogThought } from "@/lib/api/blog";

import { groupBlogThoughts } from "./blog-model";
import { formatBlogDuration } from "./blog-preview-model";

const STATUS_ICONS: Record<string, string> = {
  completed: "check",
  failed: "error",
  info: "circle",
  running: "progress_activity",
  warning: "error",
};

export function BlogActivity({
  thoughts,
  isGenerating = false,
}: {
  thoughts: BlogThought[];
  isGenerating?: boolean;
}) {
  const groups = groupBlogThoughts(thoughts);

  return (
    <section
      aria-label="Generation activity"
      aria-live="polite"
      className="ws-blog-panel ws-blog-activity !rounded-2xl !border !border-blog-glow/15 !bg-gradient-to-b !from-[#0a1f40]/80 !to-blog-deep/80 !shadow-[inset_0_1px_0_rgba(186,230,253,0.06),0_14px_36px_rgba(2,10,26,0.24)] !backdrop-blur-xl"
      data-blog-reveal
    >
      <header className="ws-blog-panel-head !border-b !border-blog-glow/10 !px-4 !py-3">
        <h3 className="ws-blog-panel-title font-display text-[15px] font-medium text-[#f4faff]">
          Activity
        </h3>
        {isGenerating ? (
          <span aria-label="Working" className="ws-blog-spinner" role="status" />
        ) : null}
      </header>

      {groups.length === 0 ? (
        <p className="ws-blog-panel-empty">The agent&apos;s steps will appear here.</p>
      ) : (
        <ol className="ws-blog-activity-list">
          {groups.map((group) => {
            const running = group.isCurrent && isGenerating;
            const duration = formatBlogDuration(group.durationMs);
            return (
              <li
                className="ws-blog-activity-item"
                data-status={group.status}
                key={group.node}
              >
                <details className="ws-blog-activity-details">
                  <summary className="ws-blog-activity-summary">
                    <span
                      aria-hidden="true"
                      className="ws-blog-activity-icon"
                      data-running={running ? "true" : "false"}
                    >
                      <span className="ws-icon text-[15px]">
                        {STATUS_ICONS[group.status] ?? "circle"}
                      </span>
                    </span>
                    <span className="ws-blog-activity-label">{group.label}</span>
                    {duration ? (
                      <span className="ws-blog-activity-duration">{duration}</span>
                    ) : null}
                    <span
                      aria-hidden="true"
                      className="ws-icon ws-blog-activity-chevron text-[16px]"
                    >
                      expand_more
                    </span>
                  </summary>
                  <ul className="ws-blog-activity-thoughts">
                    {group.thoughts.map((thought) => (
                      <li key={thought.id}>{thought.content}</li>
                    ))}
                  </ul>
                </details>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
