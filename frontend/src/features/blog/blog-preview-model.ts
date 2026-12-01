import { apiBaseUrl } from "@/lib/api/client";

export type BlogTocItem = { id: string; title: string; level: 2 | 3 };

/** Stable heading id used by both the TOC and the rendered heading. */
export function slugifyHeading(text: string): string {
  const slug = text
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-");
  return slug || "section";
}

function stripInlineMarkdown(text: string): string {
  return text
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/[`*_~]/g, "")
    .replace(/<[^>]+>/g, "")
    .trim();
}

/** Generated navigation, source, and metadata headings stay out of the TOC. */
const TOC_EXCLUDED_TITLES = new Set([
  "table of contents",
  "references",
  "sources",
  "bibliography",
]);

function isExcludedTocTitle(title: string): boolean {
  const normalized = title
    .toLowerCase()
    .replace(/^\d+[.)]\s+/, "")
    .replace(/\s+/g, " ")
    .trim();
  return TOC_EXCLUDED_TITLES.has(normalized);
}

/** Extract H2/H3 headings, deduping repeated slugs the way anchors are built. */
export function extractMarkdownToc(markdown: string): BlogTocItem[] {
  const items: BlogTocItem[] = [];
  const seen = new Map<string, number>();

  for (const line of markdown.split(/\r?\n/)) {
    const match = /^(#{2,3})\s+(.+?)\s*#*\s*$/.exec(line);
    if (!match) continue;
    const level = match[1].length as 2 | 3;
    const title = stripInlineMarkdown(match[2]);
    if (!title) continue;
    const base = slugifyHeading(title);
    const count = seen.get(base) ?? 0;
    seen.set(base, count + 1);
    // Keep counting excluded headings so ids still match `rehypeHeadingIds`.
    if (isExcludedTocTitle(title)) continue;
    items.push({ id: count === 0 ? base : `${base}-${count}`, title, level });
  }
  return items;
}

function isAbsoluteHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

/** Only absolute http(s) links and images may be rendered from article content. */
export function isSafeHttpUrl(value: unknown): value is string {
  if (typeof value !== "string" || !value.trim()) return false;
  return isAbsoluteHttpUrl(value.trim());
}

const BLOG_MEDIA_PATH_PATTERN = /^\/api\/v1\/blog\/media\/[0-9a-f-]{36}$/;

function resolveApiOrigin(apiBase: string): string {
  const fallback =
    typeof window === "undefined" ? "http://localhost" : window.location.origin;
  try {
    return new URL(apiBase, fallback).origin;
  } catch {
    return "";
  }
}

/** Accept absolute http(s) URLs and same-API signed media paths only. */
function resolvePreviewImageUrl(value: string | null, apiBase: string): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (isAbsoluteHttpUrl(trimmed)) return trimmed;
  if (trimmed.startsWith("//")) return null;
  const origin = resolveApiOrigin(apiBase);
  if (!origin) return null;
  try {
    const resolved = new URL(trimmed, origin);
    if (resolved.origin !== origin) return null;
    if (!isAbsoluteHttpUrl(resolved.toString())) return null;
    if (!BLOG_MEDIA_PATH_PATTERN.test(resolved.pathname)) return null;
    if (!resolved.searchParams.get("token")) return null;
    return resolved.toString();
  } catch {
    return null;
  }
}

type HastLike = { value?: unknown; children?: unknown };

/** Collect the text inside a rehype node so heading ids match the TOC. */
export function hastText(node: unknown): string {
  if (!node || typeof node !== "object") return "";
  const value = (node as HastLike).value;
  if (typeof value === "string") return value;
  const children = (node as HastLike).children;
  if (!Array.isArray(children)) return "";
  return children.map(hastText).join("");
}

export function formatBlogDuration(durationMs: number | null | undefined): string {
  if (
    durationMs === null ||
    durationMs === undefined ||
    !Number.isFinite(durationMs) ||
    durationMs < 0
  ) {
    return "";
  }
  if (durationMs < 1000) return "<1s";
  const seconds = Math.round(durationMs / 1000);
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  const remainder = seconds % 60;
  return remainder === 0 ? `${minutes}m` : `${minutes}m ${remainder}s`;
}

/**
 * Replace private `blog-media://ID` image sources with the signed URL from the
 * preview response. When a fresh URL is unavailable, keep a stable data source
 * so the UI can request a new signed URL instead of dropping the image.
 */
export function resolvePreviewMarkdown(
  markdown: string,
  images: Array<{ id: string; url: string | null }>,
  apiBase: string = apiBaseUrl,
): string {
  const urlById = new Map(images.map((image) => [image.id, image.url]));
  return markdown
    .replace(
      /!\[([^\]]*)\]\(blog-media:\/\/([^)\s]+)(?:\s+"([^"]*)")?\)/g,
      (_full, alt: string, id: string, caption?: string) => {
        const url = resolvePreviewImageUrl(urlById.get(id) ?? null, apiBase);
        const src = url ?? `blog-media://${id}`;
        return `![${alt}](${src}${caption ? ` "${caption}"` : ""})`;
      },
    )
    .replace(/\n{3,}/g, "\n\n");
}

export function blogMediaIdFromSrc(src: string | undefined): string | null {
  if (!src) return null;
  if (src.startsWith("blog-media://")) {
    const id = src.slice("blog-media://".length).trim();
    return id || null;
  }
  try {
    const parsed = new URL(src);
    const match = /^\/api\/v1\/blog\/media\/([0-9a-f-]{36})$/i.exec(parsed.pathname);
    return match?.[1] ?? null;
  } catch {
    return null;
  }
}

type HastNode = {
  type?: string;
  tagName?: string;
  properties?: Record<string, unknown>;
  children?: HastNode[];
};

/**
 * rehype plugin that gives H2/H3 headings the same deterministic ids as
 * `extractMarkdownToc`, so the table of contents links to the rendered heading.
 * Run after `rehype-sanitize`.
 */
export function rehypeHeadingIds() {
  return (tree: unknown) => {
    const seen = new Map<string, number>();
    const visit = (node: unknown) => {
      if (!node || typeof node !== "object") return;
      const current = node as HastNode;
      if (
        current.type === "element" &&
        (current.tagName === "h2" || current.tagName === "h3")
      ) {
        const base = slugifyHeading(hastText(current));
        const count = seen.get(base) ?? 0;
        seen.set(base, count + 1);
        current.properties = {
          ...(current.properties ?? {}),
          id: count === 0 ? base : `${base}-${count}`,
        };
      }
      if (Array.isArray(current.children)) current.children.forEach(visit);
    };
    visit(tree);
  };
}
