import { ApiError } from "@/lib/api/client";
import type {
  BlogBriefInput,
  BlogDocumentSummary,
  BlogResearchMode,
  BlogSession,
  BlogState,
  BlogTaskSnapshot,
  BlogTone,
} from "@/lib/api/blog";

export const BLOG_SESSION_KEY = "insightflow.blog.session";
export const BLOG_STATE_CACHE_PREFIX = "insightflow.blog.state.v1:";
export const BLOG_STATE_CACHE_TTL_MS = 10 * 60 * 1000;
const BLOG_STATE_CACHE_MAX_ENTRIES = 8;
const BLOG_STATE_CACHE_MESSAGE_LIMIT = 60;
const BLOG_STATE_CACHE_THOUGHT_LIMIT = 120;

export const BLOG_TONE_OPTIONS: Array<{ value: BlogTone; label: string }> = [
  { value: "practical", label: "Practical" },
  { value: "analytical", label: "Analytical" },
  { value: "conversational", label: "Conversational" },
  { value: "authoritative", label: "Authoritative" },
  { value: "storytelling", label: "Storytelling" },
];

export const BLOG_LENGTH_OPTIONS = [
  { value: "600", label: "Quick read · 600 words" },
  { value: "1200", label: "Standard · 1,200 words" },
  { value: "1800", label: "In depth · 1,800 words" },
  { value: "2500", label: "Long form · 2,500 words" },
  { value: "custom", label: "Custom length" },
] as const;

export type BlogLengthSelection = (typeof BLOG_LENGTH_OPTIONS)[number]["value"];

export const BLOG_RESEARCH_OPTIONS: Array<{
  value: BlogResearchMode;
  label: string;
}> = [
  { value: "auto", label: "Auto" },
  { value: "always", label: "Always research" },
  { value: "never", label: "Direct" },
];

export const BLOG_IMAGE_OPTIONS: Array<{
  value: "auto" | "always" | "never";
  label: string;
}> = [
  { value: "auto", label: "Auto" },
  { value: "always", label: "Include images" },
  { value: "never", label: "Text only" },
];

export const BLOG_EXAMPLE_BRIEFS = [
  "Write a detailed, speculative blog on what GPT-6 Astra could mean for AI agents and everyday work.",
  "Explain the Transformer architecture behind modern AI, from attention to training, in plain English.",
  "Write a timeless guide to the Apollo moon landing and why it still matters for science and engineering.",
] as const;

/** Restore the last session, falling back to the most recently updated one. */
export function selectRestoredSession(
  sessions: BlogSession[],
  storedId: string | null,
): BlogSession | null {
  return (
    sessions.find((session) => session.id === storedId) ??
    [...sessions].sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0] ??
    null
  );
}

const OPTIMISTIC_BLOG_SESSION_PREFIX = "optimistic-blog-session-";

/** Build the temporary sidebar entry shown while the create request is in flight. */
export function createOptimisticBlogSession(
  projectId: string,
  token: number,
  now: string = new Date().toISOString(),
): BlogSession {
  return {
    id: `${OPTIMISTIC_BLOG_SESSION_PREFIX}${token}`,
    project_id: projectId,
    title: "New article",
    status: "active",
    surface: "blog",
    created_at: now,
    updated_at: now,
  };
}

export function isOptimisticBlogSession(session: Pick<BlogSession, "id">): boolean {
  return session.id.startsWith(OPTIMISTIC_BLOG_SESSION_PREFIX);
}

/** Prepend a session, replacing any entry with the same id. */
export function upsertBlogSession(
  sessions: BlogSession[],
  next: BlogSession,
): BlogSession[] {
  return [next, ...sessions.filter((session) => session.id !== next.id)];
}

/** Replace a temporary session with the server-created record. */
export function commitOptimisticBlogSession(
  sessions: BlogSession[],
  optimisticId: string,
  created: BlogSession,
): BlogSession[] {
  if (!sessions.some((session) => session.id === optimisticId)) {
    return upsertBlogSession(sessions, created);
  }
  const next: BlogSession[] = [];
  let inserted = false;
  for (const session of sessions) {
    if (session.id === optimisticId || session.id === created.id) {
      if (!inserted) {
        next.push(created);
        inserted = true;
      }
      continue;
    }
    next.push(session);
  }
  return next;
}

