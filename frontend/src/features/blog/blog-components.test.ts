import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type {
  BlogMessage,
  BlogSession,
  BlogTaskSnapshot,
  BlogThought,
} from "@/lib/api/blog";

import { BlogComposer } from "./BlogComposer";
import { BlogEmptyState } from "./BlogEmptyState";
import { BlogHeader } from "./BlogHeader";
import { BlogSidebar } from "./BlogSidebar";
import { BlogThread } from "./BlogThread";
import { BLOG_EXAMPLE_BRIEFS } from "./blog-workspace-model";

const message = (id: string, role: string, content: string): BlogMessage => ({
  id,
  conversation_id: "session-1",
  role,
  content,
  content_type: "text",
  metadata_json: {},
  created_at: "2026-11-21T10:00:00Z",
});

const task = (status: string): BlogTaskSnapshot => ({
  id: "task-1",
  status,
  progress_percent: 42,
  current_step: "Writing sections",
  completed_steps: [],
  step_index: 1,
  error: null,
});

const thought = (id: string, content: string): BlogThought => ({
  id,
  task_id: "task-1",
  thought_type: "blog.router",
  content,
  metadata_json: { node: "router", status: "completed" },
  created_at: "2026-11-21T10:00:00Z",
});

const session = (id: string, title: string): BlogSession => ({
  id,
  project_id: "project-1",
  title,
  status: "active",
  surface: "blog",
  created_at: "2026-11-21T10:00:00Z",
  updated_at: "2026-11-21T10:00:00Z",
});

describe("BlogComposer", () => {
  const base = {
    onValueChange: () => undefined,
    onSubmit: () => undefined,
    value: "",
  };

  it("renders a disabled submit until a brief is typed", () => {
    const markup = renderToStaticMarkup(React.createElement(BlogComposer, base));
    expect(markup).toContain('id="blog-brief"');
    expect(markup).toContain("Write article");
    expect(markup).toContain("disabled");
    expect(markup).toContain("Brief options");
    expect(markup).toContain("Ctrl + Enter");
    expect(markup).not.toContain("Audience");
  });

  it("keeps the composer locked while the brief is being sent", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogComposer, { ...base, busy: true }),
    );
    expect(markup).toContain("disabled");
  });

  it("keeps the composer editable during generation and teaches typed stop", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogComposer, {
        ...base,
        onStop: () => undefined,
        value: "",
      }),
    );

    const textarea = markup.match(/<textarea[^>]*>/)?.[0] ?? "";
    expect(textarea).not.toContain("disabled");
    expect(markup).toContain(
      'Type <span class="font-mono text-blog-glow">stop</span> + Enter to pause',
    );
  });
});

describe("BlogEmptyState", () => {
  it("offers the three example briefs without fake content", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogEmptyState, { onPickBrief: () => undefined }),
    );
    expect(markup).toContain("What should we write?");
    // renderToStaticMarkup escapes apostrophes (e.g. beginner's -> beginner&#x27;s).
    for (const brief of BLOG_EXAMPLE_BRIEFS) {
      expect(markup).toContain(brief.replace(/'/g, "&#x27;"));
    }
  });

  it("uses recognizable topic prompts", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogEmptyState, { onPickBrief: () => undefined }),
    );

    expect(markup).toContain("GPT-6 Astra");
    expect(markup).toContain("Transformer architecture");
    expect(markup).toContain("Apollo moon landing");
    expect(markup).not.toContain("data-quality checklist");
    expect(markup).not.toContain("cohort retention chart");
  });
});

