import type { BlogSession, BlogState } from "@/lib/api/blog";

export const BLOG_WORKSPACE_CACHE_PREFIX = "insightflow.blog.workspace.v2:";
export const BLOG_WORKSPACE_BOOTSTRAP_PREFIX = "insightflow.blog.bootstrap.v2:";
export const BLOG_WORKSPACE_CACHE_MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;
export const BLOG_WORKSPACE_CACHE_MAX_ENTRIES = 40;

const LEGACY_STATE_CACHE_PREFIX = "insightflow.blog.state.v1:";

const QUOTA_MESSAGE_LIMIT = 60;
const QUOTA_THOUGHT_LIMIT = 120;
const QUOTA_DOCUMENT_LIMIT = 20;

type StorageLike = Pick<Storage, "getItem" | "setItem" | "removeItem" | "key" | "length">;

export type CachedBlogWorkspace = {
  version: 2;
  cachedAt: number;
  state: BlogState;
};

export type BlogWorkspaceBootstrap = {
  version: 2;
  cachedAt: number;
  projectId: string;
  sessions: BlogSession[];
  selectedSessionId: string | null;
};

export type BlogWorkspaceCacheOptions = {
  scope: string;
  sessionId: string;
  storage?: StorageLike | null;
  now?: () => number;
  maxEntries?: number;
};

export type BlogWorkspaceBootstrapOptions = {
  scope: string;
  storage?: StorageLike | null;
  now?: () => number;
};

type CacheIndexEntry = { id: string; cachedAt: number };

const memory = new Map<string, CachedBlogWorkspace>();
const bootstrapMemory = new Map<string, BlogWorkspaceBootstrap>();

function resolveStorage(options: { storage?: StorageLike | null }): StorageLike | null {
  if (options.storage !== undefined) return options.storage;
  if (typeof window === "undefined") return null;
  return window.localStorage;
}

function nowValue(options: { now?: () => number }): number {
  return options.now ? options.now() : Date.now();
}

export function blogWorkspaceCacheKey(scope: string, sessionId: string): string {
  return `${BLOG_WORKSPACE_CACHE_PREFIX}${encodeURIComponent(scope)}:${encodeURIComponent(sessionId)}`;
}

export function blogWorkspaceIndexKey(scope: string): string {
  return `${BLOG_WORKSPACE_CACHE_PREFIX}index:${encodeURIComponent(scope)}`;
}

export function blogWorkspaceBootstrapKey(scope: string): string {
  return `${BLOG_WORKSPACE_BOOTSTRAP_PREFIX}${encodeURIComponent(scope)}`;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object");
}

function isSession(value: unknown): value is BlogSession {
  if (!isObject(value)) return false;
  return (
    typeof value.id === "string" &&
    typeof value.project_id === "string" &&
    (value.title === null || typeof value.title === "string") &&
    typeof value.status === "string" &&
    typeof value.surface === "string" &&
    typeof value.created_at === "string" &&
    typeof value.updated_at === "string"
  );
}

function isBlogState(value: unknown, sessionId: string): value is BlogState {
  if (!isObject(value)) return false;
  const conversation = value.conversation;
  if (!isObject(conversation) || conversation.id !== sessionId) return false;
  return (
    Array.isArray(value.messages) &&
    Array.isArray(value.thoughts) &&
    Array.isArray(value.documents) &&
    (value.active_task === null || isObject(value.active_task)) &&
    (value.active_document_id === null || typeof value.active_document_id === "string") &&
    typeof value.is_generating === "boolean"
  );
}

function isCachedWorkspace(
  value: unknown,
  sessionId: string,
): value is CachedBlogWorkspace {
  if (!isObject(value)) return false;
  return (
    value.version === 2 &&
    typeof value.cachedAt === "number" &&
    Number.isFinite(value.cachedAt) &&
    isBlogState(value.state, sessionId)
  );
}

function isBootstrap(value: unknown): value is BlogWorkspaceBootstrap {
  if (!isObject(value)) return false;
  return (
    value.version === 2 &&
    typeof value.cachedAt === "number" &&
    Number.isFinite(value.cachedAt) &&
    typeof value.projectId === "string" &&
    Array.isArray(value.sessions) &&
    value.sessions.every(isSession) &&
    (value.selectedSessionId === null || typeof value.selectedSessionId === "string")
  );
}

function readIndex(options: BlogWorkspaceCacheOptions, storage: StorageLike | null) {
  if (!storage) return [] as CacheIndexEntry[];
  try {
    const raw = storage.getItem(blogWorkspaceIndexKey(options.scope));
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
  options: BlogWorkspaceCacheOptions,
  storage: StorageLike | null,
  entries: CacheIndexEntry[],
): void {
  if (!storage) return;
  try {
    storage.setItem(blogWorkspaceIndexKey(options.scope), JSON.stringify(entries));
  } catch {
    // Cache is best-effort.
  }
}

function removeEntry(
  options: BlogWorkspaceCacheOptions,
  storage: StorageLike | null,
  sessionId: string,
): void {
  memory.delete(blogWorkspaceCacheKey(options.scope, sessionId));
  if (!storage) return;
  try {
    storage.removeItem(blogWorkspaceCacheKey(options.scope, sessionId));
  } catch {
    // Ignore storage errors.
  }
  writeIndex(
    options,
    storage,
    readIndex(options, storage).filter((entry) => entry.id !== sessionId),
  );
}

function readEntry(
  options: BlogWorkspaceCacheOptions,
  storage: StorageLike | null,
): CachedBlogWorkspace | null {
  const key = blogWorkspaceCacheKey(options.scope, options.sessionId);
  const cached = memory.get(key);
  if (cached) return cached;
  if (!storage) return null;
  try {
    const raw = storage.getItem(key);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isCachedWorkspace(parsed, options.sessionId)) {
      removeEntry(options, storage, options.sessionId);
      return null;
    }
    memory.set(key, parsed);
    return parsed;
  } catch {
    removeEntry(options, storage, options.sessionId);
    return null;
  }
}