/** Remove a session locally without waiting for the delete request. */
export function removeBlogSession(
  sessions: BlogSession[],
  sessionId: string,
): BlogSession[] {
  return sessions.filter((session) => session.id !== sessionId);
}

/** Restore a session after a failed delete, keeping its original position. */
export function restoreBlogSession(
  sessions: BlogSession[],
  previous: BlogSession[],
  sessionId: string,
): BlogSession[] {
  if (sessions.some((session) => session.id === sessionId)) return sessions;
  const index = previous.findIndex((session) => session.id === sessionId);
  if (index === -1) return sessions;
  const restored = previous[index];
  let insertAt = sessions.length;
  for (let i = index - 1; i >= 0; i -= 1) {
    const neighbor = sessions.findIndex((item) => item.id === previous[i].id);
    if (neighbor !== -1) {
      insertAt = neighbor + 1;
      break;
    }
  }
  if (insertAt === sessions.length) {
    for (let i = index + 1; i < previous.length; i += 1) {
      const neighbor = sessions.findIndex((item) => item.id === previous[i].id);
      if (neighbor !== -1) {
        insertAt = neighbor;
        break;
      }
    }
  }
  const next = [...sessions];
  next.splice(insertAt, 0, restored);
  return next;
}

export function validateBlogBrief(message: string): string | null {
  const trimmed = message.trim();
  if (!trimmed) return "Describe the article you want the agent to write.";
  if (trimmed.length < 12)
    return "Add a little more detail so the agent has a clear brief.";
  if (trimmed.length > 4000) return "Keep your brief under 4,000 characters.";
  return null;
}

export function isSubmitShortcut(
  key: string,
  metaKey: boolean,
  ctrlKey: boolean,
): boolean {
  return key === "Enter" && (metaKey || ctrlKey);
}

/** A typed stop is a control command, never a brief or a chat message. */
export function isBlogStopCommand(value: string): boolean {
  return value.trim().toLowerCase() === "stop";
}

const BLOG_NON_STREAMING_TASK_STATUSES = new Set([
  "completed",
  "failed",
  "cancelled",
  "paused",
  "stopped",
]);

/** Paused tasks stay visible and resumable, but do not reopen the event stream. */
export function shouldStartBlogStreamFor(
  task: Pick<BlogTaskSnapshot, "status"> | null,
): boolean {
  return Boolean(task && !BLOG_NON_STREAMING_TASK_STATUSES.has(task.status));
}

export function resolveTargetWordCount(
  selection: BlogLengthSelection,
  customValue: string,
): number | null {
  if (selection !== "custom") return Number(selection);
  const parsed = Number.parseInt(customValue, 10);
  return Number.isFinite(parsed) && parsed >= 300 && parsed <= 5000 ? parsed : null;
}

export function normalizeKeywords(raw: string): string[] {
  return Array.from(
    new Set(
      raw
        .split(/[,\n]/)
        .map((keyword) => keyword.trim().toLowerCase())
        .filter(Boolean),
    ),
  ).slice(0, 8);
}

export type BlogBriefValues = {
  audience: string;
  tone: BlogTone | "";
  researchMode: BlogResearchMode;
  imageMode: "auto" | "always" | "never";
  targetWordCount: number | null;
  keywords: string[];
};

/** Only include controls the user actually chose; the backend supplies defaults. */
export function buildBlogBriefInput(values: BlogBriefValues): BlogBriefInput {
  const brief: BlogBriefInput = {
    research_mode: values.researchMode,
    image_mode: values.imageMode,
  };
  if (values.audience.trim()) brief.audience = values.audience.trim();
  if (values.tone) brief.tone = values.tone;
  if (values.targetWordCount !== null) brief.target_word_count = values.targetWordCount;
  if (values.keywords.length > 0) brief.keywords = values.keywords;
  return brief;
}

