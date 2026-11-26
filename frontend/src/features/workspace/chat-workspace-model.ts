import type { AgentTask, ChatArtifact, ChatState, Conversation } from "@/lib/api/chat";
import { formatApiError } from "@/lib/api/client";

const TERMINAL_TASK_STATUSES = new Set([
  "completed",
  "failed",
  "cancelled",
  "paused",
  "stopped",
]);
export const OPTIMISTIC_CONVERSATION_PREFIX = "optimistic-";

export function workspaceConnectionMessage(error: unknown): string {
  return formatApiError(
    error,
    "The workspace is reconnecting. Check the backend connection, then try again.",
  );
}

/** Build the temporary sidebar entry shown while the create request is in flight. */
export function createOptimisticConversation(
  projectId: string,
  token: number,
  now: string = new Date().toISOString(),
): Conversation {
  return {
    id: `${OPTIMISTIC_CONVERSATION_PREFIX}${token}`,
    project_id: projectId,
    title: "New analysis",
    status: "active",
    created_at: now,
    updated_at: now,
  };
}

export function isOptimisticConversation(
  conversation: Pick<Conversation, "id">,
): boolean {
  return conversation.id.startsWith(OPTIMISTIC_CONVERSATION_PREFIX);
}

/** Prepend a conversation, replacing any entry with the same id. */
export function upsertConversation(
  conversations: Conversation[],
  conversation: Conversation,
): Conversation[] {
  return [conversation, ...conversations.filter((item) => item.id !== conversation.id)];
}

/** Add a temporary conversation immediately while the create request is in flight. */
export function withOptimisticConversation(
  conversations: Conversation[],
  placeholder: Conversation,
): Conversation[] {
  return upsertConversation(conversations, placeholder);
}

/** Replace a temporary conversation with the server-created record. */
export function commitOptimisticConversation(
  conversations: Conversation[],
  optimisticId: string,
  conversation: Conversation,
): Conversation[] {
  if (!conversations.some((item) => item.id === optimisticId)) {
    return upsertConversation(conversations, conversation);
  }
  const next: Conversation[] = [];
  let inserted = false;
  for (const item of conversations) {
    if (item.id === optimisticId || item.id === conversation.id) {
      if (!inserted) {
        next.push(conversation);
        inserted = true;
      }
      continue;
    }
    next.push(item);
  }
  return next;
}

/** Remove a conversation from the local list without waiting for the API. */
export function removeConversation(
  conversations: Conversation[],
  conversationId: string,
): Conversation[] {
  return conversations.filter((item) => item.id !== conversationId);
}

/** Restore a conversation after a failed delete, keeping its original position. */
export function restoreConversation(
  conversations: Conversation[],
  previous: Conversation[],
  conversationId: string,
): Conversation[] {
  if (conversations.some((item) => item.id === conversationId)) return conversations;
  const index = previous.findIndex((item) => item.id === conversationId);
  if (index === -1) return conversations;
  const conversation = previous[index];
  let insertAt = conversations.length;
  for (let i = index - 1; i >= 0; i -= 1) {
    const neighbor = conversations.findIndex((item) => item.id === previous[i].id);
    if (neighbor !== -1) {
      insertAt = neighbor + 1;
      break;
    }
  }
  if (insertAt === conversations.length) {
    for (let i = index + 1; i < previous.length; i += 1) {
      const neighbor = conversations.findIndex((item) => item.id === previous[i].id);
      if (neighbor !== -1) {
        insertAt = neighbor;
        break;
      }
    }
  }
  const next = [...conversations];
  next.splice(insertAt, 0, conversation);
  return next;
}

/** Choose the next visible chat after a delete, preferring the previous active one. */
export function pickFallbackConversation(
  conversations: Conversation[],
  preferredId?: string | null,
): Conversation | null {
  return (
    conversations.find((item) => preferredId && item.id === preferredId) ??
    conversations[0] ??
    null
  );
}

/** Reuse the stored conversation when it still exists, otherwise the newest one. */
export function pickRestoredConversation(
  conversations: Conversation[],
  storedId: string | null,
): Conversation | null {
  return conversations.find((item) => item.id === storedId) ?? conversations[0] ?? null;
}

