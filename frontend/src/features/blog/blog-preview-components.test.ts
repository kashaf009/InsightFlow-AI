import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { BlogPreview, BlogSourceRecord, BlogThought } from "@/lib/api/blog";

import { BlogActions } from "./BlogActions";
import { BlogActivity } from "./BlogActivity";
import { BlogPreview as BlogPreviewPane } from "./BlogPreview";
import { BlogSectionChecklist } from "./BlogSectionChecklist";
import { BlogWarningsBanner } from "./BlogWarningsBanner";
import { SourceStrip } from "./SourceStrip";

const thought = (
  id: string,
  node: string,
  status: string,
  content: string,
  createdAt: string,
): BlogThought => ({
  id,
  task_id: "task-1",
  thought_type: "thought",
  content,
  metadata_json: { node, status },
  created_at: createdAt,
});

const source = (overrides: Partial<BlogSourceRecord> = {}): BlogSourceRecord => ({
  id: "s1",
  url: "https://example.com/report",
  title: "Quarterly report",
  domain: "example.com",
  snippet: "A concise summary of the findings.",
  published_at: "2026-10-01T00:00:00Z",
  score: 0.9,
  credibility: "high",
  ...overrides,
});

const preview = (overrides: Partial<BlogPreview> = {}): BlogPreview => ({
  document_id: "doc-1",
  version: 2,
  title: "Test article",
  markdown: [
    "# Title",
    "## Intro",
    "Some **bold** text and a [link](https://example.com).",
    "### Details",
    "- one",
    "- two",
    '![Chart](blog-media://img-1 "Caption")',
    "<script>alert(1)</script>",
    "[bad](javascript:alert(1))",
  ].join("\n\n"),
  sources: [source()],
  images: [
    {
      id: "img-1",
      role: "inline",
      section_id: null,
      anchor: null,
      alt_text: "Chart",
      caption: "Caption",
      provider: "fake",
      model: "fake",
      size: "1024x1024",
      width: 1024,
      height: 1024,
      status: "ready",
      error_code: null,
      url: "https://cdn.example.com/chart.png",
    },
  ],
  word_count: 1200,
  reading_time_minutes: 6,
  etag: '"etag"',
  ...overrides,
});

describe("BlogActivity", () => {
  it("groups thoughts by node and marks the running node", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogActivity, {
        isGenerating: true,
        thoughts: [
          thought("t1", "router", "completed", "Routing", "2026-11-21T10:00:00Z"),
          thought("t2", "research", "running", "Searching", "2026-11-21T10:00:02Z"),
          thought("t3", "research", "running", "Reading", "2026-11-21T10:00:04Z"),
        ],
      }),
    );

    expect(markup).toContain('aria-live="polite"');
    expect(markup).toContain("Choosing a research strategy");
    expect(markup).toContain("Gathering credible sources");
    expect(markup).toContain("2s");
    expect(markup).toContain('data-running="true"');
  });

  it("shows an empty hint before any steps arrive", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogActivity, { thoughts: [] }),
    );
    expect(markup).toContain("steps will appear here");
  });
});

describe("BlogSectionChecklist", () => {
  it("renders statuses, headings, and word counts", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogSectionChecklist, {
        items: [
          { id: "a", heading: "Intro", status: "done", wordCount: 120 },
          { id: "b", heading: "Body", status: "writing", wordCount: 0 },
          { id: "c", heading: "Conclusion", status: "queued", wordCount: 0 },
        ],
      }),
    );

    expect(markup).toContain("Sections");
    expect(markup).toContain("1/3");
    expect(markup).toContain("Intro");
    expect(markup).toContain("120w");
    expect(markup).toContain('data-status="writing"');
    expect(markup).toContain('data-status="queued"');
  });

  it("renders nothing without a plan", () => {
    expect(
      renderToStaticMarkup(React.createElement(BlogSectionChecklist, { items: [] })),
    ).toBe("");
  });
});

describe("SourceStrip", () => {
  it("renders safe outbound links with target and rel", () => {
    const markup = renderToStaticMarkup(
      React.createElement(SourceStrip, { sources: [source()] }),
    );
    expect(markup).toContain('href="https://example.com/report"');
    expect(markup).toContain('target="_blank"');
    expect(markup).toContain('rel="noopener noreferrer"');
    expect(markup).toContain("Quarterly report");
    expect(markup).toContain("high confidence");
    expect(markup).toContain("A concise summary");
  });

  it("does not link unsafe URLs", () => {
    const markup = renderToStaticMarkup(
      React.createElement(SourceStrip, {
        sources: [source({ id: "s2", url: "javascript:alert(1)", domain: "bad" })],
      }),
    );
    expect(markup).not.toContain('href="javascript:');
    expect(markup).toContain("Quarterly report");
  });

  it("explains when there are no sources", () => {
    const markup = renderToStaticMarkup(
      React.createElement(SourceStrip, { sources: [] }),
    );
    expect(markup).toContain("No external sources");
  });
});