export function isBlogUnauthorized(caught: unknown): boolean {
  return caught instanceof ApiError && caught.status === 401;
}

export function isBlogPreviewNotReady(caught: unknown): boolean {
  return caught instanceof ApiError && caught.code === "BLOG_DOCUMENT_NOT_READY";
}

/** Every document can be previewed: generating versions stream a partial draft. */
export function canLoadBlogPreview(document: BlogDocumentSummary | null): boolean {
  return Boolean(document);
}

export function blogLoginRedirect(reason?: string): string {
  const suffix = reason ? `&reason=${encodeURIComponent(reason)}` : "";
  return `/login?next=${encodeURIComponent("/blog")}${suffix}`;
}

export type BlogViewState = "loading" | "error" | "generating" | "ready" | "empty";

export function deriveBlogViewState({
  isBusy,
  isLoading,
  error,
  messages,
  task,
}: {
  isBusy: boolean;
  isLoading: boolean;
  error: string | null;
  messages: unknown[];
  task: BlogTaskSnapshot | null;
}): BlogViewState {
  if (isLoading) return "loading";
  if (error) return "error";
  if (isBusy || (task && ["pending", "running", "waiting_human"].includes(task.status))) {
    return "generating";
  }
  // A paused run still has a task card, thread, and document to show.
  if (task?.status === "paused") return "ready";
  if (messages.length > 0) return "ready";
  return "empty";
}

export function parseCachedBlogState(
  raw: string | null,
  now: number = Date.now(),
): BlogState | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as { cachedAt?: number; state?: BlogState };
    if (!parsed?.state || typeof parsed.cachedAt !== "number") return null;
    if (now < parsed.cachedAt || now - parsed.cachedAt > BLOG_STATE_CACHE_TTL_MS) {
      return null;
    }
    return parsed.state;
  } catch {
    return null;
  }
}

export function serializeCachedBlogState(state: BlogState, cachedAt: number): string {
  return JSON.stringify({ cachedAt, state });
}

/** Keep the cache small enough for localStorage's ~5 MB quota. */
export function compactCachedBlogState(state: BlogState): BlogState {
  return {
    ...state,
    messages: state.messages.slice(-BLOG_STATE_CACHE_MESSAGE_LIMIT),
    thoughts: state.thoughts.slice(-BLOG_STATE_CACHE_THOUGHT_LIMIT),
  };
}

export interface BlogStorage {
  readonly length: number;
  key(index: number): string | null;
  getItem(key: string): string | null;
  removeItem(key: string): void;
}

/** Drop expired, malformed, and oldest entries so a quota retry can succeed. */
export function pruneBlogStateCache(
  storage: BlogStorage | undefined,
  now: number = Date.now(),
): number {
  if (!storage) return 0;
  const entries: Array<{ key: string; cachedAt: number }> = [];
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index);
    if (!key?.startsWith(BLOG_STATE_CACHE_PREFIX)) continue;
    const raw = storage.getItem(key);
    let cachedAt = Number.NaN;
    try {
      const parsed = JSON.parse(raw ?? "") as { cachedAt?: number };
      cachedAt = parsed?.cachedAt ?? Number.NaN;
    } catch {
      // Malformed entries are pruned below.
    }
    if (
      !Number.isFinite(cachedAt) ||
      cachedAt > now ||
      now - cachedAt > BLOG_STATE_CACHE_TTL_MS
    ) {
      storage.removeItem(key);
      continue;
    }
    entries.push({ key, cachedAt });
  }
  entries.sort((left, right) => right.cachedAt - left.cachedAt);
  for (const entry of entries.slice(BLOG_STATE_CACHE_MAX_ENTRIES)) {
    storage.removeItem(entry.key);
  }
  return storage.length;
}

/** Remove every cached blog session state (used on sign-out). */
export function clearBlogStateCache(storage: BlogStorage | undefined): void {
  if (!storage) return;
  const keys: string[] = [];
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index);
    if (key?.startsWith(BLOG_STATE_CACHE_PREFIX)) keys.push(key);
  }
  for (const key of keys) storage.removeItem(key);
}