/** The composer stays open while a task is running; only sending is paused. */
export function canComposerEdit({
  workspaceReady,
  isLoading,
}: {
  workspaceReady: boolean;
  isLoading: boolean;
}): boolean {
  return workspaceReady && !isLoading;
}

export function canComposerSend({
  workspaceReady,
  isSending,
  isCreatingConversation,
  isSwitchingConversation,
  hasContent,
}: {
  workspaceReady: boolean;
  isSending: boolean;
  isCreatingConversation: boolean;
  isSwitchingConversation: boolean;
  hasContent: boolean;
}): boolean {
  return (
    workspaceReady &&
    !isSending &&
    !isCreatingConversation &&
    !isSwitchingConversation &&
    hasContent
  );
}

/** Only active tasks should reconnect a stream. */
export function shouldStartStreamFor(task: Pick<AgentTask, "status"> | null): boolean {
  return Boolean(task && !TERMINAL_TASK_STATUSES.has(task.status));
}

/** Pause/Stop controls are visible only for a run that is actively streaming. */
export function canControlTask({
  isStreaming,
  status,
  isControlling,
}: {
  isStreaming: boolean;
  status: string | null;
  isControlling: boolean;
}): boolean {
  return isStreaming && !isControlling && (status === "pending" || status === "running");
}

/** Reject frames from an aborted run or a task that is no longer active. */
export function shouldIgnoreStreamEvent({
  runId,
  currentRunId,
  eventTaskId,
  activeTaskId,
}: {
  runId: number;
  currentRunId: number;
  eventTaskId?: string | null;
  activeTaskId?: string | null;
}): boolean {
  if (runId !== currentRunId) return true;
  return Boolean(eventTaskId && activeTaskId && eventTaskId !== activeTaskId);
}

/** Guard against stale loads and stream events after a switch or delete. */
export function isStaleConversationResponse({
  conversationId,
  activeConversationId,
  requestId,
  currentRequestId,
}: {
  conversationId: string;
  activeConversationId: string | null;
  requestId?: number;
  currentRequestId?: number;
}): boolean {
  if (activeConversationId !== conversationId) return true;
  if (requestId !== undefined && currentRequestId !== undefined) {
    return requestId !== currentRequestId;
  }
  return false;
}

export type ChatActivityKind =
  | "step"
  | "search_query"
  | "search_result"
  | "source"
  | "artifact"
  | "eta";

export type ChatActivityItem = {
  id: string;
  kind: ChatActivityKind;
  label: string;
  content: string;
  detail?: string;
  href?: string;
  metadata: Record<string, unknown>;
};

export type ChatThoughtLike = {
  id: string;
  content: string;
  createdAt: string;
  metadata: Record<string, unknown>;
};

const CHAT_ACTIVITY_BY_PHASE: Record<string, ChatActivityKind> = {
  step: "step",
  search_query: "search_query",
  search_result: "search_result",
  source_found: "source",
  source: "source",
  artifact: "artifact",
  eta: "eta",
};

const CHAT_ACTIVITY_LABELS: Record<ChatActivityKind, string> = {
  step: "Step",
  search_query: "Search query",
  search_result: "Search result",
  source: "Web page",
  artifact: "Artifact",
  eta: "Estimate",
};

export const CHAT_ACTIVITY_ICONS: Record<ChatActivityKind, string> = {
  step: "play_arrow",
  search_query: "search",
  search_result: "fact_check",
  source: "link",
  artifact: "description",
  eta: "schedule",
};