describe("BlogPreview", () => {
  const base = {
    error: null,
    isLoading: false,
    onRetry: () => undefined,
  };

  it("renders metadata, contents, markdown, and signed images", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogPreviewPane, { ...base, preview: preview() }),
    );

    expect(markup).toContain("Version 2");
    expect(markup).toContain("Test article");
    expect(markup).toContain("1,200 words");
    expect(markup).toContain("Contents");
    expect(markup).toContain('id="intro"');
    expect(markup).toContain('id="details"');
    expect(markup).toContain('href="#intro"');
    expect(markup).toContain('target="_blank"');
    expect(markup).toContain('src="https://cdn.example.com/chart.png"');
    expect(markup).not.toContain("blog-media://");
    expect(markup).not.toContain("<script");
    expect(markup).not.toContain("javascript:");
  });

  it("shows a live badge, stage, and pending copy for partial drafts", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogPreviewPane, {
        ...base,
        liveStage: "Writing sections",
        preview: preview({
          is_partial: true,
          status: "generating",
          markdown: "# Title\n\n_This section is being written…_",
        }),
      }),
    );

    expect(markup).toContain("Live build");
    expect(markup).toContain("Writing sections");
    expect(markup).toContain("Building ·");
    expect(markup).toContain("This section is being written");
  });

  it("does not mark a finished article as live", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogPreviewPane, { ...base, preview: preview() }),
    );
    expect(markup).not.toContain("Live build");
  });

  it("shows a loading state before the preview arrives", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogPreviewPane, { ...base, isLoading: true, preview: null }),
    );
    expect(markup).toContain("Loading the article");
  });

  it("shows an empty state with no document", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogPreviewPane, { ...base, preview: null }),
    );
    expect(markup).toContain("Your finished article will appear here");
  });

  it("surfaces an error with retry", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogPreviewPane, {
        ...base,
        error: "The preview could not be loaded.",
        preview: null,
      }),
    );
    expect(markup).toContain('role="alert"');
    expect(markup).toContain("The preview could not be loaded.");
    expect(markup).toContain("Try again");
  });
});

describe("BlogActions", () => {
  const base = {
    busy: null,
    canRegenerate: true,
    canRevise: true,
    copied: false,
    onCopy: () => undefined,
    onDownloadPdf: () => undefined,
    onRegenerate: () => undefined,
    onRevise: () => undefined,
  };

  it("renders the action set with the revise form closed", () => {
    const markup = renderToStaticMarkup(React.createElement(BlogActions, base));
    expect(markup).toContain("Copy Markdown");
    expect(markup).toContain("Download PDF");
    expect(markup).toContain("Revise");
    expect(markup).toContain("Regenerate");
    expect(markup).not.toContain("What should change?");
  });

  it("reflects copied and busy states", () => {
    const copiedMarkup = renderToStaticMarkup(
      React.createElement(BlogActions, { ...base, copied: true }),
    );
    expect(copiedMarkup).toContain("Copied");

    const pdfMarkup = renderToStaticMarkup(
      React.createElement(BlogActions, { ...base, busy: "pdf" }),
    );
    expect(pdfMarkup).toContain("Preparing PDF");
    expect(pdfMarkup).toContain("disabled");
  });

  it("shows action errors with a polite copy status region", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogActions, { ...base, error: "The PDF failed." }),
    );
    expect(markup).toContain('role="alert"');
    expect(markup).toContain("The PDF failed.");
    expect(markup).toContain('aria-live="polite"');

    const copiedMarkup = renderToStaticMarkup(
      React.createElement(BlogActions, { ...base, copied: true }),
    );
    expect(copiedMarkup).toContain("Markdown copied to clipboard");
  });

  it("offers a retry button for a failed one-click action", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogActions, {
        ...base,
        error: "The PDF failed.",
        errorKind: "pdf",
        onRetryError: () => undefined,
      }),
    );
    expect(markup).toContain("Try again");

    const withoutKind = renderToStaticMarkup(
      React.createElement(BlogActions, {
        ...base,
        error: "The PDF failed.",
        onRetryError: () => undefined,
      }),
    );
    expect(withoutKind).not.toContain("Try again");
  });
});

describe("BlogWarningsBanner", () => {
  it("shows human-readable advisory notes with a dismiss control", () => {
    const markup = renderToStaticMarkup(
      React.createElement(BlogWarningsBanner, {
        warnings: ["merge_validation_failed", "quality_repair_exhausted"],
      }),
    );
    expect(markup).toContain("Generation notes (2)");
    expect(markup).toContain("Some sections were combined using a safe fallback");
    expect(markup).toContain("Automatic quality checks could not fully resolve");
    expect(markup).toContain('title="merge_validation_failed"');
    expect(markup).toContain('aria-label="Dismiss generation notes"');
  });

  it("renders nothing without warnings", () => {
    expect(
      renderToStaticMarkup(React.createElement(BlogWarningsBanner, { warnings: [] })),
    ).toBe("");
    expect(
      renderToStaticMarkup(
        React.createElement(BlogWarningsBanner, { warnings: ["", "  "] }),
      ),
    ).toBe("");
  });
});
