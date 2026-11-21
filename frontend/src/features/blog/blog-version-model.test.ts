import { describe, expect, it } from "vitest";

import type { BlogDocumentSummary } from "@/lib/api/blog";

import { blogVersionSummary, buildBlogVersionOptions } from "./blog-version-model";

function document(
  id: string,
  version: number,
  supersedesId: string | null = null,
  createdAt = "2026-11-21T10:00:00Z",
): BlogDocumentSummary {
  return {
    id,
    conversation_id: "session-1",
    version,
    supersedes_id: supersedesId,
    status: "ready",
    title: `Article v${version}`,
    slug: `article-v${version}`,
    mode: "direct",
    word_count: 500,
    reading_time_minutes: 3,
    has_pdf: false,
    has_cover: false,
    source_count: 0,
    image_count: 0,
    created_at: createdAt,
    updated_at: createdAt,
  };
}

describe("buildBlogVersionOptions", () => {
  it("returns no options without documents", () => {
    expect(buildBlogVersionOptions([], null)).toEqual([]);
  });

  it("walks the supersedes chain around the active document", () => {
    const documents = [
      document("d3", 3, "d2", "2026-11-21T10:02:00Z"),
      document("d2", 2, "d1", "2026-11-21T10:01:00Z"),
      document("d1", 1, null, "2026-11-21T10:00:00Z"),
    ];

    expect(buildBlogVersionOptions(documents, "d2")).toEqual([
      { id: "d3", version: 3, label: "Version 3", isActive: false, isLatest: true },
      { id: "d2", version: 2, label: "Version 2", isActive: true, isLatest: false },
      { id: "d1", version: 1, label: "Version 1", isActive: false, isLatest: false },
    ]);
  });

  it("excludes an unrelated draft in the same session", () => {
    const documents = [
      document("other", 1, null, "2026-11-21T10:03:00Z"),
      document("d2", 2, "d1", "2026-11-21T10:01:00Z"),
      document("d1", 1, null, "2026-11-21T10:00:00Z"),
    ];

    const options = buildBlogVersionOptions(documents, "d2");
    expect(options.map((option) => option.id)).toEqual(["d2", "d1"]);
  });

  it("falls back to the newest document when no active id matches", () => {
    const documents = [document("d1", 1), document("d2", 2, "d1")];
    const options = buildBlogVersionOptions(documents, null);
    expect(options[0]).toMatchObject({ id: "d2", isActive: true, isLatest: true });
  });
});

describe("blogVersionSummary", () => {
  const options = buildBlogVersionOptions(
    [document("d2", 2, "d1"), document("d1", 1)],
    "d2",
  );

  it("formats the selected version against the latest", () => {
    expect(blogVersionSummary(options, "d2")).toBe("Version 2 of 2");
    expect(blogVersionSummary(options, "d1")).toBe("Version 1 of 2");
  });

  it("falls back to the active version and returns empty without a lineage", () => {
    expect(blogVersionSummary(options, "missing")).toBe("Version 2 of 2");
    expect(blogVersionSummary([], null)).toBe("");
  });
});