function metadataText(
  metadata: Record<string, unknown>,
  key: string,
): string | undefined {
  const value = metadata[key];
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function activityKind(metadata: Record<string, unknown>): ChatActivityKind {
  const phase = metadataText(metadata, "phase") ?? "step";
  return CHAT_ACTIVITY_BY_PHASE[phase] ?? "step";
}

/** Project one persisted thought into a timeline item with exact metadata. */
export function activityFromThought(thought: ChatThoughtLike): ChatActivityItem {
  const kind = activityKind(thought.metadata);
  const query = metadataText(thought.metadata, "query");
  const url = metadataText(thought.metadata, "url");
  const title = metadataText(thought.metadata, "title");
  const label = CHAT_ACTIVITY_LABELS[kind];
  const node = metadataText(thought.metadata, "node");
  const activity = metadataText(thought.metadata, "activity");

  if (kind === "search_query") {
    return {
      id: thought.id,
      kind,
      label,
      content: query ?? thought.content,
      detail: node ?? activity,
      metadata: thought.metadata,
    };
  }
  if (kind === "search_result") {
    return {
      id: thought.id,
      kind,
      label,
      content: thought.content,
      detail: query ? `Query: ${query}` : undefined,
      metadata: thought.metadata,
    };
  }
  if (kind === "source" || kind === "artifact") {
    return {
      id: thought.id,
      kind,
      label,
      content: title ?? thought.content,
      detail: url,
      href: url,
      metadata: thought.metadata,
    };
  }
  return {
    id: thought.id,
    kind,
    label,
    content: thought.content,
    detail: activity ?? node,
    metadata: thought.metadata,
  };
}

/** Build the typed chat timeline from persisted thoughts in replay order. */
export function buildChatActivities(thoughts: ChatThoughtLike[]): ChatActivityItem[] {
  return thoughts.map(activityFromThought);
}

function readableText(value: unknown): string | undefined {
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

/** Parse an artifact defensively; incomplete or unknown artifacts are ignored. */
export function parseChatArtifact(value: unknown): ChatArtifact | null {
  if (!value || typeof value !== "object") return null;
  const raw = value as Record<string, unknown>;
  if ((readableText(raw.type) ?? readableText(raw.kind)) !== "report") return null;
  const id = readableText(raw.report_id) ?? readableText(raw.id);
  if (!id) return null;
  const previewUrl =
    readableText(raw.preview_url) ??
    readableText(raw.url) ??
    `/reports/${encodeURIComponent(id)}`;
  const pdfUrl =
    readableText(raw.pdf_url) ?? `/api/v1/reports/${encodeURIComponent(id)}/pdf`;

  return {
    type: "report",
    id,
    report_id: readableText(raw.report_id) ?? id,
    version: readableText(raw.version) ?? null,
    title: readableText(raw.title) ?? "Analysis report",
    preview_url: previewUrl,
    url: previewUrl,
    pdf_url: pdfUrl,
    generated_at: readableText(raw.generated_at) ?? null,
    etag: readableText(raw.etag) ?? null,
  };
}

function rememberArtifact(
  artifacts: ChatArtifact[],
  candidate: ChatArtifact | null,
): void {
  if (!candidate) return;
  const index = artifacts.findIndex((artifact) => artifact.id === candidate.id);
  if (index >= 0) {
    artifacts[index] = candidate;
    return;
  }
  artifacts.push(candidate);
}

export type ChatPreviewLayout = {
  reportId: string | null;
  surface: "none" | "report-preview";
  rightSideColumn: false;
  chatVisible: true;
  composerEnabled: boolean;
};

/** Resolve the report id used by the dedicated preview surface. */
export function openReportPreview(
  artifact: Pick<ChatArtifact, "id" | "report_id">,
): string {
  return artifact.report_id || artifact.id;
}

/** Preview is an overlay surface; the chat column and composer stay available. */
export function reportPreviewLayout({
  reportId,
  composerEnabled,
}: {
  reportId: string | null;
  composerEnabled: boolean;
}): ChatPreviewLayout {
  return {
    reportId,
    surface: reportId ? "report-preview" : "none",
    rightSideColumn: false,
    chatVisible: true,
    composerEnabled,
  };
}

/** Collect artifacts from messages and task state so reload keeps the cards. */
export function collectChatArtifacts(state: ChatState): ChatArtifact[] {
  const artifacts: ChatArtifact[] = [];
  for (const message of state.messages) {
    const metadata = message.metadata_json ?? {};
    rememberArtifact(artifacts, parseChatArtifact(metadata.artifact ?? metadata));
    const reportId = readableText(metadata.report_id);
    if (reportId) {
      rememberArtifact(artifacts, parseChatArtifact({ type: "report", id: reportId }));
    }
  }

  const result = state.active_task?.result_json;
  if (result && typeof result === "object") {
    const nested = result.artifacts;
    if (nested && typeof nested === "object") {
      const values = nested as Record<string, unknown>;
      for (const key of Object.keys(values)) {
        rememberArtifact(artifacts, parseChatArtifact(values[key]));
      }
    }
    rememberArtifact(artifacts, parseChatArtifact(result.artifact));
  }
  return artifacts;
}
