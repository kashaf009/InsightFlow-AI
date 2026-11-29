import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/client";
import type { BlogDocumentSummary, BlogSession, BlogState } from "@/lib/api/blog";

import {
  BLOG_SESSION_KEY,
  BLOG_STATE_CACHE_PREFIX,
  BLOG_STATE_CACHE_TTL_MS,
  blogLoginRedirect,
  buildBlogBriefInput,
  canLoadBlogPreview,
  clearBlogStateCache,
  commitOptimisticBlogSession,
  compactCachedBlogState,
  createOptimisticBlogSession,
  deriveBlogViewState,
  isBlogPreviewNotReady,
  isBlogStopCommand,
  isBlogUnauthorized,
  isOptimisticBlogSession,
  isSubmitShortcut,
  normalizeKeywords,
  parseCachedBlogState,
  pruneBlogStateCache,
  removeBlogSession,
  resolveTargetWordCount,
  restoreBlogSession,
  selectRestoredSession,
  serializeCachedBlogState,
  shouldStartBlogStreamFor,
  upsertBlogSession,
  validateBlogBrief,
} from "./blog-workspace-model";

const session = (id: string, updatedAt: string): BlogSession => ({
  id,
  project_id: "project-1",
  title: id,
  status: "active",
  surface: "blog",
  created_at: "2026-11-21T10:00:00Z",
  updated_at: updatedAt,
});

const state: BlogState = {
  conversation: {
    id: "session-1",
    project_id: "project-1",
    title: null,
    status: "active",
    created_at: "2026-11-21T10:00:00Z",
    updated_at: "2026-11-21T10:00:00Z",
  },
  messages: [],
  thoughts: [],
  active_task: null,
  documents: [],
  active_document_id: null,
  is_generating: false,
};

