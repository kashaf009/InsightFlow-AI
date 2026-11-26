import type {
  BlogDocumentSummary,
  BlogMessage,
  BlogState,
  BlogStreamEvent,
  BlogTaskSnapshot,
  BlogThought,
} from "@/lib/api/blog";

/** Labels mirror the backend graph's NODE_LABELS so activity reads consistently. */
export const BLOG_NODE_LABELS: Record<string, string> = {
  start: "Starting generation",
  router: "Choosing a research strategy",
  research: "Gathering credible sources",
  orchestrator: "Planning the article outline",
  dispatch: "Starting section writers",
  write_section: "Writing sections",
  reduce: "Collecting the draft",
  merge: "Joining the sections",
  quality: "Reviewing quality",
  repair_dispatch: "Improving weak sections",
  seo: "Preparing metadata",
  image_decider: "Deciding on images",
  image_prompts: "Designing image prompts",
  image_generate: "Generating images",
  image_place: "Placing images",
  finalize: "Publishing the article",
};

export function blogNodeLabel(node: string): string {
  return BLOG_NODE_LABELS[node] ?? node.replaceAll("_", " ");
}

export function thoughtNode(thought: BlogThought): string {
  const node = thought.metadata_json.node;
  return typeof node === "string" ? node : "unknown";
}

export function thoughtStatus(thought: BlogThought): string {
  const status = thought.metadata_json.status;
  return typeof status === "string" ? status : "info";
}

export function dedupeBlogThoughts(thoughts: BlogThought[]): BlogThought[] {
  const seen = new Set<string>();
  return thoughts.filter((thought) => {
    if (seen.has(thought.id)) return false;
    seen.add(thought.id);
    return true;
  });
}

export type BlogThoughtGroup = {
  node: string;
  label: string;
  thoughts: BlogThought[];
  status: string;
  isCurrent: boolean;
  durationMs: number | null;
};

/** Group thoughts by graph node in first-seen order, keeping each node's order. */
export function groupBlogThoughts(thoughts: BlogThought[]): BlogThoughtGroup[] {
  const groups: BlogThoughtGroup[] = [];
  const indexByNode = new Map<string, number>();
  for (const thought of dedupeBlogThoughts(thoughts)) {
    const node = thoughtNode(thought);
    let index = indexByNode.get(node);
    if (index === undefined) {
      index = groups.length;
      indexByNode.set(node, index);
      groups.push({
        node,
        label: blogNodeLabel(node),
        thoughts: [],
        status: "info",
        isCurrent: false,
        durationMs: null,
      });
    }
    groups[index].thoughts.push(thought);
    groups[index].status = thoughtStatus(thought);
  }

  let currentSet = false;
  for (let index = groups.length - 1; index >= 0; index -= 1) {
    const group = groups[index];
    const first = Date.parse(group.thoughts[0]?.created_at ?? "");
    const last = Date.parse(group.thoughts.at(-1)?.created_at ?? "");
    group.durationMs =
      Number.isFinite(first) && Number.isFinite(last) && last >= first
        ? last - first
        : null;
    if (!currentSet && group.status === "running") {
      group.isCurrent = true;
      currentSet = true;
    }
  }
  return groups;
}

export type BlogSectionStatus = "queued" | "writing" | "done" | "failed";

export type BlogSectionItem = {
  id: string;
  heading: string;
  status: BlogSectionStatus;
  wordCount: number;
};

export type BlogPlanLike =
  | { sections?: Array<{ id?: string; heading?: string }> }
  | null
  | undefined;

/**
 * The backend puts the section heading in the thought message rather than its
 * metadata: "Writing section: X", "Drafted section: X (N words)", or
 * "Section failed: X". Recover it there so the live checklist shows real
 * headings before the document plan is available.
 */
export function headingFromSectionThought(thought: BlogThought): string {
  const match =
    /^(?:Writing section|Drafted section|Section failed):\s*(.*?)(?:\s*\(\d+\s+words\))?\s*$/.exec(
      thought.content.trim(),
    );
  return match?.[1]?.trim() ?? "";
}

/** Build a plan-like section list from live worker thoughts before finalize. */
export function planSectionsFromThoughts(
  thoughts: BlogThought[],
): NonNullable<BlogPlanLike> {
  const sections: Array<{ id: string; heading: string }> = [];
  const seen = new Set<string>();
  for (const thought of dedupeBlogThoughts(thoughts)) {
    if (thoughtNode(thought) !== "write_section") continue;
    const id =
      typeof thought.metadata_json.section_id === "string"
        ? thought.metadata_json.section_id
        : "";
    if (!id || seen.has(id)) continue;
    seen.add(id);
    const metadataHeading =
      typeof thought.metadata_json.heading === "string"
        ? thought.metadata_json.heading.trim()
        : "";
    const heading = metadataHeading || headingFromSectionThought(thought) || id;
    sections.push({ id, heading });
  }
  return { sections };
}

