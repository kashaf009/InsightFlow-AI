import { afterEach, describe, expect, it, vi } from "vitest";

import type { BlogPreview } from "@/lib/api/blog";

import {
  BLOG_PREVIEW_CACHE_TTL_MS,
  blogPreviewCacheKey,
  cacheBlogPreview,
  clearAllBlogPreviews,
  clearBlogPreview,
  hasSamePreviewEtag,
  readBlogPreview,
  sanitizePreviewForCache,
} from "./blog-cache";

function makePreview(overrides: Partial<BlogPreview> = {}): BlogPreview {
  return {
    document_id: "doc-1",
    version: 1,
    title: "Test article",
    markdown: "# Title\n\n![Chart](blog-media://img-1)\n\nBody copy.",
    sources: [],
    images: [
      {
        id: "img-1",
        role: "inline",
        section_id: null,
        anchor: null,
        alt_text: "Chart",
        caption: "",
        provider: "fake",
        model: "fake",
        size: "1024x1024",
        width: 1024,
        height: 1024,
        status: "ready",
        error_code: null,
        url: "https://signed.example.com/img.png?token=abc",
      },
    ],
    word_count: 100,
    reading_time_minutes: 1,
    etag: '"etag-1"',
    ...overrides,
  };
}

function fakeStorage(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    get length() {
      return data.size;
    },
    key: (index: number) => Array.from(data.keys())[index] ?? null,
    getItem: (key: string) => data.get(key) ?? null,
    removeItem: (key: string) => {
      data.delete(key);
    },
    setItem: (key: string, value: string) => {
      data.set(key, value);
    },
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("sanitizePreviewForCache", () => {
  it("clears signed URLs but preserves image refs and markdown", () => {
    const sanitized = sanitizePreviewForCache(makePreview());
    expect(sanitized.markdown).toContain("blog-media://img-1");
    expect(sanitized.markdown).toContain("Body copy.");
    expect(sanitized.images[0].url).toBeNull();
    expect(sanitized.images[0].alt_text).toBe("Chart");
  });
});

describe("preview cache", () => {
  it("stores a sanitized copy and reads it back", () => {
    const preview = makePreview({ document_id: "doc-memory" });
    cacheBlogPreview(preview);

    const cached = readBlogPreview("doc-memory");
    expect(cached).not.toBeNull();
    expect(cached?.markdown).toContain("blog-media://img-1");
    expect(cached?.images[0].url).toBeNull();
    expect(cached?.etag).toBe('"etag-1"');
  });

  it("does not cache partial previews from an in-flight build", () => {
    cacheBlogPreview(makePreview({ document_id: "doc-live", is_partial: true }));

    expect(readBlogPreview("doc-live")).toBeNull();
  });

  it("expires entries after the TTL", () => {
    const now = 1_000_000;
    cacheBlogPreview(makePreview({ document_id: "doc-ttl" }), now);

    expect(readBlogPreview("doc-ttl", now + BLOG_PREVIEW_CACHE_TTL_MS)).not.toBeNull();
    expect(readBlogPreview("doc-ttl", now + BLOG_PREVIEW_CACHE_TTL_MS + 1)).toBeNull();
  });

  it("reads and sanitizes a localStorage entry when memory is empty", () => {
    const now = 2_000_000;
    const storage = fakeStorage({
      [blogPreviewCacheKey("doc-local")]: JSON.stringify({
        cachedAt: now,
        preview: makePreview({ document_id: "doc-local" }),
      }),
    });
    vi.stubGlobal("window", { localStorage: storage });

    const cached = readBlogPreview("doc-local", now);
    expect(cached?.images[0].url).toBeNull();
    expect(cached?.markdown).toContain("blog-media://img-1");
  });

  it("drops an expired localStorage entry", () => {
    const now = 3_000_000;
    const key = blogPreviewCacheKey("doc-stale");
    const storage = fakeStorage({
      [key]: JSON.stringify({
        cachedAt: now - BLOG_PREVIEW_CACHE_TTL_MS - 1,
        preview: makePreview({ document_id: "doc-stale" }),
      }),
    });
    vi.stubGlobal("window", { localStorage: storage });

    expect(readBlogPreview("doc-stale", now)).toBeNull();
    expect(storage.data.has(key)).toBe(false);
  });

  it("rejects a previously stored partial preview", () => {
    const now = 4_000_000;
    const key = blogPreviewCacheKey("doc-partial");
    const storage = fakeStorage({
      [key]: JSON.stringify({
        cachedAt: now,
        preview: makePreview({ document_id: "doc-partial", is_partial: true }),
      }),
    });
    vi.stubGlobal("window", { localStorage: storage });

    expect(readBlogPreview("doc-partial", now)).toBeNull();
    expect(storage.data.has(key)).toBe(false);
  });

  it("clears both memory and storage entries", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    cacheBlogPreview(makePreview({ document_id: "doc-clear" }));
    expect(storage.data.has(blogPreviewCacheKey("doc-clear"))).toBe(true);

    clearBlogPreview("doc-clear");
    expect(readBlogPreview("doc-clear")).toBeNull();
    expect(storage.data.has(blogPreviewCacheKey("doc-clear"))).toBe(false);
  });

  it("clears every preview cache entry on sign-out", () => {
    const storage = fakeStorage({
      [blogPreviewCacheKey("doc-one")]: "one",
      [blogPreviewCacheKey("doc-two")]: "two",
      "insightflow.blog.session": "session-1",
    });
    vi.stubGlobal("window", { localStorage: storage });
    cacheBlogPreview(makePreview({ document_id: "doc-memory" }));

    clearAllBlogPreviews();

    expect(readBlogPreview("doc-memory")).toBeNull();
    expect(storage.data.has(blogPreviewCacheKey("doc-one"))).toBe(false);
    expect(storage.data.has(blogPreviewCacheKey("doc-two"))).toBe(false);
    expect(storage.data.has("insightflow.blog.session")).toBe(true);
  });

  it("compares ETags", () => {
    expect(hasSamePreviewEtag(makePreview(), '"etag-1"')).toBe(true);
    expect(hasSamePreviewEtag(makePreview(), '"other"')).toBe(false);
    expect(hasSamePreviewEtag(null, '"etag-1"')).toBe(false);
  });
});
