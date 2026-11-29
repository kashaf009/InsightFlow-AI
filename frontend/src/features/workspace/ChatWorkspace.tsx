"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useRef, useState } from "react";

import { useAppDispatch, useAppSelector } from "@/store/hooks";
import { setCurrentConversation, setMessages } from "@/store/slices/chatSlice";
import {
  addChatArtifact,
  addThought,
  setChatArtifacts,
  setCurrentTask,
  setNeedsHumanInput,
  setStreaming,
  setTaskControlStatus,
  setTaskEstimate,
  setThoughts,
} from "@/store/slices/agentSlice";
import {
  controlChatTask,
  createConversation,
  deleteConversation,
  getChatState,
  listConversations,
  sendChatAction,
  sendMessage,
  streamChatEvents,
  type ChatAction,
  type ChatArtifact,
  type ChatState,
  type Conversation,
  type StreamEvent,
  type Upload,
} from "@/lib/api/chat";
import { ApiError, formatApiError as formatError } from "@/lib/api/client";
import { downloadReportPdf, getReport, type ReportDetail } from "@/lib/api/reports";
import { openWorkspace } from "@/lib/api/workspace";

import { isSessionError, toRequestFailure, type RequestFailure } from "./States";
import { ReportPreviewSurface } from "./ReportPreviewSurface";

import {
  clearAllChatWorkspaces,
  clearChatWorkspace,
  readChatWorkspace,
  readChatWorkspaceBootstrap,
  updateChatDraft,
  writeChatWorkspace,
  writeChatWorkspaceBootstrap,
  type ChatDraftSnapshot,
} from "./chat-workspace-cache";
import {
  buildChatActivities,
  canComposerEdit,
  collectChatArtifacts,
  canComposerSend,
  canControlTask,
  commitOptimisticConversation,
  createOptimisticConversation,
  isOptimisticConversation,
  isStaleConversationResponse,
  openReportPreview,
  pickFallbackConversation,
  pickRestoredConversation,
  removeConversation,
  restoreConversation,
  CHAT_ACTIVITY_ICONS,
  parseChatArtifact,
  reportPreviewLayout,
  shouldIgnoreStreamEvent,
  shouldStartStreamFor,
  upsertConversation,
  workspaceConnectionMessage,
  type ChatActivityItem,
  withOptimisticConversation,
} from "./chat-workspace-model";
import { WorkspaceEmblem3D } from "./WorkspaceEmblem3D";
import { WorkspaceShell } from "./WorkspaceShell";

const CONVERSATION_KEY = "insightflow.chat.conversation";

const ACTION_LABELS: Record<ChatAction, string> = {
  dashboard: "Create dashboard",
  report: "Generate report",
  both: "Create both",
  follow_up: "Ask a follow-up",
};

const ACTION_ICONS: Record<ChatAction, string> = {
  dashboard: "dashboard",
  report: "description",
  both: "auto_awesome",
  follow_up: "forum",
};

const ACCEPTED_FILES = ".csv,.xlsx,.json,.ndjson,.jsonl,.pdf,.txt,.md,.markdown";

const ACTIVITY_EVENT_TYPES = new Set([
  "thought",
  "step",
  "search_query",
  "search_result",
  "source",
  "artifact",
]);
const TASK_SCOPED_EVENT_TYPES = new Set([
  "task",
  "eta",
  "paused",
  "stopped",
  "done",
  "human_input",
  "error",
  "artifact",
]);