/** Derive the live section checklist from the plan and worker trace metadata. */
export function buildSectionChecklist(
  plan: BlogPlanLike,
  thoughts: BlogThought[],
): BlogSectionItem[] {
  const sections = plan?.sections;
  if (!Array.isArray(sections)) return [];

  return sections.map((section, order) => {
    const id = section.id || section.heading || `section-${order + 1}`;
    const matching = dedupeBlogThoughts(thoughts).filter(
      (thought) =>
        thoughtNode(thought) === "write_section" &&
        thought.metadata_json.section_id === id,
    );
    const statuses = new Set(matching.map(thoughtStatus));
    let status: BlogSectionStatus = "queued";
    if (statuses.has("warning") || statuses.has("failed")) status = "failed";
    else if (statuses.has("completed")) status = "done";
    else if (statuses.has("running")) status = "writing";

    const wordCounts = matching
      .map((thought) => thought.metadata_json.word_count)
      .filter((value): value is number => typeof value === "number" && value >= 0);
    return {
      id,
      heading: section.heading || id,
      status,
      wordCount: wordCounts.at(-1) ?? 0,
    };
  });
}

const ACTIVE_STATUSES = new Set(["pending", "running", "waiting_human"]);

export function isBlogTaskActive(status: string | null | undefined): boolean {
  return typeof status === "string" && ACTIVE_STATUSES.has(status);
}

const TASK_STATUS_LABELS: Record<string, string> = {
  pending: "Queued",
  running: "Writing your article",
  waiting_human: "Waiting for input",
  completed: "Article ready",
  failed: "Generation failed",
  cancelled: "Generation stopped",
  paused: "Paused by you",
};

export function blogTaskStatusLabel(status: string | null | undefined): string {
  if (!status) return "Not started";
  return TASK_STATUS_LABELS[status] ?? status.replaceAll("_", " ");
}

/** Normalize a state response into the slice payloads the workspace dispatches. */
export type BlogStateReplay = {
  messages: BlogMessage[];
  thoughts: BlogThought[];
  task: BlogTaskSnapshot | null;
  documents: BlogDocumentSummary[];
  activeDocumentId: string | null;
  isGenerating: boolean;
};

export function mapBlogState(state: BlogState): BlogStateReplay {
  const active = state.active_task;
  return {
    messages: state.messages,
    thoughts: dedupeBlogThoughts(state.thoughts),
    task: active
      ? {
          id: active.id,
          status: active.status,
          progress_percent: active.progress_percent,
          current_step: active.current_step,
          completed_steps: active.completed_steps,
          step_index: active.step_index,
          error: active.error_json,
          started_at: active.started_at ?? null,
          estimated_remaining_seconds: active.estimated_remaining_seconds ?? null,
          estimated_total_seconds: active.estimated_total_seconds ?? null,
          estimate_range_label: active.estimate_range_label ?? null,
        }
      : null,
    documents: state.documents,
    activeDocumentId: state.active_document_id ?? state.documents[0]?.id ?? null,
    isGenerating: state.is_generating || isBlogTaskActive(active?.status),
  };
}

const THOUGHT_STREAM_TYPES = new Set([
  "thought",
  "search_query",
  "search_result",
  "source",
  "step",
]);

/** Convert any narration SSE frame into the persisted shape used by the store. */
export function thoughtFromStreamEvent(
  event: BlogStreamEvent,
  taskId?: string,
): BlogThought | null {
  if (!THOUGHT_STREAM_TYPES.has(event.type) || !event.id) return null;
  const metadata = event.metadata ?? {};
  const phase =
    typeof metadata.phase === "string"
      ? metadata.phase
      : event.type === "thought"
        ? undefined
        : event.type;
  return {
    id: event.id,
    task_id: event.task_id ?? taskId ?? "",
    thought_type: event.thought_type ?? "thought",
    content: event.content ?? "",
    metadata_json: phase ? { ...metadata, phase } : metadata,
    created_at: event.created_at ?? "",
  };
}

export function thoughtPhase(thought: BlogThought): string {
  const phase = thought.metadata_json.phase;
  return typeof phase === "string" ? phase : "";
}

/** Only http(s) links are safe to render as clickable research sources. */
export function safeHttpUrl(value: unknown): string | null {
  if (typeof value !== "string" || value.length === 0) return null;
  try {
    const parsed = new URL(value);
    return parsed.protocol === "http:" || parsed.protocol === "https:"
      ? parsed.href
      : null;
  } catch {
    return null;
  }
}

/** Most recent narration lines for one task, oldest first for display. */
export function liveBlogTimeline(
  thoughts: BlogThought[],
  taskId: string | null | undefined,
  limit = 6,
): BlogThought[] {
  const candidates = taskId
    ? thoughts.filter((thought) => thought.task_id === taskId)
    : thoughts;
  return dedupeBlogThoughts(candidates).slice(-limit);
}

export function activeBlogDocument(
  documents: BlogDocumentSummary[],
  activeDocumentId: string | null,
): BlogDocumentSummary | null {
  return (
    documents.find((document) => document.id === activeDocumentId) ?? documents[0] ?? null
  );
}

/** Latest streamed thought for a run, used by the inline chat progress card. */
export function latestBlogThought(
  thoughts: BlogThought[],
  taskId: string | null | undefined,
): BlogThought | null {
  const candidates = taskId
    ? thoughts.filter((thought) => thought.task_id === taskId)
    : thoughts;
  return candidates.reduce<BlogThought | null>((latest, thought) => {
    if (latest === null || thought.created_at >= latest.created_at) return thought;
    return latest;
  }, null);
}
