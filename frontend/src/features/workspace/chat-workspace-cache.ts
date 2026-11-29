import type { ChatState, Conversation } from "@/lib/api/chat";

/**
 * Chat workspace cache v3.
 *
 * Reads never expire: a cached conversation is shown immediately and then
 * reconciled with the server in the background. Pruning is the only thing that
 * removes an entry, and it only drops entries older than the max age or beyond
 * the LRU entry budget.
 */
export const CHAT_WORKSPACE_CACHE_PREFIX = "insightflow.chat.workspace.v3:";
export const CHAT_WORKSPACE_BOOTSTRAP_PREFIX = "insightflow.chat.bootstrap.v3:";
export const CHAT_WORKSPACE_CACHE_MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;
export const CHAT_WORKSPACE_CACHE_MAX_ENTRIES = 40;

const LEGACY_STATE_CACHE_PREFIX = "insightflow.chat.state.v1:";
const LEGACY_WORKSPACE_CACHE_PREFIXES = [
  "insightflow.chat.workspace.v2:",
  "insightflow.chat.workspace.v1:",
];

/** Trim budgets used when localStorage is full. */
const QUOTA_MESSAGE_LIMIT = 60;
const QUOTA_THOUGHT_LIMIT = 80;
const QUOTA_UPLOAD_LIMIT = 20;
const QUOTA_ACTION_LIMIT = 8;

type StorageLike = Pick<Storage, "getItem" | "setItem" | "removeItem" | "key" | "length">;

export type ChatDraftSnapshot = {
  text: string;
  attachmentNames: string[];
  updatedAt: number;
};

export type CachedChatWorkspace = {
  version: 3;
  cachedAt: number;
  state: ChatState;
  draft: ChatDraftSnapshot | null;
};

export type ChatWorkspaceBootstrap = {
  version: 3;
  cachedAt: number;
  projectId: string;
  conversations: Conversation[];
  selectedConversationId: string | null;
};

export type ChatWorkspaceCacheOptions = {
  /** Non-secret owner/session identifier, for example the authenticated user id. */
  scope: string;
  conversationId: string;
  storage?: StorageLike | null;
  now?: () => number;
  maxEntries?: number;
};

export type ChatWorkspaceBootstrapOptions = {
  scope: string;
  storage?: StorageLike | null;
  now?: () => number;
};

type CacheIndexEntry = { id: string; cachedAt: number };

const memory = new Map<string, CachedChatWorkspace>();
const bootstrapMemory = new Map<string, ChatWorkspaceBootstrap>();

function resolveStorage(options: { storage?: StorageLike | null }): StorageLike | null {
  if (options.storage !== undefined) return options.storage;
  if (typeof window === "undefined") return null;
  return window.localStorage;
}

function nowValue(options: { now?: () => number }): number {
  return options.now ? options.now() : Date.now();
}

export function chatWorkspaceCacheKey(scope: string, conversationId: string): string {
  return `${CHAT_WORKSPACE_CACHE_PREFIX}${encodeURIComponent(scope)}:${encodeURIComponent(conversationId)}`;
}

export function chatWorkspaceIndexKey(scope: string): string {
  return `${CHAT_WORKSPACE_CACHE_PREFIX}index:${encodeURIComponent(scope)}`;
}

export function chatWorkspaceBootstrapKey(scope: string): string {
  return `${CHAT_WORKSPACE_BOOTSTRAP_PREFIX}${encodeURIComponent(scope)}`;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object");
}

function isConversation(value: unknown): value is Conversation {
  if (!isObject(value)) return false;
  return (
    typeof value.id === "string" &&
    typeof value.project_id === "string" &&
    (value.title === null || typeof value.title === "string") &&
    typeof value.status === "string" &&
    typeof value.created_at === "string" &&
    typeof value.updated_at === "string"
  );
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
    value.version === 3 &&
    typeof value.cachedAt === "number" &&
    Number.isFinite(value.cachedAt) &&
    isChatState(value.state, conversationId) &&
    (value.draft === null || isDraft(value.draft))
  );
}

