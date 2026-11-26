import type { ChatState } from "@/lib/api/chat";

export const CHAT_WORKSPACE_CACHE_PREFIX = "insightflow.chat.workspace.v2:";
export const CHAT_WORKSPACE_CACHE_TTL_MS = 10 * 60 * 1000;
export const CHAT_WORKSPACE_CACHE_MAX_ENTRIES = 12;

const LEGACY_STATE_CACHE_PREFIX = "insightflow.chat.state.v1:";

type StorageLike = Pick<Storage, "getItem" | "setItem" | "removeItem" | "key" | "length">;

export type ChatDraftSnapshot = {
  text: string;
  attachmentNames: string[];
  updatedAt: number;
};

export type CachedChatWorkspace = {
  version: 2;
  cachedAt: number;
  state: ChatState;
  draft: ChatDraftSnapshot | null;
};

export type ChatWorkspaceCacheOptions = {
  /** Non-secret owner/session identifier, for example the authenticated user id. */
  scope: string;
  conversationId: string;
  storage?: StorageLike | null;
  now?: () => number;
  maxEntries?: number;
};

type CacheIndexEntry = { id: string; cachedAt: number };

const memory = new Map<string, CachedChatWorkspace>();

function resolveStorage(options: ChatWorkspaceCacheOptions): StorageLike | null {
  if (options.storage !== undefined) return options.storage;
  if (typeof window === "undefined") return null;
  return window.localStorage;
}

function nowValue(options: ChatWorkspaceCacheOptions): number {
  return options.now ? options.now() : Date.now();
}

export function chatWorkspaceCacheKey(scope: string, conversationId: string): string {
  return `${CHAT_WORKSPACE_CACHE_PREFIX}${encodeURIComponent(scope)}:${encodeURIComponent(conversationId)}`;
}

export function chatWorkspaceIndexKey(scope: string): string {
  return `${CHAT_WORKSPACE_CACHE_PREFIX}index:${encodeURIComponent(scope)}`;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object");
}

function isChatState(value: unknown, conversationId: string): value is ChatState {
  if (!isObject(value)) return false;
  const conversation = value.conversation;
  if (!isObject(conversation) || conversation.id !== conversationId) return false;
  return (
    Array.isArray(value.messages) &&
    Array.isArray(value.uploads) &&
    Array.isArray(value.thoughts) &&
    Array.isArray(value.actions) &&
    (value.active_task === null || isObject(value.active_task)) &&
    typeof value.needs_human_input === "boolean" &&
    (value.human_prompt === null || typeof value.human_prompt === "string")
  );
}

function isDraft(value: unknown): value is ChatDraftSnapshot {
  if (!isObject(value)) return false;
  return (
    typeof value.text === "string" &&
    Array.isArray(value.attachmentNames) &&
    value.attachmentNames.every((name) => typeof name === "string") &&
    typeof value.updatedAt === "number" &&
    Number.isFinite(value.updatedAt)
  );
}

function isCachedWorkspace(
  value: unknown,
  conversationId: string,
): value is CachedChatWorkspace {
  if (!isObject(value)) return false;
  return (
    value.version === 2 &&
    typeof value.cachedAt === "number" &&
    Number.isFinite(value.cachedAt) &&
    isChatState(value.state, conversationId) &&
    (value.draft === null || isDraft(value.draft))
  );
}

function isFresh(entry: CachedChatWorkspace, now: number): boolean {
  return entry.cachedAt <= now && now - entry.cachedAt <= CHAT_WORKSPACE_CACHE_TTL_MS;
}

function readIndex(options: ChatWorkspaceCacheOptions, storage: StorageLike | null) {
  if (!storage) return [];
  try {
    const raw = storage.getItem(chatWorkspaceIndexKey(options.scope));
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is CacheIndexEntry =>
        isObject(item) &&
        typeof item.id === "string" &&
        typeof item.cachedAt === "number" &&
        Number.isFinite(item.cachedAt),
    );
  } catch {
    return [];
  }
}

function writeIndex(
  options: ChatWorkspaceCacheOptions,
  storage: StorageLike | null,
  entries: CacheIndexEntry[],
): void {
  if (!storage) return;
  try {
    storage.setItem(chatWorkspaceIndexKey(options.scope), JSON.stringify(entries));
  } catch {
    // Cache is best-effort; a quota error must not block the workspace.
  }
}

function removeEntry(
  options: ChatWorkspaceCacheOptions,
  storage: StorageLike | null,
  conversationId: string,
): void {
  memory.delete(chatWorkspaceCacheKey(options.scope, conversationId));
  if (!storage) return;
  try {
    storage.removeItem(chatWorkspaceCacheKey(options.scope, conversationId));
  } catch {
    // Ignore storage errors.
  }
  const remaining = readIndex(options, storage).filter(
    (entry) => entry.id !== conversationId,
  );
  writeIndex(options, storage, remaining);
}

