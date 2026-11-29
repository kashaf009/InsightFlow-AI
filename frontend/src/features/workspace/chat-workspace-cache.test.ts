import { afterEach, describe, expect, it, vi } from "vitest";

import type { ChatState } from "@/lib/api/chat";

import {
  CHAT_WORKSPACE_CACHE_MAX_AGE_MS,
  CHAT_WORKSPACE_CACHE_PREFIX,
  chatWorkspaceBootstrapKey,
  chatWorkspaceCacheKey,
  chatWorkspaceIndexKey,
  clearAllChatWorkspaces,
  clearChatWorkspace,
  clearChatWorkspaceMemory,
  pruneChatWorkspace,
  readChatWorkspace,
  readChatWorkspaceBootstrap,
  updateChatDraft,
  updateChatWorkspaceSelection,
  writeChatWorkspace,
  writeChatWorkspaceBootstrap,
} from "./chat-workspace-cache";

function fakeStorage(initial: Record<string, string> = {}, limit = Infinity) {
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
      if (value.length > limit) {
        throw new DOMException("Quota exceeded", "QuotaExceededError");
      }
      data.set(key, value);
    },
  };
}

function makeState(conversationId: string, messageCount = 1): ChatState {
  return {
    conversation: {
      id: conversationId,
      project_id: "project-1",
      title: "Analysis",
      status: "active",
      created_at: "2026-11-26T10:00:00Z",
      updated_at: "2026-11-26T10:00:00Z",
    },
    messages: Array.from({ length: messageCount }, (_, index) => ({
      id: `message-${index}`,
      conversation_id: conversationId,
      role: "user" as const,
      content: `Analyze this file ${index} ${"x".repeat(400)}`,
      content_type: "text",
      metadata_json: {},
      created_at: "2026-11-26T10:00:00Z",
    })),
    uploads: [],
    active_task: null,
    thoughts: [],
    needs_human_input: false,
    human_prompt: null,
    actions: [],
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("chat workspace cache", () => {
  it("round-trips state and draft from memory and localStorage", () => {
    const scope = "user-roundtrip";
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 1_000_000;
    const options = { scope, conversationId: "conv-1", storage, now: () => now };

    writeChatWorkspace(options, makeState("conv-1"), {
      text: "Draft",
      attachmentNames: ["sales.csv"],
      updatedAt: now,
    });

    const fromMemory = readChatWorkspace(options);
    expect(fromMemory?.state.messages[0].content).toContain("Analyze this file");
    expect(fromMemory?.draft?.text).toBe("Draft");

    const key = chatWorkspaceCacheKey(scope, "conv-1");
    expect(storage.data.has(key)).toBe(true);
    clearChatWorkspaceMemory();
    const fromStorage = readChatWorkspace(options);
    expect(fromStorage?.state.messages[0].content).toContain("Analyze this file");
    expect(fromStorage?.draft?.text).toBe("Draft");
  });

  it("keeps drafts isolated across conversations for one owner", () => {
    const scope = "user-conversation-drafts";
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 1_500_000;
    const options = (conversationId: string) => ({
      scope,
      conversationId,
      storage,
      now: () => now,
    });

    writeChatWorkspace(options("conv-a"), makeState("conv-a"), {
      text: "Draft A",
      attachmentNames: ["a.csv"],
      updatedAt: now,
    });
    writeChatWorkspace(options("conv-b"), makeState("conv-b"), {
      text: "Draft B",
      attachmentNames: ["b.csv"],
      updatedAt: now,
    });

    expect(readChatWorkspace(options("conv-a"))?.draft?.text).toBe("Draft A");
    expect(readChatWorkspace(options("conv-b"))?.draft?.text).toBe("Draft B");

    clearChatWorkspace(options("conv-a"));
    expect(readChatWorkspace(options("conv-b"))?.draft?.text).toBe("Draft B");
  });

  it("isolates identical conversation ids across owner/session scopes", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 1_000_000;
    const options = (scope: string) => ({
      scope,
      conversationId: "conv-shared",
      storage,
      now: () => now,
    });

    writeChatWorkspace(options("user-a"), makeState("conv-shared"), {
      text: "Alice draft",
      attachmentNames: [],
      updatedAt: now,
    });
    writeChatWorkspace(options("user-b"), makeState("conv-shared"), {
      text: "Bob draft",
      attachmentNames: [],
      updatedAt: now,
    });

    expect(readChatWorkspace(options("user-a"))?.draft?.text).toBe("Alice draft");
    expect(readChatWorkspace(options("user-b"))?.draft?.text).toBe("Bob draft");
  });

  it("drops corrupt entries but still serves stale-but-valid ones", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 2_000_000;
    const key = chatWorkspaceCacheKey("user-stale", "conv-bad");
    storage.setItem(key, "{not-json");

    expect(
      readChatWorkspace({
        scope: "user-stale",
        conversationId: "conv-bad",
        storage,
        now: () => now,
      }),
    ).toBeNull();
    expect(storage.data.has(key)).toBe(false);

    // Older than the prune window, but reads are stale-while-revalidate.
    const staleAt = now - CHAT_WORKSPACE_CACHE_MAX_AGE_MS - 1;
    storage.setItem(
      chatWorkspaceCacheKey("user-stale", "conv-stale"),
      JSON.stringify({
        version: 3,
        cachedAt: staleAt,
        state: makeState("conv-stale"),
        draft: null,
      }),
    );
    const stale = readChatWorkspace({
      scope: "user-stale",
      conversationId: "conv-stale",
      storage,
      now: () => now,
    });
    expect(stale?.state.conversation.id).toBe("conv-stale");
  });

  it("prunes stale and over-limit entries for one scope", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 3_000_000;
    const base = {
      scope: "user-prune",
      storage,
      now: () => now,
      maxEntries: 10,
    };

    writeChatWorkspace({ ...base, conversationId: "conv-1" }, makeState("conv-1"), null);
    writeChatWorkspace({ ...base, conversationId: "conv-2" }, makeState("conv-2"), null);
    writeChatWorkspace({ ...base, conversationId: "conv-3" }, makeState("conv-3"), null);
    const indexKey = chatWorkspaceIndexKey("user-prune");
    const index = JSON.parse(storage.getItem(indexKey) ?? "[]") as {
      id: string;
      cachedAt: number;
    }[];
    storage.setItem(
      indexKey,
      JSON.stringify(
        index.map((entry) =>
          entry.id === "conv-2"
            ? { ...entry, cachedAt: now - CHAT_WORKSPACE_CACHE_MAX_AGE_MS - 1 }
            : entry,
        ),
      ),
    );
    pruneChatWorkspace({
      ...base,
      conversationId: "conv-3",
      maxEntries: 1,
    });

    expect(storage.data.has(chatWorkspaceCacheKey("user-prune", "conv-2"))).toBe(false);
    expect(storage.data.has(chatWorkspaceCacheKey("user-prune", "conv-1"))).toBe(false);
    expect(storage.data.has(chatWorkspaceCacheKey("user-prune", "conv-3"))).toBe(true);
    const finalIndex = JSON.parse(storage.getItem(indexKey) ?? "[]") as {
      id: string;
    }[];
    expect(finalIndex.map((entry) => entry.id)).toEqual(["conv-3"]);
  });

  it("preserves a draft when fresh state is written and updates it in place", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 4_000_000;
    const options = {
      scope: "user-draft",
      conversationId: "conv-draft",
      storage,
      now: () => now,
    };
    const initialDraft = {
      text: "First thought",
      attachmentNames: ["a.csv"],
      updatedAt: now,
    };

    writeChatWorkspace(options, makeState("conv-draft"), initialDraft);
    writeChatWorkspace(options, makeState("conv-draft"));
    expect(readChatWorkspace(options)?.draft).toEqual(initialDraft);

    const nextDraft = {
      text: "Revised thought",
      attachmentNames: ["a.csv", "b.csv"],
      updatedAt: now + 10,
    };
    updateChatDraft({ ...options, now: () => now + 10 }, nextDraft);
    expect(readChatWorkspace({ ...options, now: () => now + 10 })?.draft).toEqual(
      nextDraft,
    );
  });

  it("trims large snapshots instead of dropping the conversation on quota", () => {
    const storage = fakeStorage({}, 60_000);
    vi.stubGlobal("window", { localStorage: storage });
    const now = 4_500_000;
    const options = {
      scope: "user-quota",
      conversationId: "conv-quota",
      storage,
      now: () => now,
    };

    writeChatWorkspace(options, makeState("conv-quota", 200), null);
    clearChatWorkspaceMemory();

    const stored = readChatWorkspace(options);
    expect(stored).not.toBeNull();
    expect(stored?.state.conversation.id).toBe("conv-quota");
    expect(stored?.state.messages.length).toBeLessThanOrEqual(60);
    expect(stored?.state.messages.at(-1)?.id).toBe("message-199");
  });

  it("clears one conversation without touching other chats", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 5_000_000;
    const one = {
      scope: "user-clear",
      conversationId: "conv-one",
      storage,
      now: () => now,
    };
    const two = {
      scope: "user-clear",
      conversationId: "conv-two",
      storage,
      now: () => now,
    };
    writeChatWorkspace(one, makeState("conv-one"), null);
    writeChatWorkspace(two, makeState("conv-two"), null);

    clearChatWorkspace(one);

    expect(readChatWorkspace(one)).toBeNull();
    expect(readChatWorkspace(two)).not.toBeNull();
  });

  it("stores and updates the workspace bootstrap shell", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 5_500_000;
    const options = { scope: "user-bootstrap", storage, now: () => now };

    writeChatWorkspaceBootstrap(options, {
      projectId: "project-1",
      conversations: [
        {
          id: "conv-1",
          project_id: "project-1",
          title: "First",
          status: "active",
          created_at: "2026-11-26T10:00:00Z",
          updated_at: "2026-11-26T10:00:00Z",
        },
      ],
      selectedConversationId: "conv-1",
    });

    expect(storage.data.has(chatWorkspaceBootstrapKey("user-bootstrap"))).toBe(true);
    clearChatWorkspaceMemory();
    expect(readChatWorkspaceBootstrap(options)?.conversations[0].id).toBe("conv-1");

    updateChatWorkspaceSelection(options, null);
    expect(readChatWorkspaceBootstrap(options)?.selectedConversationId).toBeNull();
  });

  it("clears every cache, including legacy keys, on sign-out", () => {
    const storage = fakeStorage({
      "insightflow.chat.state.v1:legacy": "stale",
      "insightflow.chat.workspace.v2:old": "stale",
      "insightflow.chat.unrelated": "keep",
    });
    vi.stubGlobal("window", { localStorage: storage });
    const now = 6_000_000;
    writeChatWorkspace(
      {
        scope: "user-signout",
        conversationId: "conv-signout",
        storage,
        now: () => now,
      },
      makeState("conv-signout"),
      null,
    );
    writeChatWorkspaceBootstrap(
      { scope: "user-signout", storage, now: () => now },
      { projectId: "p", conversations: [], selectedConversationId: null },
    );

    clearAllChatWorkspaces();

    expect(storage.data.has(chatWorkspaceCacheKey("user-signout", "conv-signout"))).toBe(
      false,
    );
    expect(storage.data.has(chatWorkspaceIndexKey("user-signout"))).toBe(false);
    expect(storage.data.has(chatWorkspaceBootstrapKey("user-signout"))).toBe(false);
    expect(storage.data.has("insightflow.chat.state.v1:legacy")).toBe(false);
    expect(storage.data.has("insightflow.chat.workspace.v2:old")).toBe(false);
    expect(storage.data.has("insightflow.chat.unrelated")).toBe(true);
  });

  it("keeps only the newest scope entries after an explicit prune", () => {
    const storage = fakeStorage();
    vi.stubGlobal("window", { localStorage: storage });
    const now = 7_000_000;
    const base = {
      scope: "user-explicit-prune",
      storage,
      now: () => now,
      maxEntries: 1,
    };
    writeChatWorkspace({ ...base, conversationId: "old" }, makeState("old"), null);
    writeChatWorkspace(
      { ...base, conversationId: "new", now: () => now + 10 },
      makeState("new"),
      null,
    );

    pruneChatWorkspace({ ...base, conversationId: "new", now: () => now + 10 });

    expect(storage.data.has(chatWorkspaceCacheKey("user-explicit-prune", "old"))).toBe(
      false,
    );
    expect(storage.data.has(chatWorkspaceCacheKey("user-explicit-prune", "new"))).toBe(
      true,
    );
    expect(CHAT_WORKSPACE_CACHE_PREFIX).toContain("workspace");
  });
});