function isBootstrap(value: unknown): value is ChatWorkspaceBootstrap {
  if (!isObject(value)) return false;
  return (
    value.version === 3 &&
    typeof value.cachedAt === "number" &&
    Number.isFinite(value.cachedAt) &&
    typeof value.projectId === "string" &&
    Array.isArray(value.conversations) &&
    value.conversations.every(isConversation) &&
    (value.selectedConversationId === null ||
      typeof value.selectedConversationId === "string")
  );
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

/**
 * Read one cached workspace. Entries never expire on read: a stale-but-valid
 * snapshot renders immediately while the network request reconciles it.
 */
function readEntry(
  options: ChatWorkspaceCacheOptions,
  storage: StorageLike | null,
): CachedChatWorkspace | null {
  const key = chatWorkspaceCacheKey(options.scope, options.conversationId);
  const cached = memory.get(key);
  if (cached) return cached;
  if (!storage) return null;

  try {
    const raw = storage.getItem(key);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isCachedWorkspace(parsed, options.conversationId)) {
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

function trimStateForQuota(state: ChatState): ChatState {
  return {
    ...state,
    messages: state.messages.slice(-QUOTA_MESSAGE_LIMIT),
    thoughts: state.thoughts.slice(-QUOTA_THOUGHT_LIMIT),
    uploads: state.uploads.slice(-QUOTA_UPLOAD_LIMIT),
    actions: state.actions.slice(-QUOTA_ACTION_LIMIT),
  };
}

function persistEntry(
  options: ChatWorkspaceCacheOptions,
  storage: StorageLike | null,
  entry: CachedChatWorkspace,
): void {
  if (!storage) return;
  const key = chatWorkspaceCacheKey(options.scope, options.conversationId);
  try {
    storage.setItem(key, JSON.stringify(entry));
    return;
  } catch {
    // Fall through to a trimmed snapshot; large thought timelines are the
    // usual cause of a quota error.
  }
  const trimmed: CachedChatWorkspace = {
    ...entry,
    state: trimStateForQuota(entry.state),
  };
  try {
    storage.setItem(key, JSON.stringify(trimmed));
    memory.set(key, trimmed);
    return;
  } catch {
    // Still full: drop the oldest other conversations and retry once.
  }
  const oldest = readIndex(options, storage)
    .filter((item) => item.id !== options.conversationId)
    .sort((a, b) => a.cachedAt - b.cachedAt);
  for (const candidate of oldest) {
    removeEntry(options, storage, candidate.id);
    try {
      storage.setItem(key, JSON.stringify(trimmed));
      memory.set(key, trimmed);
      return;
    } catch {
      // Keep dropping until the write fits or nothing is left.
    }
  }
}

/** Read one cached workspace, including its composer draft. */
export function readChatWorkspace(
  options: ChatWorkspaceCacheOptions,
): CachedChatWorkspace | null {
  return readEntry(options, resolveStorage(options));
}

/** Store one workspace cache entry. An omitted draft preserves the prior draft. */
export function writeChatWorkspace(
  options: ChatWorkspaceCacheOptions,
  state: ChatState,
  draft?: ChatDraftSnapshot | null,
): CachedChatWorkspace | null {
  const storage = resolveStorage(options);
  const now = nowValue(options);
  const previous = readEntry(options, storage);
  const entry: CachedChatWorkspace = {
    version: 3,
    cachedAt: now,
    state,
    draft: draft === undefined ? (previous?.draft ?? null) : draft,
  };
  memory.set(chatWorkspaceCacheKey(options.scope, options.conversationId), entry);
  persistEntry(options, storage, entry);

  if (storage) {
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
  const existing = readEntry(options, storage);
  if (!existing) return null;
  const entry: CachedChatWorkspace = {
    ...existing,
    cachedAt: now,
    draft,
  };
  memory.set(chatWorkspaceCacheKey(options.scope, options.conversationId), entry);
  persistEntry(options, storage, entry);
  if (storage) {
    const entries = readIndex(options, storage)
      .filter((item) => item.id !== options.conversationId)
      .concat({ id: options.conversationId, cachedAt: now });
    writeIndex(options, storage, entries);
  }
  return entry;
}

/** Read the cached workspace shell so the first paint never waits on the network. */
export function readChatWorkspaceBootstrap(
  options: ChatWorkspaceBootstrapOptions,
): ChatWorkspaceBootstrap | null {
  const key = chatWorkspaceBootstrapKey(options.scope);
  const cached = bootstrapMemory.get(key);
  if (cached) return cached;
  const storage = resolveStorage(options);
  if (!storage) return null;
  try {
    const raw = storage.getItem(key);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isBootstrap(parsed)) {
      storage.removeItem(key);
      return null;
    }
    bootstrapMemory.set(key, parsed);
    return parsed;
  } catch {
    try {
      storage.removeItem(key);
    } catch {
      // Ignore storage errors.
    }
    return null;
  }
}

/** Persist the workspace shell (project, conversation list, selection). */
export function writeChatWorkspaceBootstrap(
  options: ChatWorkspaceBootstrapOptions,
  bootstrap: Omit<ChatWorkspaceBootstrap, "version" | "cachedAt">,
): ChatWorkspaceBootstrap {
  const entry: ChatWorkspaceBootstrap = {
    version: 3,
    cachedAt: nowValue(options),
    ...bootstrap,
  };
  const key = chatWorkspaceBootstrapKey(options.scope);
  bootstrapMemory.set(key, entry);
  const storage = resolveStorage(options);
  if (storage) {
    try {
      storage.setItem(key, JSON.stringify(entry));
    } catch {
      // Best-effort; the in-memory copy still serves this session.
    }
  }
  return entry;
}

/** Update only the selected conversation in the bootstrap cache. */
export function updateChatWorkspaceSelection(
  options: ChatWorkspaceBootstrapOptions,
  selectedConversationId: string | null,
): ChatWorkspaceBootstrap | null {
  const existing = readChatWorkspaceBootstrap(options);
  if (!existing) return null;
  return writeChatWorkspaceBootstrap(options, {
    projectId: existing.projectId,
    conversations: existing.conversations,
    selectedConversationId,
  });
}

/** Drop expired and over-limit entries for one owner/session scope. */
export function pruneChatWorkspace(options: ChatWorkspaceCacheOptions): void {
  const storage = resolveStorage(options);
  const now = nowValue(options);
  const maxEntries = options.maxEntries ?? CHAT_WORKSPACE_CACHE_MAX_ENTRIES;
  const entries = readIndex(options, storage)
    .filter(
      (entry) =>
        entry.cachedAt <= now && now - entry.cachedAt <= CHAT_WORKSPACE_CACHE_MAX_AGE_MS,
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
  bootstrapMemory.clear();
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
  bootstrapMemory.clear();
  if (typeof window === "undefined") return;
  try {
    const keys: string[] = [];
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index);
      if (
        key &&
        (key.startsWith(CHAT_WORKSPACE_CACHE_PREFIX) ||
          key.startsWith(CHAT_WORKSPACE_BOOTSTRAP_PREFIX) ||
          key.startsWith(LEGACY_STATE_CACHE_PREFIX) ||
          LEGACY_WORKSPACE_CACHE_PREFIXES.some((prefix) => key.startsWith(prefix)))
      ) {
        keys.push(key);
      }
    }
    for (const key of keys) window.localStorage.removeItem(key);
  } catch {
    // Ignore storage errors.
  }
}