export function trimBlogStateForQuota(state: BlogState): BlogState {
  return {
    ...state,
    messages: state.messages.slice(-QUOTA_MESSAGE_LIMIT),
    thoughts: state.thoughts.slice(-QUOTA_THOUGHT_LIMIT),
    documents: state.documents.slice(-QUOTA_DOCUMENT_LIMIT),
  };
}

function persistEntry(
  options: BlogWorkspaceCacheOptions,
  storage: StorageLike | null,
  entry: CachedBlogWorkspace,
): void {
  if (!storage) return;
  const key = blogWorkspaceCacheKey(options.scope, options.sessionId);
  try {
    storage.setItem(key, JSON.stringify(entry));
    return;
  } catch {
    // Fall through to trimmed snapshot.
  }
  const trimmed: CachedBlogWorkspace = {
    ...entry,
    state: trimBlogStateForQuota(entry.state),
  };
  try {
    storage.setItem(key, JSON.stringify(trimmed));
    memory.set(key, trimmed);
    return;
  } catch {
    // Drop oldest and retry.
  }
  const oldest = readIndex(options, storage)
    .filter((item) => item.id !== options.sessionId)
    .sort((a, b) => a.cachedAt - b.cachedAt);
  for (const candidate of oldest) {
    removeEntry(options, storage, candidate.id);
    try {
      storage.setItem(key, JSON.stringify(trimmed));
      memory.set(key, trimmed);
      return;
    } catch {
      // Keep dropping.
    }
  }
}

export function readBlogWorkspace(
  options: BlogWorkspaceCacheOptions,
): CachedBlogWorkspace | null {
  return readEntry(options, resolveStorage(options));
}

export function writeBlogWorkspace(
  options: BlogWorkspaceCacheOptions,
  state: BlogState,
): CachedBlogWorkspace | null {
  const storage = resolveStorage(options);
  const now = nowValue(options);
  const entry: CachedBlogWorkspace = { version: 2, cachedAt: now, state };
  memory.set(blogWorkspaceCacheKey(options.scope, options.sessionId), entry);
  persistEntry(options, storage, entry);
  if (storage) {
    const entries = readIndex(options, storage)
      .filter((item) => item.id !== options.sessionId)
      .concat({ id: options.sessionId, cachedAt: now });
    writeIndex(options, storage, entries);
    pruneBlogWorkspace(options);
  }
  return entry;
}

export function readBlogWorkspaceBootstrap(
  options: BlogWorkspaceBootstrapOptions,
): BlogWorkspaceBootstrap | null {
  const key = blogWorkspaceBootstrapKey(options.scope);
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
      // Ignore.
    }
    return null;
  }
}

export function writeBlogWorkspaceBootstrap(
  options: BlogWorkspaceBootstrapOptions,
  bootstrap: Omit<BlogWorkspaceBootstrap, "version" | "cachedAt">,
): BlogWorkspaceBootstrap {
  const entry: BlogWorkspaceBootstrap = {
    version: 2,
    cachedAt: nowValue(options),
    ...bootstrap,
  };
  bootstrapMemory.set(blogWorkspaceBootstrapKey(options.scope), entry);
  const storage = resolveStorage(options);
  if (storage) {
    try {
      storage.setItem(blogWorkspaceBootstrapKey(options.scope), JSON.stringify(entry));
    } catch {
      // Best-effort.
    }
  }
  return entry;
}

export function pruneBlogWorkspace(options: BlogWorkspaceCacheOptions): void {
  const storage = resolveStorage(options);
  const now = nowValue(options);
  const maxEntries = options.maxEntries ?? BLOG_WORKSPACE_CACHE_MAX_ENTRIES;
  const entries = readIndex(options, storage)
    .filter(
      (entry) =>
        entry.cachedAt <= now && now - entry.cachedAt <= BLOG_WORKSPACE_CACHE_MAX_AGE_MS,
    )
    .sort((a, b) => {
      if (a.cachedAt !== b.cachedAt) return b.cachedAt - a.cachedAt;
      if (a.id === options.sessionId) return -1;
      if (b.id === options.sessionId) return 1;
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

export function clearBlogWorkspaceMemory(): void {
  memory.clear();
  bootstrapMemory.clear();
}

export function clearBlogWorkspace(options: BlogWorkspaceCacheOptions): void {
  removeEntry(options, resolveStorage(options), options.sessionId);
}

export function clearAllBlogWorkspaces(): void {
  memory.clear();
  bootstrapMemory.clear();
  if (typeof window === "undefined") return;
  try {
    const keys: string[] = [];
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index);
      if (
        key &&
        (key.startsWith(BLOG_WORKSPACE_CACHE_PREFIX) ||
          key.startsWith(BLOG_WORKSPACE_BOOTSTRAP_PREFIX) ||
          key.startsWith(LEGACY_STATE_CACHE_PREFIX))
      ) {
        keys.push(key);
      }
    }
    for (const key of keys) window.localStorage.removeItem(key);
  } catch {
    // Ignore storage errors.
  }
}
