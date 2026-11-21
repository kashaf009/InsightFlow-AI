import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/client";
import type { BlogSession, BlogState } from "@/lib/api/blog";

import {
  BLOG_SESSION_KEY,
  BLOG_STATE_CACHE_TTL_MS,
  blogLoginRedirect,
  buildBlogBriefInput,
  deriveBlogViewState,
  isBlogUnauthorized,
  isSubmitShortcut,
  normalizeKeywords,
  parseCachedBlogState,
  resolveTargetWordCount,
  selectRestoredSession,
  shouldRefreshExpiredToken,
  serializeCachedBlogState,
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

  it("resolves fixed and custom word counts within bounds", () => {
    expect(resolveTargetWordCount("1200", "")).toBe(1200);
    expect(resolveTargetWordCount("custom", "1500")).toBe(1500);
    expect(resolveTargetWordCount("custom", "100")).toBeNull();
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

  it("allows one token refresh before a 401 becomes a sign-out", () => {
    const attempted = new Set<string>();
    expect(shouldRefreshExpiredToken("token-a", attempted)).toBe(true);
    attempted.add("token-a");
    expect(shouldRefreshExpiredToken("token-a", attempted)).toBe(false);
    expect(shouldRefreshExpiredToken("token-b", attempted)).toBe(true);
    expect(shouldRefreshExpiredToken(null, attempted)).toBe(false);
    expect(shouldRefreshExpiredToken("", attempted)).toBe(false);
  });

  it("derives the workspace view from loading, error, task, and messages", () => {
    const base = { isLoading: false, error: null, messages: [], task: null };
    expect(deriveBlogViewState({ ...base, isLoading: true })).toBe("loading");
    expect(deriveBlogViewState({ ...base, error: "Boom" })).toBe("error");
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
    expect(deriveBlogViewState({ ...base, messages: [{ id: "m1" }] })).toBe("ready");
    expect(deriveBlogViewState(base)).toBe("empty");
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