describe("blog workspace model", () => {
  it("restores the stored session or the most recently updated one", () => {
    const sessions = [
      session("old", "2026-11-19T10:00:00Z"),
      session("recent", "2026-11-21T10:00:00Z"),
    ];

    expect(selectRestoredSession(sessions, "old")?.id).toBe("old");
    expect(selectRestoredSession(sessions, null)?.id).toBe("recent");
    expect(selectRestoredSession([], null)).toBeNull();
  });

  it("shows an optimistic chat immediately and commits it in place", () => {
    const optimistic = createOptimisticBlogSession(
      "project-1",
      7,
      "2026-11-21T10:00:00Z",
    );
    const existing = [session("s2", "2026-11-20T10:00:00Z")];
    expect(isOptimisticBlogSession(optimistic)).toBe(true);
    expect(isOptimisticBlogSession(existing[0])).toBe(false);

    const pending = upsertBlogSession(existing, optimistic);
    expect(pending.map((item) => item.id)).toEqual([optimistic.id, "s2"]);

    const created = session("created", "2026-11-21T10:00:01Z");
    const committed = commitOptimisticBlogSession(pending, optimistic.id, created);
    expect(committed.map((item) => item.id)).toEqual(["created", "s2"]);
  });

  it("removes and restores a chat without losing its position", () => {
    const previous = [
      session("first", "2026-11-19T10:00:00Z"),
      session("second", "2026-11-20T10:00:00Z"),
      session("third", "2026-11-21T10:00:00Z"),
    ];
    const remaining = removeBlogSession(previous, "second");
    expect(remaining.map((item) => item.id)).toEqual(["first", "third"]);
    expect(
      restoreBlogSession(remaining, previous, "second").map((item) => item.id),
    ).toEqual(["first", "second", "third"]);
  });

  it("validates briefs with a bounded length", () => {
    expect(validateBlogBrief("   ")).toContain("Describe the article");
    expect(validateBlogBrief("too short")).toContain("Add a little more detail");
    expect(validateBlogBrief("a".repeat(4001))).toContain("under 4,000");
    expect(validateBlogBrief("Write a guide to data quality checks")).toBeNull();
  });

  it("detects the command and control enter shortcuts", () => {
    expect(isSubmitShortcut("Enter", true, false)).toBe(true);
    expect(isSubmitShortcut("Enter", false, true)).toBe(true);
    expect(isSubmitShortcut("Enter", false, false)).toBe(false);
    expect(isSubmitShortcut("a", true, false)).toBe(false);
  });

  it("recognizes a typed stop command without treating it as a brief", () => {
    expect(isBlogStopCommand("stop")).toBe(true);
    expect(isBlogStopCommand("  STOP  ")).toBe(true);
    expect(isBlogStopCommand("stop please")).toBe(false);
    expect(isBlogStopCommand("Write a guide to data quality")).toBe(false);
  });

  it("does not reopen a stream for a paused task", () => {
    expect(shouldStartBlogStreamFor({ status: "running" })).toBe(true);
    expect(shouldStartBlogStreamFor({ status: "pending" })).toBe(true);
    expect(shouldStartBlogStreamFor({ status: "paused" })).toBe(false);
    expect(shouldStartBlogStreamFor({ status: "cancelled" })).toBe(false);
    expect(shouldStartBlogStreamFor(null)).toBe(false);
  });

  it("resolves fixed and custom word counts within bounds", () => {
    expect(resolveTargetWordCount("1200", "")).toBe(1200);
    expect(resolveTargetWordCount("custom", "1500")).toBe(1500);
    expect(resolveTargetWordCount("custom", "5000")).toBe(5000);
    expect(resolveTargetWordCount("custom", "100")).toBeNull();
    expect(resolveTargetWordCount("custom", "5001")).toBeNull();
    expect(resolveTargetWordCount("custom", "9000")).toBeNull();
    expect(resolveTargetWordCount("custom", "abc")).toBeNull();
  });

  it("normalizes keywords and caps the list", () => {
    expect(
      normalizeKeywords(" Data Quality, cohort analysis,data quality\n SEO "),
    ).toEqual(["data quality", "cohort analysis", "seo"]);
    expect(normalizeKeywords("a,b,c,d,e,f,g,h,i,j")).toHaveLength(8);
  });

  it("builds a brief with only the controls that were set", () => {
    expect(
      buildBlogBriefInput({
        audience: " analysts ",
        tone: "practical",
        researchMode: "always",
        imageMode: "never",
        targetWordCount: 1200,
        keywords: ["data quality"],
      }),
    ).toEqual({
      audience: "analysts",
      tone: "practical",
      research_mode: "always",
      image_mode: "never",
      target_word_count: 1200,
      keywords: ["data quality"],
    });

    expect(
      buildBlogBriefInput({
        audience: "",
        tone: "",
        researchMode: "auto",
        imageMode: "auto",
        targetWordCount: null,
        keywords: [],
      }),
    ).toEqual({ research_mode: "auto", image_mode: "auto" });
  });

  it("maps transport errors to session expiry", () => {
    expect(
      isBlogUnauthorized(new ApiError(401, "AUTH_REQUIRED", "Expired", "Sign in")),
    ).toBe(true);
    expect(isBlogUnauthorized(new ApiError(500, "SERVER", "Error", "Retry"))).toBe(false);
    expect(isBlogUnauthorized(new Error("offline"))).toBe(false);
  });

  it("builds the blog login redirect with and without a session-expiry reason", () => {
    expect(blogLoginRedirect()).toBe("/login?next=%2Fblog");
    expect(blogLoginRedirect("session_expired")).toBe(
      "/login?next=%2Fblog&reason=session_expired",
    );
  });

  it("derives the workspace view from loading, error, task, and messages", () => {
    const base = {
      isBusy: false,
      isLoading: false,
      error: null,
      messages: [],
      task: null,
    };
    expect(deriveBlogViewState({ ...base, isLoading: true })).toBe("loading");
    expect(deriveBlogViewState({ ...base, error: "Boom" })).toBe("error");
    expect(deriveBlogViewState({ ...base, isBusy: true })).toBe("generating");
    expect(
      deriveBlogViewState({
        ...base,
        task: {
          id: "t1",
          status: "running",
          progress_percent: 20,
          current_step: null,
          completed_steps: [],
          step_index: 0,
          error: null,
        },
      }),
    ).toBe("generating");
    expect(
      deriveBlogViewState({
        ...base,
        task: {
          id: "t1",
          status: "paused",
          progress_percent: 20,
          current_step: "Paused by you",
          completed_steps: [],
          step_index: 0,
          error: null,
        },
      }),
    ).toBe("ready");
    expect(deriveBlogViewState({ ...base, messages: [{ id: "m1" }] })).toBe("ready");
    expect(deriveBlogViewState(base)).toBe("empty");
  });

  it("loads previews for every document version, including partial builds", () => {
    const document = (status: string): BlogDocumentSummary => ({
      id: "doc-1",
      conversation_id: "session-1",
      version: 1,
      supersedes_id: null,
      status,
      title: "Draft",
      slug: "draft",
      mode: "direct",
      word_count: null,
      reading_time_minutes: null,
      has_pdf: false,
      has_cover: false,
      source_count: 0,
      image_count: 0,
      created_at: "2026-11-21T10:00:00Z",
      updated_at: "2026-11-21T10:00:00Z",
    });

    expect(canLoadBlogPreview(document("ready"))).toBe(true);
    expect(canLoadBlogPreview(document("generating"))).toBe(true);
    expect(canLoadBlogPreview(document("draft"))).toBe(true);
    expect(canLoadBlogPreview(document("failed"))).toBe(true);
    expect(canLoadBlogPreview(null)).toBe(false);
  });

  it("treats BLOG_DOCUMENT_NOT_READY as pending rather than an error", () => {
    const notReady = new ApiError(
      409,
      "BLOG_DOCUMENT_NOT_READY",
      "This article is still being generated.",
      "Wait for generation to finish, then retry the request.",
    );

    expect(isBlogPreviewNotReady(notReady)).toBe(true);
    expect(
      isBlogPreviewNotReady(new ApiError(500, "INTERNAL_ERROR", "Boom", "Try again.")),
    ).toBe(false);
  });

  class FakeStorage {
    private readonly items = new Map<string, string>();

    get length() {
      return this.items.size;
    }

    key(index: number): string | null {
      return Array.from(this.items.keys())[index] ?? null;
    }

    getItem(key: string): string | null {
      return this.items.get(key) ?? null;
    }

    setItem(key: string, value: string): void {
      this.items.set(key, value);
    }

    removeItem(key: string): void {
      this.items.delete(key);
    }
  }

  it("compacts long chats before caching them", () => {
    const compacted = compactCachedBlogState({
      ...state,
      messages: Array.from({ length: 100 }, (_, index) => ({
        id: `m${index}`,
        conversation_id: "session-1",
        role: "user",
        content: `Message ${index}`,
        content_type: "text",
        metadata_json: {},
        created_at: "2026-11-21T10:00:00Z",
      })),
      thoughts: Array.from({ length: 200 }, (_, index) => ({
        id: `t${index}`,
        task_id: "task-1",
        thought_type: "thought",
        content: `Thought ${index}`,
        metadata_json: {},
        created_at: "2026-11-21T10:00:00Z",
      })),
    });

    expect(compacted.messages).toHaveLength(60);
    expect(compacted.messages[0].content).toBe("Message 40");
    expect(compacted.thoughts).toHaveLength(120);
    expect(compacted.thoughts[0].content).toBe("Thought 80");
  });

  it("prunes stale cache entries and clears them on sign-out", () => {
    const storage = new FakeStorage();
    const now = 1_700_000_000_000;
    const sessionId = (index: number) => `session-${index}`;
    for (let index = 0; index < 10; index += 1) {
      storage.setItem(
        BLOG_STATE_CACHE_PREFIX + sessionId(index),
        serializeCachedBlogState(
          { ...state, conversation: { ...state.conversation, id: sessionId(index) } },
          now - index * 1000,
        ),
      );
    }
    storage.setItem(BLOG_STATE_CACHE_PREFIX + "broken", "not json");
    storage.setItem("insightflow.blog.session", sessionId(0));

    pruneBlogStateCache(storage, now);

    expect(storage.getItem(BLOG_STATE_CACHE_PREFIX + "broken")).toBeNull();
    expect(storage.getItem(BLOG_STATE_CACHE_PREFIX + sessionId(9))).toBeNull();
    expect(storage.getItem("insightflow.blog.session")).toBe(sessionId(0));

    clearBlogStateCache(storage);
    expect(storage.length).toBe(1);
  });

  it("round-trips cached state and rejects stale or malformed entries", () => {
    const now = 1_700_000_000_000;
    const raw = serializeCachedBlogState(state, now);

    expect(parseCachedBlogState(raw, now)).toEqual(state);
    expect(parseCachedBlogState(raw, now + BLOG_STATE_CACHE_TTL_MS)).toEqual(state);
    expect(parseCachedBlogState(raw, now + BLOG_STATE_CACHE_TTL_MS + 1)).toBeNull();
    expect(parseCachedBlogState(raw, now - 1)).toBeNull();
    expect(parseCachedBlogState(null, now)).toBeNull();
    expect(parseCachedBlogState("not json", now)).toBeNull();
    expect(BLOG_SESSION_KEY).toBe("insightflow.blog.session");
  });
});
