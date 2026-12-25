import { afterEach, describe, expect, it, vi } from "vitest";

import type { BlogState } from "@/lib/api/blog";

import {
  BLOG_WORKSPACE_CACHE_MAX_AGE_MS,
  blogWorkspaceBootstrapKey,
  blogWorkspaceCacheKey,
  clearAllBlogWorkspaces,
  clearBlogWorkspace,
  pruneBlogWorkspace,
  readBlogWorkspace,
  readBlogWorkspaceBootstrap,
  trimBlogStateForQuota,
  writeBlogWorkspace,
  writeBlogWorkspaceBootstrap,
} from "./blog-workspace-cache";

function makeState(id: string, messages = 1, thoughts = 1): BlogState {
  return {
    conversation: {
      id,
      project_id: "p1",
      title: "T",
      status: "active",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
    messages: Array.from({ length: messages }, (_, i) => ({
      id: `m-${i}`,
      conversation_id: id,
      role: "user",
      content: `msg ${i}`,
      content_type: "text",
      metadata_json: {},
      created_at: "2026-01-01T00:00:00Z",
    })),
    active_task: null,
    thoughts: Array.from({ length: thoughts }, (_, i) => ({
      id: `t-${i}`,
      task_id: "task-1",
      thought_type: "thought",
      content: `thought ${i}`,
      metadata_json: {},
      created_at: "2026-01-01T00:00:00Z",
    })),
    documents: [],
    active_document_id: null,
    is_generating: false,
  };
}

function fakeStorage(seed: Record<string, string> = {}) {
  const map = new Map<string, string>(Object.entries(seed));
  return {
    get length() {
      return map.size;
    },
    clear: () => map.clear(),
    getItem: (key: string) => map.get(key) ?? null,
    key: (index: number) => Array.from(map.keys())[index] ?? null,
    removeItem: (key: string) => {
      map.delete(key);
    },
    setItem: (key: string, value: string) => {
      map.set(key, value);
    },
  };
}

afterEach(() => {
  clearAllBlogWorkspaces();
  vi.unstubAllGlobals();
});

describe("blog workspace cache v2", () => {
  it("writes and reads session state without read expiry", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 1_000;
    writeBlogWorkspace(
      { scope: "u1", sessionId: "s1", storage, now: () => now },
      makeState("s1"),
    );
    const cached = readBlogWorkspace({
      scope: "u1",
      sessionId: "s1",
      storage,
      now: () => now + BLOG_WORKSPACE_CACHE_MAX_AGE_MS + 1,
    });
    expect(cached?.state.conversation.id).toBe("s1");
  });

  it("trims large state for quota safety", () => {
    const trimmed = trimBlogStateForQuota(makeState("s1", 200, 200));
    expect(trimmed.messages).toHaveLength(60);
    expect(trimmed.thoughts).toHaveLength(120);
  });

  it("prunes over max entries by age", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    writeBlogWorkspace(
      { scope: "u1", sessionId: "s1", storage, now: () => 1 },
      makeState("s1"),
    );
    writeBlogWorkspace(
      { scope: "u1", sessionId: "s2", storage, now: () => 2 },
      makeState("s2"),
    );
    pruneBlogWorkspace({
      scope: "u1",
      sessionId: "s2",
      storage,
      now: () => 2,
      maxEntries: 1,
    });
    expect(readBlogWorkspace({ scope: "u1", sessionId: "s1", storage })).toBeNull();
    expect(
      readBlogWorkspace({ scope: "u1", sessionId: "s2", storage })?.state.conversation.id,
    ).toBe("s2");
  });

  it("reads/writes bootstrap shell", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    writeBlogWorkspaceBootstrap(
      { scope: "u1", storage, now: () => 10 },
      {
        projectId: "p1",
        sessions: [
          {
            id: "s1",
            project_id: "p1",
            title: "A",
            status: "active",
            surface: "blog",
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          },
        ],
        selectedSessionId: "s1",
      },
    );
    expect(readBlogWorkspaceBootstrap({ scope: "u1", storage })?.selectedSessionId).toBe(
      "s1",
    );
  });

  it("clears session and all caches", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    writeBlogWorkspace(
      { scope: "u1", sessionId: "s1", storage, now: () => 1 },
      makeState("s1"),
    );
    writeBlogWorkspaceBootstrap(
      { scope: "u1", storage, now: () => 1 },
      { projectId: "p1", sessions: [], selectedSessionId: null },
    );
    expect(storage.getItem(blogWorkspaceCacheKey("u1", "s1"))).not.toBeNull();
    expect(storage.getItem(blogWorkspaceBootstrapKey("u1"))).not.toBeNull();
    clearBlogWorkspace({ scope: "u1", sessionId: "s1", storage });
    expect(storage.getItem(blogWorkspaceCacheKey("u1", "s1"))).toBeNull();
    clearAllBlogWorkspaces();
    expect(storage.getItem(blogWorkspaceBootstrapKey("u1"))).toBeNull();
  });
});