export function ChatWorkspace({
  accessToken,
  cacheScope,
  onSessionExpired,
  onSignOut,
}: {
  accessToken: string;
  cacheScope: string;
  onSessionExpired: () => void;
  onSignOut: () => void;
}) {
  const dispatch = useAppDispatch();
  const { currentConversationId, messages } = useAppSelector((state) => state.chat);
  const { currentTask, thoughts, artifacts, needsHumanInput, humanPrompt, isStreaming } =
    useAppSelector((state) => state.agent);

  const [projectId, setProjectId] = useState<string | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [actions, setActions] = useState<ChatAction[]>([]);
  const [input, setInput] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [isControlling, setIsControlling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewReportId, setPreviewReportId] = useState<string | null>(null);
  const [previewReport, setPreviewReport] = useState<ReportDetail | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewFailure, setPreviewFailure] = useState<RequestFailure | null>(null);
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);
  const [isSwitchingConversation, setIsSwitchingConversation] = useState(false);
  const [isCreatingConversation, setIsCreatingConversation] = useState(false);
  const [deletingConversationId, setDeletingConversationId] = useState<string | null>(
    null,
  );
  const [conversationToDelete, setConversationToDelete] = useState<Conversation | null>(
    null,
  );

  const workspaceReady = Boolean(projectId);
  const projectIdRef = useRef<string | null>(null);
  const activeConversationRef = useRef<string | null>(null);
  const conversationsRef = useRef<Conversation[]>([]);
  const loadRequestRef = useRef(0);
  const createConversationRef = useRef(0);
  const isCreatingRef = useRef(false);
  const deleteRequestRef = useRef(0);
  const listVersionRef = useRef(0);
  const discardedOptimisticIdsRef = useRef<Set<string>>(new Set());
  const draftRef = useRef<Map<string, ChatDraftSnapshot>>(new Map());
  const filesRef = useRef<Map<string, File[]>>(new Map());

  const updateConversations = useCallback(
    (updater: (current: Conversation[]) => Conversation[]) => {
      const next = updater(conversationsRef.current);
      conversationsRef.current = next;
      setConversations(next);
      return next;
    },
    [],
  );

  const cacheOptions = useCallback(
    (conversationId: string) => ({ scope: cacheScope, conversationId }),
    [cacheScope],
  );

  const readCachedState = useCallback(
    (conversationId: string) => readChatWorkspace(cacheOptions(conversationId)),
    [cacheOptions],
  );

  const writeCachedState = useCallback(
    (state: ChatState, draft?: ChatDraftSnapshot | null) =>
      writeChatWorkspace(cacheOptions(state.conversation.id), state, draft),
    [cacheOptions],
  );

  const removeCachedState = useCallback(
    (conversationId: string) => {
      clearChatWorkspace(cacheOptions(conversationId));
      draftRef.current.delete(conversationId);
      filesRef.current.delete(conversationId);
    },
    [cacheOptions],
  );

  const persistDraft = useCallback(
    (conversationId: string | null, text: string, attachedFiles: File[]) => {
      if (!conversationId) return;
      const draft: ChatDraftSnapshot = {
        text,
        attachmentNames: attachedFiles.map((file) => file.name),
        updatedAt: Date.now(),
      };
      draftRef.current.set(conversationId, draft);
      filesRef.current.set(conversationId, attachedFiles);
      updateChatDraft(cacheOptions(conversationId), draft);
    },
    [cacheOptions],
  );

  const restoreDraft = useCallback(
    (conversationId: string, cachedDraft?: ChatDraftSnapshot | null) => {
      const draft = cachedDraft ?? draftRef.current.get(conversationId) ?? null;
      setInput(draft?.text ?? "");
      setFiles(filesRef.current.get(conversationId) ?? []);
    },
    [],
  );

  const handleSignOut = useCallback(() => {
    clearAllChatWorkspaces();
    draftRef.current.clear();
    filesRef.current.clear();
    conversationsRef.current = [];
    projectIdRef.current = null;
    onSignOut();
  }, [onSignOut]);

  const streamRef = useRef<AbortController | null>(null);
  const streamRunRef = useRef(0);
  const isControllingRef = useRef(false);
  const activeTaskIdRef = useRef<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    activeTaskIdRef.current = currentTask?.id ?? null;
  }, [currentTask]);

  const stopStream = useCallback(() => {
    streamRunRef.current += 1;
    streamRef.current?.abort();
    streamRef.current = null;
    dispatch(setStreaming(false));
  }, [dispatch]);

  const applyState = useCallback(
    (state: ChatState, draft?: ChatDraftSnapshot | null) => {
      writeCachedState(state, draft);
      if (draft !== undefined) {
        restoreDraft(state.conversation.id, draft);
      }
      dispatch(
        setMessages(
          state.messages.map((message) => ({
            id: message.id,
            conversationId: message.conversation_id,
            role: message.role,
            content: message.content,
            contentType: message.content_type as
              | "text"
              | "thought"
              | "tool_call"
              | "tool_result"
              | "file",
            metadata: message.metadata_json,
            createdAt: message.created_at,
          })),
        ),
      );
      dispatch(setChatArtifacts(collectChatArtifacts(state)));
      dispatch(
        setThoughts(
          state.thoughts.map((thought) => ({
            id: thought.id,
            taskId: thought.task_id,
            thoughtType: thought.thought_type as
              | "thought"
              | "action"
              | "tool_call"
              | "observation"
              | "summary",
            content: thought.content,
            metadata: thought.metadata_json ?? {},
            createdAt: thought.created_at,
          })),
        ),
      );
      setUploads(state.uploads);
      setActions(state.actions);
      if (state.active_task) {
        dispatch(
          setCurrentTask({
            id: state.active_task.id,
            conversationId: state.active_task.conversation_id,
            taskType: state.active_task.task_type as
              | "upload_process"
              | "clean_validate"
              | "analyze"
              | "create_dashboard"
              | "create_report",
            status: state.active_task.status as
              | "pending"
              | "running"
              | "waiting_human"
              | "paused"
              | "stopped"
              | "completed"
              | "failed"
              | "cancelled",
            progressPercent: state.active_task.progress_percent,
            currentStep: state.active_task.current_step,
            estimateRangeLabel: state.active_task.estimate_range_label ?? null,
            estimatedRemainingSeconds:
              state.active_task.estimated_remaining_seconds ?? null,
            estimatedTotalSeconds: state.active_task.estimated_total_seconds ?? null,
            result: state.active_task.result_json,
            error: state.active_task.error_json,
          }),
        );
      } else {
        dispatch(setCurrentTask(null));
      }
      dispatch(
        setNeedsHumanInput({
          needs: state.needs_human_input,
          prompt: state.human_prompt,
        }),
      );
    },
    [dispatch, restoreDraft, writeCachedState],
  );

  /**
   * Paint the cached workspace before the network call. The server response
   * reconciles afterwards, so a refresh never shows an empty shell.
   */
  const hydrateCachedWorkspace = useCallback(() => {
    const cached = readChatWorkspaceBootstrap({ scope: cacheScope });
    if (!cached || !cached.projectId) return null;
    projectIdRef.current = cached.projectId;
    setProjectId(cached.projectId);
    updateConversations(() => cached.conversations);
    const stored =
      typeof window !== "undefined"
        ? window.localStorage.getItem(CONVERSATION_KEY)
        : null;
    const selected = pickRestoredConversation(
      cached.conversations,
      stored ?? cached.selectedConversationId,
    );
    if (!selected) return cached;
    activeConversationRef.current = selected.id;
    dispatch(setCurrentConversation(selected.id));
    if (typeof window !== "undefined") {
      window.localStorage.setItem(CONVERSATION_KEY, selected.id);
    }
    const state = readCachedState(selected.id);
    if (state) applyState(state.state, state.draft);
    return cached;
  }, [applyState, cacheScope, dispatch, readCachedState, updateConversations]);

  // Keep the cached shell in step with the live project, list, and selection.
  useEffect(() => {
    if (!projectId) return;
    writeChatWorkspaceBootstrap(
      { scope: cacheScope },
      {
        projectId,
        conversations,
        selectedConversationId: currentConversationId,
      },
    );
  }, [cacheScope, conversations, currentConversationId, projectId]);

  const closeReportPreview = useCallback(() => {
    setPreviewReportId(null);
    setPreviewReport(null);
    setPreviewFailure(null);
    setPreviewLoading(false);
  }, []);

  const loadPreviewReport = useCallback(
    async (reportId: string) => {
      setPreviewLoading(true);
      setPreviewFailure(null);
      setPreviewReport(null);
      try {
        setPreviewReport(await getReport(accessToken, reportId));
      } catch (caught) {
        if (isSessionError(caught)) {
          onSessionExpired();
          closeReportPreview();
        } else {
          setPreviewFailure(toRequestFailure(caught));
        }
      } finally {
        setPreviewLoading(false);
      }
    },
    [accessToken, closeReportPreview, onSessionExpired],
  );

  const openReportPreviewForArtifact = useCallback(
    (artifact: ChatArtifact) => {
      const reportId = openReportPreview(artifact);
      setPreviewReportId(reportId);
      void loadPreviewReport(reportId);
    },
    [loadPreviewReport],
  );

  const clearConversationView = useCallback(() => {
    dispatch(setMessages([]));
    dispatch(setThoughts([]));
    dispatch(setChatArtifacts([]));
    dispatch(setCurrentTask(null));
    dispatch(setNeedsHumanInput({ needs: false, prompt: null }));
    setUploads([]);
    setActions([]);
    setInput("");
    setFiles([]);
    setError(null);
    closeReportPreview();
  }, [closeReportPreview, dispatch]);

  const loadState = useCallback(
    async (
      activeProjectId: string,
      conversationId: string,
      options?: { silent?: boolean },
    ) => {
      const requestId = ++loadRequestRef.current;
      const isStale = () =>
        isStaleConversationResponse({
          conversationId,
          activeConversationId: activeConversationRef.current,
          requestId,
          currentRequestId: loadRequestRef.current,
        });
      try {
        const state = await getChatState(accessToken, activeProjectId, conversationId);
        if (isStale()) return null;
        const cachedDraft =
          readCachedState(conversationId)?.draft ??
          draftRef.current.get(conversationId) ??
          undefined;
        applyState(state, cachedDraft);
        return state;
      } catch (caught) {
        if (isStale()) return null;
        if (caught instanceof ApiError && caught.status === 401) {
          onSessionExpired();
          return null;
        }
        if (!options?.silent) {
          setError(formatError(caught, "The conversation could not be loaded."));
        }
        return null;
      }
    },
    [accessToken, applyState, onSessionExpired, readCachedState],
  );

  const startStream = useCallback(
    (activeProjectId: string, conversationId: string) => {
      stopStream();
      const isStale = () =>
        isStaleConversationResponse({
          conversationId,
          activeConversationId: activeConversationRef.current,
        });
      if (isStale()) return;
      const controller = new AbortController();
      const runId = streamRunRef.current;
      streamRef.current = controller;
      dispatch(setStreaming(true));

      void streamChatEvents({
        accessToken,
        projectId: activeProjectId,
        sessionId: conversationId,
        signal: controller.signal,
        onEvent: (event: StreamEvent) => {
          if (isStale()) return;
          if (
            shouldIgnoreStreamEvent({
              runId,
              currentRunId: streamRunRef.current,
              eventTaskId: TASK_SCOPED_EVENT_TYPES.has(event.type)
                ? (event.task?.id ?? event.task_id)
                : undefined,
              activeTaskId: activeTaskIdRef.current,
            })
          ) {
            return;
          }
          if (event.type === "artifact") {
            const artifact = parseChatArtifact(event.artifact ?? event.metadata);
            if (artifact) {
              dispatch(addChatArtifact(artifact));
            }
            if (event.content) {
              dispatch(
                addThought({
                  id: event.id ?? `${Date.now()}`,
                  taskId: event.task_id ?? "",
                  thoughtType: (event.thought_type ?? "thought") as
                    | "thought"
                    | "action"
                    | "tool_call"
                    | "observation"
                    | "summary",
                  content: event.content,
                  metadata: event.metadata ?? {},
                  createdAt: event.created_at ?? new Date().toISOString(),
                }),
              );
            }
            return;
          }
          if (ACTIVITY_EVENT_TYPES.has(event.type) && event.content) {
            dispatch(
              addThought({
                id: event.id ?? `${Date.now()}`,
                taskId: event.task_id ?? "",
                thoughtType: (event.thought_type ?? "thought") as
                  | "thought"
                  | "action"
                  | "tool_call"
                  | "observation"
                  | "summary",
                content: event.content,
                metadata: event.metadata ?? {},
                createdAt: event.created_at ?? new Date().toISOString(),
              }),
            );
            return;
          }
          if (event.type === "task" && event.task) {
            dispatch(
              setCurrentTask({
                id: event.task.id,
                conversationId,
                taskType: "upload_process",
                status: event.task.status as
                  | "pending"
                  | "running"
                  | "waiting_human"
                  | "paused"
                  | "stopped"
                  | "completed"
                  | "failed"
                  | "cancelled",
                progressPercent: event.task.progress_percent,
                currentStep: event.task.current_step,
                estimateRangeLabel: event.task.estimate_range_label ?? null,
                estimatedRemainingSeconds: event.task.estimated_remaining_seconds ?? null,
                estimatedTotalSeconds: event.task.estimated_total_seconds ?? null,
                error: event.task.error,
              }),
            );
            return;
          }
          if (event.type === "eta") {
            dispatch(
              setTaskEstimate({
                estimateRangeLabel: event.estimate_range_label ?? null,
                estimatedRemainingSeconds: event.estimated_remaining_seconds ?? null,
                estimatedTotalSeconds: event.estimated_total_seconds ?? null,
              }),
            );
            return;
          }
          if (event.type === "human_input") {
            dispatch(setNeedsHumanInput({ needs: true, prompt: event.prompt ?? null }));
            setActions(event.actions ?? []);
            stopStream();
            void loadState(activeProjectId, conversationId);
            return;
          }
          if (event.type === "error") {
            setError(formatError(event.error, "The analysis could not be completed."));
            return;
          }
          if (event.type === "paused" || event.type === "stopped") {
            dispatch(setTaskControlStatus(event.type));
            stopStream();
            void loadState(activeProjectId, conversationId);
            return;
          }
          if (event.type === "done") {
            stopStream();
            void loadState(activeProjectId, conversationId);
          }
        },
      })
        .catch((caught) => {
          if (controller.signal.aborted || runId !== streamRunRef.current || isStale()) {
            return;
          }
          if (caught instanceof ApiError && caught.status === 401) {
            onSessionExpired();
            return;
          }
          setError(
            formatError(
              caught,
              "The live analysis stream disconnected. Reconnecting is safe.",
            ),
          );
        })
        .finally(() => {
          if (
            runId === streamRunRef.current &&
            !controller.signal.aborted &&
            !isStale()
          ) {
            dispatch(setStreaming(false));
          }
        });
    },
    [accessToken, dispatch, loadState, onSessionExpired, stopStream],
  );

  const initializeWorkspace = useCallback(
    async (isCancelled?: () => boolean) => {
      stopStream();
      const cachedBootstrap = hydrateCachedWorkspace();
      setIsLoading(!cachedBootstrap);
      setError(null);
      if (!cachedBootstrap) setProjectId(null);
      try {
        const workspace = await openWorkspace(accessToken);
        if (isCancelled?.()) return;
        if (!workspace.project_id) {
          setError(workspaceConnectionMessage(null));
          return;
        }
        projectIdRef.current = workspace.project_id;
        setProjectId(workspace.project_id);
        const available = workspace.conversations;
        if (available.length === 0) {
          setError(workspaceConnectionMessage(null));
          return;
        }
        if (isCancelled?.()) return;
        updateConversations(() => available);

        const stored =
          typeof window !== "undefined"
            ? window.localStorage.getItem(CONVERSATION_KEY)
            : null;
        const selected = pickRestoredConversation(
          available,
          stored ?? cachedBootstrap?.selectedConversationId ?? null,
        );
        if (!selected) return;
        activeConversationRef.current = selected.id;
        dispatch(setCurrentConversation(selected.id));
        if (typeof window !== "undefined") {
          window.localStorage.setItem(CONVERSATION_KEY, selected.id);
        }
        const cached = readCachedState(selected.id);
        if (cached) {
          applyState(cached.state, cached.draft);
        } else {
          clearConversationView();
        }
        // Reconcile with the server silently; the cached snapshot stays visible.
        const state = await loadState(
          workspace.project_id,
          selected.id,
          cachedBootstrap ? { silent: true } : undefined,
        );
        if (
          state &&
          !isStaleConversationResponse({
            conversationId: selected.id,
            activeConversationId: activeConversationRef.current,
          }) &&
          shouldStartStreamFor(state.active_task)
        ) {
          startStream(workspace.project_id, selected.id);
        }
      } catch (caught) {
        if (caught instanceof ApiError && caught.status === 401) {
          onSessionExpired();
          return;
        }
        // A cached workspace remains usable; surface a reconnect banner only.
        setError(workspaceConnectionMessage(caught));
      } finally {
        if (!isCancelled?.()) setIsLoading(false);
      }
    },
    [
      accessToken,
      applyState,
      clearConversationView,
      dispatch,
      hydrateCachedWorkspace,
      loadState,
      onSessionExpired,
      readCachedState,
      startStream,
      stopStream,
      updateConversations,
    ],
  );

  useEffect(() => {
    let cancelled = false;
    void initializeWorkspace(() => cancelled);
    return () => {
      cancelled = true;
      stopStream();
    };
  }, [initializeWorkspace, stopStream]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, thoughts, needsHumanInput]);

  useEffect(() => {
    if (!isHistoryOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setIsHistoryOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isHistoryOpen]);

  async function refreshConversations(activeProjectId: string) {
    const version = listVersionRef.current;
    try {
      const listed = await listConversations(accessToken, activeProjectId);
      if (
        version !== listVersionRef.current ||
        activeProjectId !== projectIdRef.current
      ) {
        return;
      }
      updateConversations(() => listed);
    } catch {
      // The list is a convenience; the active conversation stays usable.
    }
  }

  async function handleSend() {
    if ((!input.trim() && files.length === 0) || isSending) return;
    if (isCreatingConversation || isCreatingRef.current) {
      setError("A new conversation is starting. Your message is still saved as a draft.");
      return;
    }
    if (isSwitchingConversation) {
      setError("This conversation is loading. Your message is still saved as a draft.");
      return;
    }
    if (!projectId) {
      setError("The workspace is not ready. Wait for it to load or use Retry.");
      return;
    }
    if (!workspaceReady) {
      setError("The workspace is not ready. Check the connection and try again.");
      return;
    }

    const content = input;
    const attached = files;
    setInput("");
    setFiles([]);
    if (fileInputRef.current) fileInputRef.current.value = "";
    setIsSending(true);
    setError(null);

    let targetConversationId: string | null =
      activeConversationRef.current ?? currentConversationId;
    try {
      let conversationId = targetConversationId;
      if (!conversationId) {
        const conversation = await createConversation(
          accessToken,
          projectId,
          "New analysis",
        );
        conversationId = conversation.id;
        activeConversationRef.current = conversation.id;
        dispatch(setCurrentConversation(conversation.id));
        if (typeof window !== "undefined") {
          window.localStorage.setItem(CONVERSATION_KEY, conversation.id);
        }
        listVersionRef.current += 1;
        updateConversations((current) => upsertConversation(current, conversation));
      } else {
        activeConversationRef.current = conversationId;
      }
      targetConversationId = conversationId;
      persistDraft(conversationId, "", []);

      const response = await sendMessage(
        accessToken,
        projectId,
        conversationId,
        content,
        attached,
      );
      await loadState(projectId, conversationId);
      void refreshConversations(projectId);
      if (
        response.task_id &&
        !isStaleConversationResponse({
          conversationId,
          activeConversationId: activeConversationRef.current,
        })
      ) {
        startStream(projectId, conversationId);
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        onSessionExpired();
        return;
      }
      setError(formatError(caught, "Your message could not be sent. Try again."));
      setInput(content);
      setFiles(attached);
      persistDraft(targetConversationId, content, attached);
    } finally {
      setIsSending(false);
    }
  }

  async function handleAction(action: ChatAction) {
    if (!projectId || !currentConversationId || isSending) return;
    const actionConversationId = currentConversationId;
    setIsSending(true);
    setError(null);
    dispatch(setNeedsHumanInput({ needs: false, prompt: null }));
    try {
      await sendChatAction(accessToken, projectId, actionConversationId, action);
      await loadState(projectId, actionConversationId);
      if (
        isStaleConversationResponse({
          conversationId: actionConversationId,
          activeConversationId: activeConversationRef.current,
        })
      ) {
        return;
      }
      if (action === "follow_up") {
        composerRef.current?.focus();
      } else {
        startStream(projectId, actionConversationId);
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        onSessionExpired();
        return;
      }
      setError(formatError(caught, "Your decision could not be saved. Try again."));
    } finally {
      setIsSending(false);
    }
  }

  async function handleTaskControl(action: "pause" | "stop") {
    if (!projectId || !currentConversationId || isControllingRef.current) return;
    const controlConversationId = currentConversationId;
    if (
      isStaleConversationResponse({
        conversationId: controlConversationId,
        activeConversationId: activeConversationRef.current,
      })
    ) {
      return;
    }
    const taskId = currentTask?.id;
    if (!taskId) {
      await loadState(projectId, controlConversationId, { silent: true });
      return;
    }

    isControllingRef.current = true;
    setIsControlling(true);
    stopStream();
    dispatch(setTaskControlStatus(action === "pause" ? "paused" : "stopped"));
    setError(null);
    try {
      const response = await controlChatTask(
        accessToken,
        projectId,
        controlConversationId,
        action,
        taskId,
      );
      if (response.status === "idle") {
        await loadState(projectId, controlConversationId, { silent: true });
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        onSessionExpired();
        return;
      }
      setError(
        formatError(
          caught,
          action === "pause"
            ? "The task could not be paused. Try again."
            : "The task could not be stopped. Try again.",
        ),
      );
      await loadState(projectId, controlConversationId, { silent: true });
    } finally {
      isControllingRef.current = false;
      setIsControlling(false);
    }
  }

  async function handleNewConversation() {
    if (!projectId || isCreatingRef.current) return;
    const createToken = ++createConversationRef.current;
    isCreatingRef.current = true;
    const optimistic = createOptimisticConversation(projectId, createToken);
    const previousConversationId = activeConversationRef.current;
    if (previousConversationId) {
      persistDraft(previousConversationId, input, files);
    }
    setIsHistoryOpen(false);
    stopStream();
    loadRequestRef.current += 1;
    listVersionRef.current += 1;
    activeConversationRef.current = optimistic.id;
    dispatch(setCurrentConversation(optimistic.id));
    updateConversations((current) => withOptimisticConversation(current, optimistic));
    clearConversationView();
    setIsCreatingConversation(true);
    try {
      const conversation = await createConversation(
        accessToken,
        projectId,
        "New analysis",
      );
      if (createToken !== createConversationRef.current) return;
      if (discardedOptimisticIdsRef.current.has(optimistic.id)) return;
      updateConversations((current) =>
        commitOptimisticConversation(current, optimistic.id, conversation),
      );
      if (activeConversationRef.current === optimistic.id) {
        activeConversationRef.current = conversation.id;
        dispatch(setCurrentConversation(conversation.id));
        if (typeof window !== "undefined") {
          window.localStorage.setItem(CONVERSATION_KEY, conversation.id);
        }
      }
    } catch (caught) {
      if (createToken !== createConversationRef.current) return;
      updateConversations((current) => removeConversation(current, optimistic.id));
      if (activeConversationRef.current === optimistic.id) {
        activeConversationRef.current = null;
        dispatch(setCurrentConversation(null));
        const previous = conversationsRef.current.find(
          (item) => item.id === previousConversationId,
        );
        if (previous) selectConversation(previous);
      }
      if (caught instanceof ApiError && caught.status === 401) {
        onSessionExpired();
        return;
      }
      setError(formatError(caught, "A new conversation could not be started."));
    } finally {
      discardedOptimisticIdsRef.current.delete(optimistic.id);
      if (createToken === createConversationRef.current) {
        isCreatingRef.current = false;
        setIsCreatingConversation(false);
      }
    }
  }

  function selectConversation(conversation: Conversation) {
    if (!projectId) return;
    const alreadyActive = activeConversationRef.current === conversation.id;
    if (alreadyActive && !isSwitchingConversation) return;
    const previousConversationId = activeConversationRef.current;
    if (
      previousConversationId &&
      !isOptimisticConversation({ id: previousConversationId })
    ) {
      persistDraft(previousConversationId, input, files);
    }
    const isStale = () =>
      isStaleConversationResponse({
        conversationId: conversation.id,
        activeConversationId: activeConversationRef.current,
      });
    setIsHistoryOpen(false);
    stopStream();
    loadRequestRef.current += 1;
    activeConversationRef.current = conversation.id;
    dispatch(setCurrentConversation(conversation.id));
    setError(null);
    setIsSwitchingConversation(false);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(CONVERSATION_KEY, conversation.id);
    }
    const cached = readCachedState(conversation.id);
    if (cached) {
      applyState(cached.state, cached.draft);
      if (shouldStartStreamFor(cached.state.active_task)) {
        startStream(projectId, conversation.id);
      }
      void loadState(projectId, conversation.id, { silent: true }).then((state) => {
        if (!state || isStale()) return;
        if (shouldStartStreamFor(state.active_task)) {
          startStream(projectId, conversation.id);
        } else {
          // Fresh state says no active work; stop any optimistically started stream.
          stopStream();
        }
      });
      return;
    }
    clearConversationView();
    restoreDraft(conversation.id);
    setIsSwitchingConversation(true);
    void loadState(projectId, conversation.id)
      .then((state) => {
        if (!state || isStale()) return;
        if (shouldStartStreamFor(state.active_task)) {
          startStream(projectId, conversation.id);
        }
      })
      .finally(() => {
        if (!isStale()) setIsSwitchingConversation(false);
      });
  }

  async function handleDeleteConversation(conversation: Conversation) {
    if (!projectId || deletingConversationId) return;

    const deleteToken = ++deleteRequestRef.current;
    const previousConversations = conversationsRef.current;
    const wasActive = activeConversationRef.current === conversation.id;
    const isOptimistic = isOptimisticConversation(conversation);
    const remaining = removeConversation(previousConversations, conversation.id);
    const fallback = wasActive ? pickFallbackConversation(remaining) : null;

    setDeletingConversationId(conversation.id);
    setError(null);
    if (wasActive) {
      stopStream();
      loadRequestRef.current += 1;
    }
    if (isOptimistic) {
      discardedOptimisticIdsRef.current.add(conversation.id);
    }
    listVersionRef.current += 1;
    updateConversations(() => remaining);
    removeCachedState(conversation.id);

    if (wasActive) {
      activeConversationRef.current = null;
      dispatch(setCurrentConversation(null));
      clearConversationView();
      if (fallback) {
        selectConversation(fallback);
      } else if (typeof window !== "undefined") {
        window.localStorage.removeItem(CONVERSATION_KEY);
      }
    }

    try {
      if (!isOptimistic) {
        await deleteConversation(accessToken, projectId, conversation.id);
      }
      if (deleteToken !== deleteRequestRef.current) return;
      const withoutDeleted = updateConversations((current) =>
        removeConversation(current, conversation.id),
      );
      if (withoutDeleted.length === 0 && !isOptimistic) {
        await handleNewConversation();
      }
    } catch (caught) {
      if (deleteToken !== deleteRequestRef.current) return;
      if (!isOptimistic) {
        updateConversations((current) =>
          restoreConversation(current, previousConversations, conversation.id),
        );
        const restoreSelection =
          wasActive &&
          (fallback
            ? activeConversationRef.current === fallback.id
            : activeConversationRef.current === null);
        if (restoreSelection) selectConversation(conversation);
      }
      if (caught instanceof ApiError && caught.status === 401) {
        onSessionExpired();
        return;
      }
      setError(formatError(caught, "The conversation could not be deleted."));
    } finally {
      if (deleteToken === deleteRequestRef.current) {
        setDeletingConversationId(null);
        setConversationToDelete(null);
      }
    }
  }

  function requestDeleteConversation(conversation: Conversation) {
    if (deletingConversationId) return;
    setConversationToDelete(conversation);
  }

  function closeDeleteDialog() {
    if (deletingConversationId) return;
    setConversationToDelete(null);
  }

  async function confirmDeleteConversation() {
    if (!conversationToDelete) return;
    await handleDeleteConversation(conversationToDelete);
  }

  useEffect(() => {
    if (!conversationToDelete) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !deletingConversationId) {
        setConversationToDelete(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [conversationToDelete, deletingConversationId]);

  const hasConversation = Boolean(currentConversationId);
  const showWorkspaceError = !workspaceReady && !isLoading;
  const isConversationBusy = isSwitchingConversation || isCreatingConversation;
  const canType = canComposerEdit({ workspaceReady, isLoading });
  const canSend = canComposerSend({
    workspaceReady,
    isSending,
    isCreatingConversation,
    isSwitchingConversation,
    hasContent: Boolean(input.trim() || files.length > 0),
  });
  const previewLayout = reportPreviewLayout({
    reportId: previewReportId,
    composerEnabled: canSend,
  });
  const canControlTaskRun = canControlTask({
    isStreaming,
    status: currentTask?.status ?? null,
    isControlling,
  });
  const activityItems = buildChatActivities(thoughts.slice(-8));
  const showEmptyPrompt =
    workspaceReady &&
    !isLoading &&
    !isConversationBusy &&
    messages.length === 0 &&
    thoughts.length === 0;

  return (
    <WorkspaceShell activeSection="chat" onSignOut={handleSignOut}>
      <div className="flex h-[calc(100dvh-70px)] min-h-0">
        <aside
          aria-label="Chat history"
          className="hidden w-64 shrink-0 flex-col border-r border-[#1b3d6b] bg-[#06142b] lg:flex"
        >
          <div className="flex items-center justify-between border-b border-[#1b3d6b] px-4 py-4">
            <span className="text-[12px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
              Chat history
            </span>
            <button
              aria-label="Start a new chat"
              className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[#7dd3fc] transition-colors hover:bg-[#12305c] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
              disabled={!workspaceReady || isCreatingConversation}
              onClick={() => void handleNewConversation()}
              title="New chat"
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[18px]">
                add_comment
              </span>
            </button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-2">
            {conversations.map((conversation) => {
              const active = conversation.id === currentConversationId;
              const isDeleting = deletingConversationId === conversation.id;
              return (
                <div
                  className={`mb-1 flex items-start gap-1 rounded-lg transition-colors ${
                    active
                      ? "bg-[#0f3a63]/55 shadow-[inset_2px_0_0_#38bdf8]"
                      : "hover:bg-[#12305c]"
                  }`}
                  key={conversation.id}
                >
                  <button
                    className="flex min-w-0 flex-1 flex-col items-start gap-1 rounded-lg px-3 py-2.5 text-left focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                    onClick={() => selectConversation(conversation)}
                    type="button"
                  >
                    <span
                      className={`w-full truncate text-[13px] font-medium ${
                        active ? "text-[#eef7ff]" : "text-[#b6c9e2]"
                      }`}
                    >
                      {conversation.title || "Untitled analysis"}
                    </span>
                    <span className="text-[11px] text-[#7f9ab9]">
                      {formatTimestamp(conversation.updated_at)}
                    </span>
                  </button>
                  <button
                    aria-label={`Delete ${conversation.title || "Untitled analysis"}`}
                    className="mr-1 mt-2 inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[#7f9ab9] transition-colors hover:bg-[#3a1620] hover:text-[#fca5a5] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                    disabled={
                      isDeleting || isSwitchingConversation || isCreatingConversation
                    }
                    onClick={() => requestDeleteConversation(conversation)}
                    title="Delete conversation"
                    type="button"
                  >
                    <span aria-hidden="true" className="ws-icon text-[16px]">
                      {isDeleting ? "hourglass_top" : "delete"}
                    </span>
                  </button>
                </div>
              );
            })}
          </div>
        </aside>

        <section className="flex min-w-0 flex-1 flex-col">
          <header className="border-b border-[#1b3d6b] bg-[#020a1a]/95 px-5 py-4 backdrop-blur sm:px-8">
            <div className="mx-auto flex w-full max-w-[900px] flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-3">
                  <WorkspaceEmblem3D className="ws-emblem--header" variant="chat" />
                  <div>
                    <h1 className="font-display text-[24px] leading-8 text-[#eef7ff]">
                      Data analyst
                    </h1>
                    <p className="text-[13px] leading-5 text-[#93aac8]">
                      Upload a document and the agent will clean, validate, and analyze
                      it.
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2 lg:hidden">
                  <button
                    aria-label="Open chat history"
                    className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                    disabled={!workspaceReady}
                    onClick={() => setIsHistoryOpen(true)}
                    type="button"
                  >
                    <span aria-hidden="true" className="ws-icon text-[17px]">
                      history
                    </span>
                    Chat history
                  </button>
                  <button
                    aria-label="Start a new chat"
                    className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-3 py-2 text-[13px] font-medium text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                    disabled={!workspaceReady || isCreatingConversation}
                    onClick={() => void handleNewConversation()}
                    title="New chat"
                    type="button"
                  >
                    <span aria-hidden="true" className="ws-icon text-[17px]">
                      add_comment
                    </span>
                    New chat
                  </button>
                </div>
              </div>
              {currentTask && currentTask.status !== "completed" ? (
                <div className="flex items-center gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="mb-1 flex items-center justify-between gap-3 text-[12px] text-[#93aac8]">
                      <span className="truncate">
                        {currentTask.currentStep || "Working…"}
                      </span>
                      <span className="shrink-0">
                        {currentTask.estimateRangeLabel
                          ? `${currentTask.estimateRangeLabel} · `
                          : ""}
                        {currentTask.progressPercent}%
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#1b3d6b]">
                      <div
                        className="h-full rounded-full bg-[#38bdf8] transition-all duration-500"
                        style={{ width: `${currentTask.progressPercent}%` }}
                      />
                    </div>
                  </div>
                  {canControlTaskRun ? (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        aria-label="Pause analysis"
                        className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#2a5486] bg-[#071733]/85 px-2.5 py-1.5 text-[12px] font-medium text-[#b6c9e2] transition-colors hover:bg-[#10294f] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                        disabled={isControlling}
                        onClick={() => void handleTaskControl("pause")}
                        type="button"
                      >
                        <span aria-hidden="true" className="ws-icon text-[15px]">
                          pause
                        </span>
                        Pause
                      </button>
                      <button
                        aria-label="Stop analysis"
                        className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#5a4a24] bg-[#2a2312]/80 px-2.5 py-1.5 text-[12px] font-medium text-[#fcd34d] transition-colors hover:bg-[#3a2f18] focus:outline-none focus:ring-2 focus:ring-[#fcd34d] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                        disabled={isControlling}
                        onClick={() => void handleTaskControl("stop")}
                        type="button"
                      >
                        <span aria-hidden="true" className="ws-icon text-[15px]">
                          stop
                        </span>
                        Stop
                      </button>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>
          </header>

          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-6 sm:px-8">
            <div className="mx-auto flex w-full max-w-[900px] flex-col gap-5">
              {isLoading ? <LoadingConversation /> : null}

              {isCreatingConversation ? (
                <section
                  aria-live="polite"
                  className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 px-5 py-4"
                >
                  <div className="flex items-center gap-3 text-[13px] text-[#93aac8]">
                    <span
                      aria-hidden="true"
                      className="ws-icon animate-pulse text-[18px] text-[#38bdf8]"
                    >
                      forum
                    </span>
                    Starting a new conversation…
                  </div>
                </section>
              ) : null}

              {isSwitchingConversation &&
              messages.length === 0 &&
              thoughts.length === 0 ? (
                <section
                  aria-live="polite"
                  className="rounded-xl border border-[#1b3d6b] bg-[#071733]/85 px-5 py-4"
                >
                  <div className="flex items-center gap-3 text-[13px] text-[#93aac8]">
                    <span
                      aria-hidden="true"
                      className="ws-icon animate-pulse text-[18px] text-[#38bdf8]"
                    >
                      sync
                    </span>
                    Loading conversation…
                  </div>
                </section>
              ) : isSwitchingConversation ? (
                <div
                  aria-live="polite"
                  className="flex items-center gap-2 rounded-lg border border-[#1b3d6b] bg-[#0a1e3e] px-3 py-2 text-[12px] text-[#93aac8]"
                >
                  <span
                    aria-hidden="true"
                    className="ws-icon animate-pulse text-[15px] text-[#38bdf8]"
                  >
                    sync
                  </span>
                  Updating conversation…
                </div>
              ) : null}

              {showWorkspaceError ? (
                <section
                  aria-live="assertive"
                  className="rounded-xl border border-[#3a1620] bg-[#071733]/85 p-5"
                  data-ws-reveal
                  role="alert"
                >
                  <p className="text-[12px] font-semibold uppercase tracking-[0.1em] text-[#fca5a5]">
                    Reconnecting to your workspace
                  </p>
                  <p className="mt-2 text-[14px] leading-6 text-[#b6c9e2]">
                    {error || workspaceConnectionMessage(null)}
                  </p>
                  <button
                    className="ws-btn3d ws-btn3d--primary mt-4 inline-flex items-center gap-1.5 rounded-lg bg-[#38bdf8] px-4 py-2 text-[13px] font-semibold text-[#03202a] transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                    onClick={() => void initializeWorkspace()}
                    type="button"
                  >
                    Retry
                  </button>
                </section>
              ) : null}

              {showEmptyPrompt ? (
                <EmptyConversation onAttach={() => fileInputRef.current?.click()} />
              ) : null}

              {messages.map((message) => (
                <MessageBubble key={message.id} message={message} />
              ))}

              {artifacts.length > 0 ? (
                <ChatArtifactList
                  accessToken={accessToken}
                  artifacts={artifacts.slice(-3)}
                  onError={setError}
                  onPreview={openReportPreviewForArtifact}
                />
              ) : null}

              {activityItems.length > 0 ? (
                <AgentActivity activities={activityItems} isStreaming={isStreaming} />
              ) : null}

              {needsHumanInput ? (
                <section
                  className="rounded-xl border border-[#5a4a24] bg-[#2a2312]/80 p-5 shadow-[0_1px_3px_rgba(0,8,14,0.35)]"
                  data-ws-reveal
                >
                  <p className="text-[12px] font-semibold uppercase tracking-[0.1em] text-[#fcd34d]">
                    Your decision
                  </p>
                  <h2 className="mt-1 font-display text-[20px] leading-7 text-[#eef7ff]">
                    What should I create next?
                  </h2>
                  {humanPrompt ? (
                    <p className="mt-2 whitespace-pre-line text-[14px] leading-6 text-[#b6c9e2]">
                      {humanPrompt}
                    </p>
                  ) : null}
                  <div className="mt-4 flex flex-wrap gap-2">
                    {(actions.length > 0
                      ? actions
                      : (["dashboard", "report", "both", "follow_up"] as ChatAction[])
                    ).map((action) => (
                      <button
                        className="ws-btn3d ws-btn3d--primary inline-flex items-center gap-1.5 rounded-lg bg-[#38bdf8] px-3.5 py-2 text-[13px] font-semibold text-[#03202a] transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:opacity-60"
                        disabled={isSending}
                        key={action}
                        onClick={() => void handleAction(action)}
                        type="button"
                      >
                        <span aria-hidden="true" className="ws-icon text-[17px]">
                          {ACTION_ICONS[action]}
                        </span>
                        {ACTION_LABELS[action]}
                      </button>
                    ))}
                  </div>
                </section>
              ) : null}

              {error && workspaceReady ? (
                <div
                  aria-live="assertive"
                  className="rounded-lg border border-[#3a1620] bg-[#071733]/85 px-4 py-3 text-[13px] text-[#fca5a5]"
                  role="alert"
                >
                  {error}
                </div>
              ) : null}

              <div ref={messagesEndRef} />
            </div>
          </div>

          <div className="border-t border-[#1b3d6b] bg-[#071733]/85 px-5 py-4 sm:px-8">
            <div className="mx-auto w-full max-w-[900px]">
              {uploads.length > 0 ? (
                <div className="mb-2">
                  <p className="mb-1 text-[11px] font-medium uppercase tracking-[0.06em] text-[#7f9ab9]">
                    Documents in this conversation
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {uploads.slice(-8).map((upload) => (
                      <span
                        className={`inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] ${
                          upload.status === "failed"
                            ? "bg-[#3a1620] text-[#fca5a5]"
                            : "bg-[#10294f] text-[#93aac8]"
                        }`}
                        key={upload.id}
                        title={
                          upload.error_code ? `Status: ${upload.status}` : upload.status
                        }
                      >
                        <span aria-hidden="true" className="ws-icon text-[14px]">
                          description
                        </span>
                        {upload.original_filename}
                        <span className="text-[10px] opacity-70">{upload.status}</span>
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}

              {files.length > 0 ? (
                <div className="mb-2 flex flex-wrap gap-1.5">
                  {files.map((file) => (
                    <span
                      className="inline-flex items-center gap-1 rounded bg-[#0f3a63] px-2 py-1 text-[11px] text-[#7dd3fc]"
                      key={`${file.name}-${file.size}`}
                    >
                      {file.name}
                      <button
                        aria-label={`Remove ${file.name}`}
                        className="ml-1 rounded p-0.5 hover:bg-[#1d4d78] focus:outline-none focus:ring-1 focus:ring-[#38bdf8]"
                        onClick={() => {
                          const nextFiles = files.filter((item) => item !== file);
                          setFiles(nextFiles);
                          persistDraft(activeConversationRef.current, input, nextFiles);
                        }}
                        type="button"
                      >
                        <span aria-hidden="true" className="ws-icon text-[13px]">
                          close
                        </span>
                      </button>
                    </span>
                  ))}
                </div>
              ) : null}

              <div className="ws-composer flex items-end gap-2 rounded-xl border border-[#2a5486] bg-[#071733]/85 p-2 focus-within:border-[#38bdf8] focus-within:ring-1 focus-within:ring-[#38bdf8]">
                <input
                  accept={ACCEPTED_FILES}
                  className="hidden"
                  multiple
                  onChange={(event) => {
                    const nextFiles = [...files, ...Array.from(event.target.files ?? [])];
                    setFiles(nextFiles);
                    persistDraft(activeConversationRef.current, input, nextFiles);
                  }}
                  ref={fileInputRef}
                  type="file"
                />
                <button
                  aria-label="Attach documents"
                  className="ws-btn3d ws-btn3d--ghost ws-btn3d--icon inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-[#93aac8] transition-colors hover:bg-[#10294f] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={!canType}
                  onClick={() => fileInputRef.current?.click()}
                  type="button"
                >
                  <span aria-hidden="true" className="ws-icon text-[20px]">
                    attach_file
                  </span>
                </button>
                <textarea
                  aria-label="Message the data analyst"
                  className="max-h-32 min-h-[40px] flex-1 resize-none bg-transparent px-1 py-2 text-[14px] leading-6 text-[#eef7ff] placeholder:text-[#7f9ab9] focus:outline-none disabled:cursor-not-allowed"
                  disabled={!canType}
                  onChange={(event) => {
                    setInput(event.target.value);
                    persistDraft(
                      activeConversationRef.current,
                      event.target.value,
                      files,
                    );
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      if (canSend) void handleSend();
                    }
                  }}
                  placeholder={
                    isCreatingConversation
                      ? "Starting a new conversation…"
                      : isSwitchingConversation
                        ? "Loading conversation…"
                        : !workspaceReady && !isLoading
                          ? "Workspace is not ready. Fix the connection above and retry."
                          : hasConversation
                            ? "Ask a follow-up or attach another document…"
                            : "Upload a document and tell the agent what to analyze…"
                  }
                  ref={composerRef}
                  rows={1}
                  value={input}
                />
                <button
                  className="ws-btn3d ws-btn3d--primary inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg bg-[#38bdf8] px-4 text-[13px] font-semibold text-[#03202a] transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={!canSend}
                  onClick={() => void handleSend()}
                  type="button"
                >
                  {isSending ? "Sending…" : "Send"}
                  <span aria-hidden="true" className="ws-icon text-[17px]">
                    arrow_upward
                  </span>
                </button>
              </div>
              <p className="mt-2 text-center text-[11px] text-[#7f9ab9]">
                Numbers come from deterministic analysis. Nothing is invented.
              </p>
            </div>
          </div>
        </section>
      </div>

      {conversationToDelete ? (
        <div
          aria-labelledby="delete-conversation-title"
          aria-modal="true"
          className="fixed inset-0 z-[60]"
          role="dialog"
        >
          <button
            aria-label="Cancel delete"
            className="absolute inset-0 bg-[#eef7ff]/35"
            disabled={Boolean(deletingConversationId)}
            onClick={closeDeleteDialog}
            type="button"
          />
          <div className="absolute left-1/2 top-1/2 w-[min(28rem,calc(100%-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-xl border border-[#1b3d6b] bg-[#071733]/85 p-5 shadow-[0_16px_40px_rgba(0,8,14,0.5)]">
            <div className="flex items-start gap-3">
              <span
                aria-hidden="true"
                className="ws-icon mt-0.5 rounded-full bg-[#3a1620] p-2 text-[20px] text-[#fca5a5]"
              >
                delete
              </span>
              <div className="min-w-0 flex-1">
                <h2
                  className="text-[16px] font-semibold text-[#eef7ff]"
                  id="delete-conversation-title"
                >
                  Delete conversation?
                </h2>
                <p className="mt-1.5 text-[13px] leading-5 text-[#b6c9e2]">
                  <span className="font-medium text-[#eef7ff]">
                    {conversationToDelete.title?.trim() || "Untitled analysis"}
                  </span>{" "}
                  and its messages will be permanently removed. This can’t be undone.
                </p>
              </div>
            </div>
            <div className="mt-5 flex items-center justify-end gap-2">
              <button
                autoFocus
                className="ws-btn3d ws-btn3d--ghost rounded-lg border border-[#2a5486] bg-[#071733]/85 px-4 py-2 text-[13px] font-medium text-[#b6c9e2] transition-colors hover:bg-[#0a1e3e] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={Boolean(deletingConversationId)}
                onClick={closeDeleteDialog}
                type="button"
              >
                Cancel
              </button>
              <button
                className="ws-btn3d ws-btn3d--danger inline-flex items-center gap-2 rounded-lg bg-[#ef4444] px-4 py-2 text-[13px] font-semibold text-[#03202a] transition-colors hover:bg-[#dc2626] focus:outline-none focus:ring-2 focus:ring-[#ef4444] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
                disabled={Boolean(deletingConversationId)}
                onClick={() => void confirmDeleteConversation()}
                type="button"
              >
                {deletingConversationId ? (
                  <>
                    <span
                      aria-hidden="true"
                      className="ws-icon animate-pulse text-[16px]"
                    >
                      hourglass_top
                    </span>
                    Deleting…
                  </>
                ) : (
                  "Delete"
                )}
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {isHistoryOpen ? (
        <div
          className="fixed inset-0 z-50 lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Chat history"
        >
          <button
            aria-label="Close chat history"
            className="absolute inset-0 bg-[#eef7ff]/20"
            onClick={() => setIsHistoryOpen(false)}
            type="button"
          />
          <aside className="absolute inset-y-0 left-0 flex w-[min(20rem,100%)] flex-col border-r border-[#1b3d6b] bg-[#06142b] shadow-[0_8px_30px_rgba(0,8,14,0.45)]">
            <div className="flex items-center justify-between border-b border-[#1b3d6b] px-4 py-4">
              <span className="text-[12px] font-semibold uppercase tracking-[0.1em] text-[#7f9ab9]">
                Chat history
              </span>
              <div className="flex items-center gap-1">
                <button
                  aria-label="Start a new chat"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[#7dd3fc] transition-colors hover:bg-[#12305c] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={!workspaceReady || isCreatingConversation}
                  onClick={() => void handleNewConversation()}
                  title="New chat"
                  type="button"
                >
                  <span aria-hidden="true" className="ws-icon text-[18px]">
                    add_comment
                  </span>
                </button>
                <button
                  aria-label="Close history"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[#b6c9e2] transition-colors hover:bg-[#12305c] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                  onClick={() => setIsHistoryOpen(false)}
                  type="button"
                >
                  <span aria-hidden="true" className="ws-icon text-[18px]">
                    close
                  </span>
                </button>
              </div>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto p-2">
              {conversations.length === 0 ? (
                <p className="px-3 py-4 text-[13px] text-[#7f9ab9]">
                  No conversations yet.
                </p>
              ) : (
                conversations.map((conversation) => {
                  const active = conversation.id === currentConversationId;
                  const isDeleting = deletingConversationId === conversation.id;
                  return (
                    <div
                      className={`mb-1 flex items-start gap-1 rounded-lg transition-colors ${
                        active
                          ? "bg-[#071733]/85 shadow-[0_1px_3px_rgba(0,8,14,0.35)]"
                          : "hover:bg-[#12305c]"
                      }`}
                      key={conversation.id}
                    >
                      <button
                        className="flex min-w-0 flex-1 flex-col items-start gap-1 rounded-lg px-3 py-2.5 text-left focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
                        onClick={() => selectConversation(conversation)}
                        type="button"
                      >
                        <span
                          className={`w-full truncate text-[13px] font-medium ${
                            active ? "text-[#eef7ff]" : "text-[#b6c9e2]"
                          }`}
                        >
                          {conversation.title || "Untitled analysis"}
                        </span>
                        <span className="text-[11px] text-[#7f9ab9]">
                          {formatTimestamp(conversation.updated_at)}
                        </span>
                      </button>
                      <button
                        aria-label={`Delete ${conversation.title || "Untitled analysis"}`}
                        className="mr-1 mt-2 inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[#7f9ab9] transition-colors hover:bg-[#3a1620] hover:text-[#fca5a5] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                        disabled={
                          isDeleting || isSwitchingConversation || isCreatingConversation
                        }
                        onClick={() => requestDeleteConversation(conversation)}
                        title="Delete conversation"
                        type="button"
                      >
                        <span aria-hidden="true" className="ws-icon text-[16px]">
                          {isDeleting ? "hourglass_top" : "delete"}
                        </span>
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </aside>
        </div>
      ) : null}

      {previewLayout.surface === "report-preview" && previewLayout.reportId ? (
        <ReportPreviewSurface
          accessToken={accessToken}
          failure={previewFailure}
          isLoading={previewLoading}
          onClose={closeReportPreview}
          onRegenerated={setPreviewReport}
          onRetry={() => void loadPreviewReport(previewLayout.reportId ?? "")}
          onSessionExpired={onSessionExpired}
          report={previewReport}
          reportId={previewLayout.reportId}
        />
      ) : null}
    </WorkspaceShell>
  );
}

function ChatArtifactList({
  artifacts,
  accessToken,
  onError,
  onPreview,
}: {
  artifacts: ChatArtifact[];
  accessToken: string;
  onError: (message: string) => void;
  onPreview: (artifact: ChatArtifact) => void;
}) {
  return (
    <section
      aria-label="Generated artifacts"
      className="flex flex-col gap-2"
      data-ws-reveal
    >
      {artifacts.map((artifact) => (
        <ChatReportArtifactCard
          accessToken={accessToken}
          artifact={artifact}
          key={artifact.id}
          onError={onError}
          onPreview={onPreview}
        />
      ))}
    </section>
  );
}

function ChatReportArtifactCard({
  artifact,
  accessToken,
  onError,
  onPreview,
}: {
  artifact: ChatArtifact;
  accessToken: string;
  onError: (message: string) => void;
  onPreview: (artifact: ChatArtifact) => void;
}) {
  const [isDownloading, setIsDownloading] = useState(false);
  const details = [
    artifact.version ? `v${artifact.version}` : null,
    artifact.generated_at ?? null,
    artifact.etag ? `ETag ${artifact.etag}` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  async function handleDownload() {
    setIsDownloading(true);
    try {
      await downloadReportPdf(
        accessToken,
        artifact.id,
        artifact.title ?? "Analysis report",
      );
    } catch {
      onError("The report PDF could not be downloaded. Try again.");
    } finally {
      setIsDownloading(false);
    }
  }

  return (
    <article className="ws-artifact !items-stretch">
      <span aria-hidden="true" className="ws-artifact__stage">
        <span className="ws-icon text-[22px]">description</span>
      </span>
      <div className="ws-artifact__body min-w-0">
        <span className="ws-artifact__eyebrow">Report ready</span>
        <p className="ws-artifact__title">{artifact.title ?? "Analysis report"}</p>
        {details ? (
          <p className="mt-0.5 break-words text-[11px] leading-4 text-[#7f9ab9]">
            {details}
          </p>
        ) : null}
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <button
            className="ws-btn3d ws-btn3d--primary inline-flex items-center gap-1.5 rounded-lg bg-[#38bdf8] px-3 py-1.5 text-[12px] font-semibold text-[#03202a] transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
            onClick={() => onPreview(artifact)}
            type="button"
          >
            <span aria-hidden="true" className="ws-icon text-[15px]">
              open_in_new
            </span>
            Open preview
          </button>
          <button
            className="ws-btn3d ws-btn3d--ghost inline-flex items-center gap-1.5 rounded-lg border border-[#2a5486] px-3 py-1.5 text-[12px] font-semibold text-[#bae6fd] transition-colors hover:bg-[#10294f] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2 disabled:opacity-60"
            disabled={isDownloading}
            onClick={() => void handleDownload()}
            type="button"
          >
            <span aria-hidden="true" className="ws-icon text-[15px]">
              download
            </span>
            {isDownloading ? "Preparing…" : "Download PDF"}
          </button>
        </div>
      </div>
    </article>
  );
}

function MessageBubble({
  message,
}: {
  message: {
    id: string;
    role: string;
    content: string;
    contentType: string;
    metadata?: Record<string, unknown>;
    createdAt: string;
  };
}) {
  const isUser = message.role === "user";
  const error =
    message.metadata && typeof message.metadata.error === "object"
      ? (message.metadata.error as Record<string, unknown>)
      : null;
  const dashboardId =
    message.metadata && typeof message.metadata.dashboard_id === "string"
      ? message.metadata.dashboard_id
      : null;
  const attachments = Array.isArray(message.metadata?.attachments)
    ? (message.metadata?.attachments as unknown[]).filter(
        (item): item is string => typeof item === "string",
      )
    : [];

  return (
    <article
      className={`ws-message flex items-start gap-2.5 ${
        isUser ? "justify-end" : "justify-start"
      }`}
      data-ws-reveal
    >
      {!isUser ? (
        <span aria-hidden="true" className="ws-orb ws-orb--sm mt-0.5">
          <span className="ws-orb-core" />
        </span>
      ) : null}
      <div
        className={`ws-bubble min-w-0 max-w-[calc(100%-42px)] rounded-xl px-4 py-3 text-[14px] leading-6 shadow-[0_1px_3px_rgba(0,8,14,0.35)] sm:max-w-[75%] ${
          isUser
            ? "bg-[#38bdf8] text-[#03202a]"
            : error
              ? "border border-[#3a1620] bg-[#071733]/85 text-[#fca5a5]"
              : "border border-[#1b3d6b] bg-[#071733]/85 text-[#eef7ff]"
        }`}
      >
        {attachments.length > 0 ? (
          <div className="mb-2 flex flex-wrap gap-1.5">
            {attachments.map((name) => (
              <span
                className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] ${
                  isUser
                    ? "bg-[#eef7ff]/15 text-[#03202a]"
                    : "bg-[#10294f] text-[#93aac8]"
                }`}
                key={`${message.id}-${name}`}
              >
                <span aria-hidden="true" className="ws-icon text-[13px]">
                  description
                </span>
                {name}
              </span>
            ))}
          </div>
        ) : null}
        <p className="whitespace-pre-line">{message.content}</p>
        {dashboardId ? <ChatArtifactCard id={dashboardId} kind="dashboard" /> : null}
        <p
          className={`mt-1 text-[10px] ${isUser ? "text-[#03202a]/70" : "text-[#7f9ab9]"}`}
        >
          {formatTimestamp(message.createdAt)}
        </p>
      </div>
      {isUser ? (
        <span aria-hidden="true" className="ws-orb ws-orb--sm ws-orb--user mt-0.5">
          <span className="ws-orb-core" />
        </span>
      ) : null}
    </article>
  );
}

function ChatArtifactCard({ id, kind }: { id: string; kind: "dashboard" | "report" }) {
  const isDashboard = kind === "dashboard";
  const href = `/${isDashboard ? "dashboards" : "reports"}/${encodeURIComponent(id)}`;

  return (
    <Link
      aria-label={isDashboard ? "Open the saved dashboard" : "Open the saved report"}
      className="ws-artifact"
      href={href}
    >
      <span aria-hidden="true" className="ws-artifact__stage">
        <span className="ws-icon text-[22px]">
          {isDashboard ? "dashboard" : "description"}
        </span>
      </span>
      <span className="ws-artifact__body">
        <span className="ws-artifact__eyebrow">
          {isDashboard ? "Dashboard saved" : "Report saved"}
        </span>
        <span className="ws-artifact__title">
          {isDashboard ? "Open your dashboard" : "Open your report"}
        </span>
        <span className="ws-artifact__hint">Stored results · click to dive in</span>
      </span>
      <span aria-hidden="true" className="ws-artifact__arrow ws-icon text-[18px]">
        arrow_forward
      </span>
    </Link>
  );
}

function AgentActivity({
  activities,
  isStreaming,
}: {
  activities: ChatActivityItem[];
  isStreaming: boolean;
}) {
  return (
    <section
      aria-label="Agent activity"
      aria-live="polite"
      className="rounded-xl border border-[#1b3d6b] bg-[#0a1e3e]/80 p-4"
      data-ws-reveal
    >
      <div className="flex items-center gap-2.5 text-[12px] font-semibold uppercase tracking-[0.1em] text-[#93aac8]">
        <span
          aria-hidden="true"
          className={`ws-orb ws-orb--activity shrink-0 ${
            isStreaming ? "ws-orb--processing" : ""
          }`}
        >
          <span className="ws-orb-core" />
        </span>
        Agent activity
      </div>
      <ul className="mt-3 flex flex-col gap-2">
        {activities.map((activity) => (
          <li
            className="flex items-start gap-2 text-[13px] leading-5 text-[#b6c9e2]"
            key={activity.id}
          >
            <span
              aria-hidden="true"
              className="ws-icon mt-0.5 shrink-0 text-[16px] text-[#93aac8]"
            >
              {CHAT_ACTIVITY_ICONS[activity.kind]}
            </span>
            <div className="min-w-0">
              <span className="mr-1.5 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#7f9ab9]">
                {activity.label}
              </span>
              {activity.href ? (
                <a
                  className="break-words text-[#7dd3fc] underline decoration-[#2a5486] underline-offset-2 hover:text-[#bae6fd]"
                  href={activity.href}
                  rel="noreferrer"
                  target="_blank"
                >
                  {activity.content}
                </a>
              ) : (
                <span className="break-words">{activity.content}</span>
              )}
              {activity.detail ? (
                <span className="mt-0.5 block break-all text-[11px] leading-4 text-[#7f9ab9]">
                  {activity.detail}
                </span>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
      {isStreaming ? (
        <p className="mt-3 text-[12px] text-[#38bdf8]">Working on your data…</p>
      ) : null}
    </section>
  );
}

function EmptyConversation({ onAttach }: { onAttach: () => void }) {
  return (
    <section
      className="ws-empty rounded-2xl border border-dashed border-[#2a5486] bg-[#071733]/85 px-6 py-12 text-center"
      data-ws-reveal
      data-ws-tilt
    >
      <WorkspaceEmblem3D className="ws-emblem--empty" variant="chat" />
      <h2 className="font-display text-[26px] leading-8 text-[#eef7ff]">
        Upload a document to begin
      </h2>
      <p className="mx-auto mt-2 max-w-md text-[14px] leading-6 text-[#b6c9e2]">
        Attach a CSV, Excel, JSON, PDF, TXT, or Markdown file. The agent will inspect it,
        clean it only when needed, validate it, analyze it, and then ask how you want the
        results delivered.
      </p>
      <button
        className="ws-btn3d ws-btn3d--primary mt-5 inline-flex items-center gap-2 rounded-lg bg-[#38bdf8] px-5 py-2.5 text-[14px] font-semibold text-[#03202a] shadow-[0_10px_30px_rgba(56,189,248,0.28)] transition-colors hover:bg-[#7dd3fc] focus:outline-none focus:ring-2 focus:ring-[#38bdf8] focus:ring-offset-2"
        onClick={onAttach}
        type="button"
      >
        <span aria-hidden="true" className="ws-icon text-[18px]">
          attach_file
        </span>
        Choose a document
      </button>
    </section>
  );
}

function LoadingConversation() {
  return (
    <div
      aria-busy="true"
      aria-label="Loading conversation"
      className="flex flex-col gap-3"
      role="status"
    >
      <div className="h-16 w-2/3 animate-pulse rounded-xl bg-[#10294f]" />
      <div className="ml-auto h-12 w-1/2 animate-pulse rounded-xl bg-[#10294f]" />
      <div className="h-20 w-3/4 animate-pulse rounded-xl bg-[#10294f]" />
    </div>
  );
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    month: "short",
  }).format(date);
}