function readEntry(
  options: ChatWorkspaceCacheOptions,
  storage: StorageLike | null,
  now: number,
): CachedChatWorkspace | null {
  const key = chatWorkspaceCacheKey(options.scope, options.conversationId);
  const cached = memory.get(key);
  if (cached && isFresh(cached, now)) return cached;
  if (cached) memory.delete(key);
  if (!storage) return null;

  try {
    const raw = storage.getItem(key);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isCachedWorkspace(parsed, options.conversationId) || !isFresh(parsed, now)) {
      removeEntry(options, storage, options.conversationId);
      return null;
    }
    memory.set(key, parsed);
    return parsed;
  } catch {
    removeEntry(options, storage, options.conversationId);
    return null;
  }
}

/** Read one fresh workspace cache entry, including its composer draft. */
export function readChatWorkspace(
  options: ChatWorkspaceCacheOptions,
): CachedChatWorkspace | null {
  return readEntry(options, resolveStorage(options), nowValue(options));
}

/** Store one workspace cache entry. An omitted draft preserves the prior draft. */
export function writeChatWorkspace(
  options: ChatWorkspaceCacheOptions,
  state: ChatState,
  draft?: ChatDraftSnapshot | null,
): CachedChatWorkspace | null {
  const storage = resolveStorage(options);
  const now = nowValue(options);
  const previous = readEntry(options, storage, now);
  const entry: CachedChatWorkspace = {
    version: 2,
    cachedAt: now,
    state,
    draft: draft === undefined ? (previous?.draft ?? null) : draft,
  };
  const key = chatWorkspaceCacheKey(options.scope, options.conversationId);
  memory.set(key, entry);

  if (storage) {
    try {
      storage.setItem(key, JSON.stringify(entry));
    } catch {
      // Memory still serves the current session when storage is full.
    }
    const entries = readIndex(options, storage)
      .filter((item) => item.id !== options.conversationId)
      .concat({ id: options.conversationId, cachedAt: now });
    writeIndex(options, storage, entries);
    pruneChatWorkspace(options);
  }
  return entry;
}

/** Update only the draft of an existing cache entry. */
export function updateChatDraft(
  options: ChatWorkspaceCacheOptions,
  draft: ChatDraftSnapshot,
): CachedChatWorkspace | null {
  const storage = resolveStorage(options);
  const now = nowValue(options);
  const existing = readEntry(options, storage, now);
  if (!existing) return null;
  const entry: CachedChatWorkspace = {
    ...existing,
    cachedAt: now,
    draft,
  };
  memory.set(chatWorkspaceCacheKey(options.scope, options.conversationId), entry);
  if (storage) {
    try {
      storage.setItem(
        chatWorkspaceCacheKey(options.scope, options.conversationId),
        JSON.stringify(entry),
      );
    } catch {
      // Ignore quota errors; memory keeps the newest draft.
    }
    const entries = readIndex(options, storage)
      .filter((item) => item.id !== options.conversationId)
      .concat({ id: options.conversationId, cachedAt: now });
    writeIndex(options, storage, entries);
  }
  return entry;
}

/** Drop stale and over-limit entries for one owner/session scope. */
export function pruneChatWorkspace(options: ChatWorkspaceCacheOptions): void {
  const storage = resolveStorage(options);
  const now = nowValue(options);
  const maxEntries = options.maxEntries ?? CHAT_WORKSPACE_CACHE_MAX_ENTRIES;
  const entries = readIndex(options, storage)
    .filter(
      (entry) =>
        entry.cachedAt <= now && now - entry.cachedAt <= CHAT_WORKSPACE_CACHE_TTL_MS,
    )
    .sort((a, b) => {
      if (a.cachedAt !== b.cachedAt) return b.cachedAt - a.cachedAt;
      // Keep the conversation being written when timestamps tie.
      if (a.id === options.conversationId) return -1;
      if (b.id === options.conversationId) return 1;
      return 0;
    });

  for (const stale of readIndex(options, storage)) {
    if (!entries.some((entry) => entry.id === stale.id)) {
      removeEntry(options, storage, stale.id);
    }
  }
  for (const overflow of entries.slice(maxEntries)) {
    removeEntry(options, storage, overflow.id);
  }
  writeIndex(options, storage, entries.slice(0, maxEntries));
}

/** Drop in-memory cache copies without touching localStorage. */
export function clearChatWorkspaceMemory(): void {
  memory.clear();
}

/** Remove one conversation's cached workspace and draft. */
export function clearChatWorkspace(options: ChatWorkspaceCacheOptions): void {
  const storage = resolveStorage(options);
  removeEntry(options, storage, options.conversationId);
}

/** Remove every chat workspace cache entry when the user signs out. */
export function clearAllChatWorkspaces(): void {
  for (const key of Array.from(memory.keys())) {
    if (key.startsWith(CHAT_WORKSPACE_CACHE_PREFIX)) memory.delete(key);
  }
  if (typeof window === "undefined") return;
  try {
    const keys: string[] = [];
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index);
      if (
        key?.startsWith(CHAT_WORKSPACE_CACHE_PREFIX) ||
        key?.startsWith(LEGACY_STATE_CACHE_PREFIX)
      ) {
        keys.push(key);
      }
    }
    for (const key of keys) window.localStorage.removeItem(key);
  } catch {
    // Ignore storage errors.
  }
}
