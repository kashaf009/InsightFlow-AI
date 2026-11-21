import type { BlogDocumentSummary } from "@/lib/api/blog";

export type BlogVersionOption = {
  id: string;
  version: number;
  label: string;
  isActive: boolean;
  isLatest: boolean;
};

function byNewest(a: BlogDocumentSummary, b: BlogDocumentSummary): number {
  return b.version - a.version || b.created_at.localeCompare(a.created_at);
}

/**
 * Build the revision lineage around the active document. Backend revisions set
 * `supersedes_id`, so walk back to the root and then forward along the newest
 * child at each step. This avoids mixing unrelated drafts in the same session.
 */
export function buildBlogVersionOptions(
  documents: BlogDocumentSummary[],
  activeDocumentId: string | null,
): BlogVersionOption[] {
  if (documents.length === 0) return [];
  const byId = new Map(documents.map((document) => [document.id, document]));
  const active =
    (activeDocumentId ? byId.get(activeDocumentId) : undefined) ??
    [...documents].sort(byNewest)[0];
  if (!active) return [];

  let root = active;
  const ancestors = new Set<string>();
  while (root.supersedes_id && byId.has(root.supersedes_id) && !ancestors.has(root.id)) {
    ancestors.add(root.id);
    root = byId.get(root.supersedes_id)!;
  }

  const chain: BlogDocumentSummary[] = [];
  const seen = new Set<string>();
  let current: BlogDocumentSummary | undefined = root;
  while (current && !seen.has(current.id)) {
    seen.add(current.id);
    chain.push(current);
    const currentId: string = current.id;
    current = documents
      .filter(
        (document) => document.supersedes_id === currentId && !seen.has(document.id),
      )
      .sort(byNewest)[0];
  }

  const latestId = [...chain].sort(byNewest)[0]?.id;
  return [...chain].sort(byNewest).map((document) => ({
    id: document.id,
    version: document.version,
    label: `Version ${document.version}`,
    isActive: document.id === active.id,
    isLatest: document.id === latestId,
  }));
}

/** "Version 2 of 2" for the active/selected version, or "" without a lineage. */
export function blogVersionSummary(
  options: BlogVersionOption[],
  selectedId: string | null,
): string {
  if (options.length === 0) return "";
  const selected =
    options.find((option) => option.id === selectedId) ??
    options.find((option) => option.isActive) ??
    options[0];
  const total = Math.max(...options.map((option) => option.version));
  return `Version ${selected.version} of ${total}`;
}
