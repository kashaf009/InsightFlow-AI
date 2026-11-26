import type { AgentTask, Conversation } from "@/lib/api/chat";

const TERMINAL_TASK_STATUSES = new Set([
  "completed",
  "failed",
  "cancelled",
  "paused",
  "stopped",
]);
export const OPTIMISTIC_CONVERSATION_PREFIX = "optimistic-";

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