describe("BlogThread", () => {
  it("renders user and assistant bubbles", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogThread, {
        hasDocument: false,
        isGenerating: false,
        messages: [
          message("m1", "user", "Write a short guide"),
          message("m2", "assistant", "Planning the outline"),
        ],
        task: null,
      }),
    );
    expect(markup).toContain("ws-blog-bubble--user");
    expect(markup).toContain("Write a short guide");
    expect(markup).toContain("ws-blog-bubble--assistant");
    expect(markup).toContain("Planning the outline");
  });

  it("shows a live status while generating", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogThread, {
        hasDocument: false,
        isGenerating: true,
        messages: [],
        task: task("running"),
        thoughts: [thought("t1", "Routing to the research path")],
      }),
    );
    expect(markup).toContain('aria-live="polite"');
    expect(markup).toContain("Writing your article");
    expect(markup).toContain("Writing sections");
    expect(markup).toContain("42%");
    expect(markup).toContain("Routing to the research path");
  });

  it("shows Queued while a brief is sending, even with a stale prior task", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogThread, {
        hasDocument: false,
        isGenerating: true,
        isQueued: true,
        messages: [message("m1", "user", "Write a short guide")],
        task: task("completed"),
      }),
    );
    expect(markup).toContain("Queued");
    expect(markup).not.toContain("Not started");
    expect(markup).not.toContain("Article ready");
    expect(markup).not.toContain("Writing sections");
  });

  it("shows the live step, ETA, and a pause control", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogThread, {
        hasDocument: false,
        isGenerating: true,
        messages: [],
        onPause: () => undefined,
        task: {
          ...task("running"),
          estimate_range_label: "About 36–60s left",
        },
        thoughts: [
          {
            ...thought("q1", 'Searching: "data quality benchmarks"'),
            metadata_json: { node: "research", status: "running", phase: "search_query" },
          },
          {
            ...thought("s1", "Found: HBR — hbr.org"),
            metadata_json: {
              node: "research",
              status: "completed",
              phase: "source_found",
              url: "https://hbr.org/quality",
            },
          },
        ],
      }),
    );

    expect(markup).toContain("About 36–60s left");
    expect(markup).toContain('role="progressbar"');
    expect(markup).toContain('aria-valuenow="42"');
    expect(markup).toContain("Searching: &quot;data quality benchmarks&quot;");
    expect(markup).toContain('href="https://hbr.org/quality"');
    expect(markup).toContain("Pause generation");
    expect(markup).toContain("Pause</button>");
  });

  it("shows a paused card with Resume while preserving the thread and document", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogThread, {
        hasDocument: true,
        isGenerating: false,
        messages: [message("m1", "user", "Write a short guide")],
        onPreview: () => undefined,
        onResume: () => undefined,
        task: task("paused"),
      }),
    );

    expect(markup).toContain("Write a short guide");
    expect(markup).toContain("Paused by you");
    expect(markup).toContain("Your draft, sources, images, and checkpoint are saved");
    expect(markup).toContain("Resume generation");
    expect(markup).toContain("Preview");
  });

  it("shows a distinct stopped state after a user cancel", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogThread, {
        hasDocument: false,
        isGenerating: false,
        messages: [],
        task: task("cancelled"),
      }),
    );

    expect(markup).toContain("Stopped by you");
    expect(markup).not.toContain("Generation stopped");
  });

  it("offers a preview action once a document is ready", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogThread, {
        hasDocument: true,
        isGenerating: false,
        messages: [],
        onPreview: () => undefined,
        task: task("completed"),
      }),
    );
    expect(markup).toContain("Article ready");
    expect(markup).toContain("Preview");
  });

  it("reports a failed run", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogThread, {
        hasDocument: false,
        isGenerating: false,
        messages: [],
        task: task("failed"),
      }),
    );
    expect(markup).toContain('role="alert"');
    expect(markup).toContain("Generation stopped");
  });
});

describe("BlogHeader", () => {
  const base = {
    onNewDraft: () => undefined,
    progressPercent: 0,
    statusLabel: "Not started",
    title: null,
  };

  it("falls back to a new article title and exposes the new-chat control", () => {
    const markup = renderToStaticMarkup(React.createElement(BlogHeader, base));
    expect(markup).toContain("New article");
    expect(markup).not.toContain('role="progressbar"');
    expect(markup).not.toContain("Drafts");
    expect(markup).toContain('aria-label="Start a new chat"');
    expect(markup).toContain("add_comment");
  });

  it("bounds and exposes progress when requested", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogHeader, {
        ...base,
        progressPercent: 150,
        showProgress: true,
      }),
    );
    expect(markup).toContain('role="progressbar"');
    expect(markup).toContain('aria-valuenow="100"');
    expect(markup).toContain("width:100%");
  });
});

describe("BlogSidebar", () => {
  const base = {
    busyId: null,
    currentSessionId: "s1",
    onClose: () => undefined,
    onDelete: () => undefined,
    onNew: () => undefined,
    onSelect: () => undefined,
    open: false,
  };

  it("renders chat history and marks the active one", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogSidebar, {
        ...base,
        sessions: [session("s1", "First"), session("s2", "Second")],
      }),
    );
    expect(markup).toContain("Chat history");
    expect(markup).toContain("First");
    expect(markup).toContain("Second");
    expect(markup).toContain("ws-blog-session-select--active");
    expect(markup).toContain('aria-label="Delete chat Second"');
    expect(markup).toContain('aria-label="Start a new chat"');
  });

  it("shows an empty message and a new-chat control with no chats", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogSidebar, { ...base, sessions: [] }),
    );
    expect(markup).toContain("No chats yet.");
    expect(markup).toContain('aria-label="Start a new chat"');
    expect(markup).not.toContain("Delete chat");
  });
});
