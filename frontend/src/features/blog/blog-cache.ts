import type { BlogPreview } from "@/lib/api/blog";

export const BLOG_PREVIEW_CACHE_PREFIX = "insightflow.blog.preview.v2:";
export const BLOG_PREVIEW_CACHE_TTL_MS = 5 * 60 * 1000;
const LEGACY_PREVIEW_CACHE_PREFIX = "insightflow.blog.preview.v1:";

type StoredPreview = { preview: BlogPreview; cachedAt: number };

const memory = new Map<string, StoredPreview>();

/**
 * Signed media URLs expire and must never be persisted. Keep image refs/metadata
 * so cached previews can render immediately while fresh URLs are revalidated.
 */
export function sanitizePreviewForCache(preview: BlogPreview): BlogPreview {
  return {
    ...preview,
    images: preview.images.map((image) => ({ ...image, url: null })),
  };
}

export function blogPreviewCacheKey(documentId: string): string {
  return BLOG_PREVIEW_CACHE_PREFIX + documentId;
}

/** Store a sanitized copy; raw signed URLs are deliberately never persisted. */
export function cacheBlogPreview(preview: BlogPreview, now = Date.now()): void {
  // A live build changes on every node; caching it would only risk showing a
  // stale half-written article after a reload.
  if (preview.is_partial) return;
  const entry: StoredPreview = {
    preview: sanitizePreviewForCache(preview),
    cachedAt: now,
  };
  memory.set(preview.document_id, entry);
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(
      blogPreviewCacheKey(preview.document_id),
      JSON.stringify(entry),
    );
  } catch {
    // Cache is best-effort; a quota error must not block the preview.
  }
}

function isStoredPreview(value: unknown, documentId: string): value is StoredPreview {
  if (!value || typeof value !== "object") return false;
  const entry = value as Partial<StoredPreview>;
  if (typeof entry.cachedAt !== "number" || !Number.isFinite(entry.cachedAt))
    return false;
  const preview = entry.preview;
  return Boolean(
    preview &&
      typeof preview === "object" &&
      preview.document_id === documentId &&
      preview.is_partial !== true &&
      typeof preview.markdown === "string" &&
      Array.isArray(preview.images) &&
      Array.isArray(preview.sources),
  );
}

/** Read a fresh, sanitized cache entry, falling back to localStorage. */
export function readBlogPreview(
  documentId: string,
  now = Date.now(),
): BlogPreview | null {
  let entry = memory.get(documentId);
  const isFresh = (candidate: StoredPreview | undefined): boolean =>
    Boolean(
      candidate &&
        candidate.cachedAt <= now &&
        now - candidate.cachedAt <= BLOG_PREVIEW_CACHE_TTL_MS,
    );

  if (!isFresh(entry)) {
    memory.delete(documentId);
    entry = undefined;
  }

  if (!entry && typeof window !== "undefined") {
    try {
      const key = blogPreviewCacheKey(documentId);
      const raw = window.localStorage.getItem(key);
      const parsed: unknown = raw ? JSON.parse(raw) : null;
      if (isStoredPreview(parsed, documentId) && isFresh(parsed)) {
        entry = { ...parsed, preview: sanitizePreviewForCache(parsed.preview) };
        memory.set(documentId, entry);
      } else if (raw) {
        window.localStorage.removeItem(key);
      }
      // Drop legacy v1 entries that stripped images.
      window.localStorage.removeItem(LEGACY_PREVIEW_CACHE_PREFIX + documentId);
    } catch {
      entry = undefined;
    }
  }

  return entry ? sanitizePreviewForCache(entry.preview) : null;
}

export function clearBlogPreview(documentId: string): void {
  memory.delete(documentId);
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(blogPreviewCacheKey(documentId));
  } catch {
    // Ignore storage errors.
  }
}

/** Remove all cached previews, including signed URLs, when the user signs out. */
export function clearAllBlogPreviews(): void {
  memory.clear();
  if (typeof window === "undefined") return;
  try {
    const keys: string[] = [];
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index);
      if (
        key?.startsWith(BLOG_PREVIEW_CACHE_PREFIX) ||
        key?.startsWith(LEGACY_PREVIEW_CACHE_PREFIX)
      ) {
        keys.push(key);
      }
    }
    for (const key of keys) window.localStorage.removeItem(key);
  } catch {
    // Ignore storage errors.
  }
}

export function hasSamePreviewEtag(preview: BlogPreview | null, etag: string): boolean {
  return Boolean(preview && preview.etag === etag);
}
