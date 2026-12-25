"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ApiError } from "@/lib/api/client";
import {
  createBlogSession,
  deleteBlogSession,
  downloadBlogPdf,
  getBlogDocument,
  getBlogPreview,
  getBlogState,
  listBlogSessions,
  pauseBlogGeneration,
  prefetchBlogPdf,
  regenerateBlog,
  resumeBlogGeneration,
  reviseBlog,
  sendBlogBrief,
  streamBlogEvents,
  warmBlogPdf,
  asBlogProjectId,
  type BlogAccessToken,
  type BlogBriefInput,
  type BlogDocumentSummary,
  type BlogPreview as BlogPreviewData,
  type BlogProjectId,
  type BlogSession,
  type BlogState,
} from "@/lib/api/blog";
import { openWorkspace } from "@/lib/api/workspace";
import { useAppDispatch, useAppSelector } from "@/store/hooks";
import {
  addMessage,
  addThought,
  removeMessage,
  replaceMessageId,
  setActiveDocument,
  setDocuments,
  setMessages,
  setPreview,
  setSession,
  setSessions,
  setStreaming,
  setThoughts,
  setTask,
  updateTaskSnapshot,
} from "@/store/slices/blogSlice";
import { ErrorState, SkeletonBlock } from "@/features/workspace/States";

import {
  BlogActions,
  type BlogActionBusy,
  type BlogActionErrorKind,
} from "./BlogActions";
import { BlogActivity } from "./BlogActivity";
import { BlogComposer } from "./BlogComposer";
import { BlogShell } from "./BlogShell";
import { BlogEmptyState } from "./BlogEmptyState";
import { BlogHeader } from "./BlogHeader";
import { BlogPreview } from "./BlogPreview";
import { BlogSectionChecklist } from "./BlogSectionChecklist";
import { BlogVersionPicker } from "./BlogVersionPicker";
import { BlogWarningsBanner } from "./BlogWarningsBanner";
import { BlogSidebar } from "./BlogSidebar";
import { BlogThread } from "./BlogThread";
import type { BlogAuthRecoveryResult } from "./blog-auth-recovery";
import { cacheBlogPreview, clearAllBlogPreviews, readBlogPreview } from "./blog-cache";
import { blogVersionSummary, buildBlogVersionOptions } from "./blog-version-model";
import {
  activeBlogDocument,
  blogTaskStatusLabel,
  buildSectionChecklist,
  isBlogTaskActive,
  mapBlogState,
  planSectionsFromThoughts,
  thoughtFromStreamEvent,
  type BlogPlanLike,
} from "./blog-model";
import {
  BLOG_SESSION_KEY,
  commitOptimisticBlogSession,
  createOptimisticBlogSession,
  deriveBlogViewState,
  isBlogPreviewNotReady,
  isBlogUnauthorized,
  isOptimisticBlogSession,
  removeBlogSession,
  restoreBlogSession,
  selectRestoredSession,
  shouldStartBlogStreamFor,
  upsertBlogSession,
} from "./blog-workspace-model";
import {
  clearAllBlogWorkspaces,
  clearBlogWorkspace,
  readBlogWorkspace,
  readBlogWorkspaceBootstrap,
  writeBlogWorkspace,
  writeBlogWorkspaceBootstrap,
} from "./blog-workspace-cache";

function formatError(caught: unknown, fallback: string): string {
  if (caught instanceof ApiError) {
    return caught.nextStep && caught.nextStep !== "Try again."
      ? `${caught.message} ${caught.nextStep}`
      : caught.message;
  }
  return fallback;
}

function newRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function blogCacheScope(accessToken: string): string {
  const token = accessToken.trim();
  if (!token) return "anonymous";
  // Non-secret scope: avoid persisting the full token in localStorage keys.
  return `token:${token.slice(-16)}`;
}

export function BlogWorkspace({
  accessToken,
  onSessionExpired,
  onSignOut,
}: {
  accessToken: BlogAccessToken;
  onSessionExpired: (failedToken: string) => Promise<BlogAuthRecoveryResult>;
  onSignOut: () => void;
}) {
  const dispatch = useAppDispatch();
  const {
    sessions,
    currentSessionId,
    messages,
    thoughts,
    task,
    documents,
    activeDocumentId,
    preview,
    isStreaming,
  } = useAppSelector((state) => state.blog);

  const [projectId, setProjectId] = useState<BlogProjectId | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [isCreatingSession, setIsCreatingSession] = useState(false);
  const [isSwitchingSession, setIsSwitchingSession] = useState(false);
  const [isPausing, setIsPausing] = useState(false);
  const [isResuming, setIsResuming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [showMobilePreview, setShowMobilePreview] = useState(false);
  const [documentPlan, setDocumentPlan] = useState<BlogPlanLike>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isPreviewRefreshing, setIsPreviewRefreshing] = useState(false);
  const [previewReloadToken, setPreviewReloadToken] = useState(0);
  const [actionBusy, setActionBusy] = useState<BlogActionBusy>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionErrorKind, setActionErrorKind] = useState<BlogActionErrorKind | null>(
    null,
  );
  const [documentWarnings, setDocumentWarnings] = useState<string[]>([]);
  const [viewingDocumentId, setViewingDocumentId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const cacheScope = useMemo(() => blogCacheScope(accessToken), [accessToken]);
  const activeSessionRef = useRef<string | null>(null);
  const projectIdRef = useRef<BlogProjectId | null>(null);
  const isControllingRef = useRef(false);
  const hydratedRef = useRef(false);
  const loadRequestRef = useRef(0);
  const stopStreamRef = useRef<(() => void) | null>(null);
  const sessionsRef = useRef<BlogSession[]>(sessions);
  const createSessionRef = useRef(0);
  const isCreatingSessionRef = useRef(false);
  const deleteSessionRef = useRef(0);
  const discardedOptimisticIdsRef = useRef<Set<string>>(new Set());
  const copyTimerRef = useRef<number | null>(null);
  const livePreviewTimerRef = useRef<number | null>(null);
  const lastPreviewEventEtagRef = useRef<string | null>(null);
  const previewRef = useRef<BlogPreviewData | null>(null);
  const previewDocumentRef = useRef<string | null>(null);
  const documentsRef = useRef<BlogDocumentSummary[]>([]);

  /** Report a 401 with the token that failed so recovery can be serialized. */
  const reportAuthFailure = useCallback(
    async (caught: unknown) => {
      if (caught instanceof ApiError && process.env.NODE_ENV !== "production") {
        console.warn("[blog] authentication failure", {
          code: caught.code,
          requestId: caught.requestId,
        });
      }
      const result = await onSessionExpired(accessToken);
      if (result === "rejected") {
        setError(
          "We could not verify your session with the server. You are still signed in — try again in a moment.",
        );
      }
    },
    [accessToken, onSessionExpired],
  );

  const activeDocument = activeBlogDocument(documents, activeDocumentId);
  const documentId = activeDocument?.id ?? null;
  const viewedDocument = viewingDocumentId
    ? (documents.find((document) => document.id === viewingDocumentId) ?? null)
    : null;
  const previewDocument = viewedDocument ?? activeDocument;
  const previewDocumentId = previewDocument?.id ?? documentId;
  const exportDocument = viewedDocument ?? activeDocument;
  const isViewingOlder = Boolean(viewedDocument && viewedDocument.id !== documentId);
  const isBusy = isStreaming || isSending || isCreatingSession;
  // The accepted task arrives after the brief POST. Until then, show Queued
  // instead of the previous/empty task's status in the header and thread.
  const isQueued = isSending && !isBlogTaskActive(task?.status);
  const canPause = Boolean(task && isBlogTaskActive(task.status));
  const canResume = task?.status === "paused";
  const versionOptions = buildBlogVersionOptions(documents, documentId);
  const versionSummary = blogVersionSummary(versionOptions, previewDocumentId);
  const visiblePreview =
    preview && preview.document_id === previewDocumentId ? preview : null;
  const viewState = deriveBlogViewState({
    isBusy,
    isLoading,
    error,
    messages,
    task,
  });
  const checklist = useMemo(() => {
    const plan = documentPlan ?? planSectionsFromThoughts(thoughts);
    return buildSectionChecklist(plan, thoughts);
  }, [documentPlan, thoughts]);

  // Stream callbacks outlive a render, so mirror the previewed document and
  // its current preview in refs before the next live frame arrives.
  useEffect(() => {
    if (previewDocumentRef.current !== previewDocumentId) {
      lastPreviewEventEtagRef.current = null;
    }
    previewRef.current = visiblePreview;
    previewDocumentRef.current = previewDocumentId;
    documentsRef.current = documents;
    sessionsRef.current = sessions;
    projectIdRef.current = projectId;
  }, [documents, previewDocumentId, projectId, sessions, visiblePreview]);

  // A ready article is warmed in the background so the reader's first click
  // downloads bytes instead of waiting for a render. The browser copy is
  // prefetched only after the server confirms its private cache is ready.
  const exportDocumentId = exportDocument?.id ?? null;
  const exportDocumentVersion = exportDocument?.version ?? null;
  const exportDocumentReady = exportDocument?.status === "ready";
  useEffect(() => {
    if (!projectId || !exportDocumentId || !exportDocumentReady) return;
    let cancelled = false;
    const prepareDownload = async () => {
      try {
        await warmBlogPdf(accessToken, projectId, exportDocumentId);
      } catch {
        return;
      }
      if (!cancelled) {
        await prefetchBlogPdf(
          accessToken,
          projectId,
          exportDocumentId,
          exportDocumentVersion ?? undefined,
        );
      }
    };
    void prepareDownload();
    return () => {
      cancelled = true;
    };
  }, [
    accessToken,
    exportDocumentId,
    exportDocumentReady,
    exportDocumentVersion,
    projectId,
  ]);

  const loadPreview = useCallback(
    async (targetDocumentId: string, isCancelled: () => boolean) => {
      if (!projectId) return;
      const hasCached = Boolean(previewRef.current?.document_id === targetDocumentId);
      if (hasCached) setIsPreviewRefreshing(true);
      else setIsPreviewLoading(true);
      setPreviewError(null);
      try {
        const fresh = await getBlogPreview(accessToken, projectId, targetDocumentId);
        if (isCancelled()) return;
        dispatch(setPreview(fresh));
        if (!fresh.is_partial) cacheBlogPreview(fresh);
      } catch (caught) {
        if (isCancelled()) return;
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        if (isBlogPreviewNotReady(caught)) {
          setPreviewError(null);
          return;
        }
        if (!hasCached) {
          setPreviewError(formatError(caught, "The preview could not be loaded."));
        }
      } finally {
        if (!isCancelled()) {
          setIsPreviewLoading(false);
          setIsPreviewRefreshing(false);
        }
      }
    },
    [accessToken, dispatch, projectId, reportAuthFailure],
  );

  const refreshLivePreview = useCallback(
    async (
      activeProjectId: BlogProjectId,
      sessionId: string,
      targetDocumentId: string,
      force = false,
    ) => {
      if (activeSessionRef.current !== sessionId) return;
      if (previewDocumentRef.current !== targetDocumentId) return;
      try {
        const fresh = await getBlogPreview(
          accessToken,
          activeProjectId,
          targetDocumentId,
        );
        if (activeSessionRef.current !== sessionId) return;
        if (previewDocumentRef.current !== targetDocumentId) return;
        if (!force && previewRef.current?.etag === fresh.etag) return;
        dispatch(setPreview(fresh));
        if (!fresh.is_partial) cacheBlogPreview(fresh);
      } catch (caught) {
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        // A transient miss during generation is expected; the next frame retries.
      }
    },
    [accessToken, dispatch, reportAuthFailure],
  );

  const readCachedState = useCallback(
    (sessionId: string): BlogState | null =>
      readBlogWorkspace({ scope: cacheScope, sessionId })?.state ?? null,
    [cacheScope],
  );

  const writeCachedState = useCallback(
    (state: BlogState) => {
      writeBlogWorkspace({ scope: cacheScope, sessionId: state.conversation.id }, state);
    },
    [cacheScope],
  );

  const removeCachedState = useCallback(
    (sessionId: string) => {
      clearBlogWorkspace({ scope: cacheScope, sessionId });
    },
    [cacheScope],
  );

  const writeBootstrap = useCallback(
    (
      nextProjectId: string | null,
      nextSessions: BlogSession[],
      selectedSessionId: string | null,
    ) => {
      if (!nextProjectId) return;
      writeBlogWorkspaceBootstrap(
        { scope: cacheScope },
        { projectId: nextProjectId, sessions: nextSessions, selectedSessionId },
      );
    },
    [cacheScope],
  );

  const resetSessionUi = useCallback(() => {
    setShowMobilePreview(false);
    setError(null);
    setPreviewError(null);
    setIsPreviewLoading(false);
    setIsPreviewRefreshing(false);
    setIsSwitchingSession(false);
    setActionError(null);
    setActionErrorKind(null);
    setCopied(false);
    setDocumentPlan(null);
    setDocumentWarnings([]);
    setViewingDocumentId(null);
  }, []);

  const updateSessions = useCallback(
    (updater: (current: BlogSession[]) => BlogSession[]) => {
      const next = updater(sessionsRef.current);
      sessionsRef.current = next;
      dispatch(setSessions(next));
      writeBootstrap(projectIdRef.current, next, activeSessionRef.current);
      return next;
    },
    [dispatch, writeBootstrap],
  );

  const applyState = useCallback(
    (state: BlogState) => {
      writeCachedState(state);
      const replay = mapBlogState(state);
      dispatch(setMessages(replay.messages));
      dispatch(setThoughts(replay.thoughts));
      dispatch(setTask(replay.task));
      dispatch(setDocuments(replay.documents));
      dispatch(setActiveDocument(replay.activeDocumentId));
    },
    [dispatch, writeCachedState],
  );

  const clearActiveSessionView = useCallback(() => {
    dispatch(setMessages([]));
    dispatch(setThoughts([]));
    dispatch(setTask(null));
    dispatch(setDocuments([]));
    dispatch(setActiveDocument(null));
    dispatch(setPreview(null));
  }, [dispatch]);

  // Paint cached workspace shell/state before network for fast startup/switch feel.
  useEffect(() => {
    if (hydratedRef.current) return;
    const bootstrap = readBlogWorkspaceBootstrap({ scope: cacheScope });
    const stored =
      typeof window !== "undefined"
        ? window.localStorage.getItem(BLOG_SESSION_KEY)
        : null;
    const selected = bootstrap
      ? selectRestoredSession(bootstrap.sessions, stored ?? bootstrap.selectedSessionId)
      : null;
    if (bootstrap && bootstrap.projectId) {
      hydratedRef.current = true;
      projectIdRef.current = asBlogProjectId(bootstrap.projectId);
      setProjectId(asBlogProjectId(bootstrap.projectId));
      sessionsRef.current = bootstrap.sessions;
      dispatch(setSessions(bootstrap.sessions));
    }
    if (selected) {
      hydratedRef.current = true;
      activeSessionRef.current = selected.id;
      dispatch(setSession(selected.id));
      if (typeof window !== "undefined") {
        window.localStorage.setItem(BLOG_SESSION_KEY, selected.id);
      }
      const cachedState = readCachedState(selected.id);
      if (cachedState) {
        applyState(cachedState);
        resetSessionUi();
      }
      setIsLoading(false);
    }
  }, [applyState, cacheScope, dispatch, readCachedState, resetSessionUi]);

  const handleSignOut = useCallback(() => {
    clearAllBlogWorkspaces();
    clearAllBlogPreviews();
    onSignOut();
  }, [onSignOut]);

  const stopStream = useCallback(() => {
    stopStreamRef.current?.();
    stopStreamRef.current = null;
    if (livePreviewTimerRef.current !== null) {
      window.clearTimeout(livePreviewTimerRef.current);
      livePreviewTimerRef.current = null;
    }
    dispatch(setStreaming(false));
  }, [dispatch]);

  const loadState = useCallback(
    async (
      activeProjectId: BlogProjectId,
      sessionId: string,
      options?: boolean | { silent?: boolean; background?: boolean },
    ) => {
      const opts = typeof options === "boolean" ? { silent: options } : (options ?? {});
      const silent = opts.silent === true;
      const background = opts.background === true;
      const requestId = ++loadRequestRef.current;
      const cached = readCachedState(sessionId);
      if (cached && activeSessionRef.current === sessionId) applyState(cached);
      if (background && cached) {
        void (async () => {
          try {
            const state = await getBlogState(accessToken, activeProjectId, sessionId);
            if (
              requestId !== loadRequestRef.current ||
              activeSessionRef.current !== sessionId
            ) {
              return;
            }
            applyState(state);
          } catch (caught) {
            if (
              requestId !== loadRequestRef.current ||
              activeSessionRef.current !== sessionId
            ) {
              return;
            }
            if (isBlogUnauthorized(caught)) {
              await reportAuthFailure(caught);
            }
          }
        })();
        return cached;
      }
      try {
        const state = await getBlogState(accessToken, activeProjectId, sessionId);
        if (
          requestId !== loadRequestRef.current ||
          activeSessionRef.current !== sessionId
        ) {
          return null;
        }
        applyState(state);
        return state;
      } catch (caught) {
        if (
          requestId !== loadRequestRef.current ||
          activeSessionRef.current !== sessionId
        ) {
          return null;
        }
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return null;
        }
        if (!silent && !cached) {
          setError(formatError(caught, "The draft could not be loaded."));
        }
        return cached ?? null;
      }
    },
    [accessToken, applyState, readCachedState, reportAuthFailure],
  );

  const startStream = useCallback(
    (activeProjectId: BlogProjectId, sessionId: string) => {
      stopStream();
      if (activeSessionRef.current !== sessionId) return;
      dispatch(setStreaming(true));
      const cleanup = streamBlogEvents({
        accessToken,
        projectId: activeProjectId,
        sessionId,
        onEvent: (event) => {
          if (activeSessionRef.current !== sessionId) return;
          if (event.type === "preview") {
            const targetDocumentId = event.document_id;
            if (!targetDocumentId) return;
            // Never replace a version the reader deliberately opened.
            if (
              previewDocumentRef.current &&
              previewDocumentRef.current !== targetDocumentId
            ) {
              return;
            }
            if (event.etag && event.etag === lastPreviewEventEtagRef.current) return;
            lastPreviewEventEtagRef.current = event.etag ?? null;
            if (
              !documentsRef.current.some((document) => document.id === targetDocumentId)
            ) {
              // The new version is not in the list yet; refresh it so the pane
              // switches to the article being written.
              void loadState(activeProjectId, sessionId, true);
            }
            if (livePreviewTimerRef.current !== null) {
              window.clearTimeout(livePreviewTimerRef.current);
            }
            livePreviewTimerRef.current = window.setTimeout(() => {
              livePreviewTimerRef.current = null;
              void refreshLivePreview(activeProjectId, sessionId, targetDocumentId);
            }, 300);
            return;
          }
          // Research narration arrives as typed frames; the model maps all of
          // them into the same thought timeline used by state replay.
          const thought = thoughtFromStreamEvent(event, event.task_id ?? "");
          if (thought) {
            dispatch(addThought(thought));
            return;
          }
          if (event.type === "task" && event.task) {
            dispatch(updateTaskSnapshot(event.task));
            return;
          }
          if (event.type === "error") {
            const message =
              typeof event.error?.message === "string"
                ? event.error.message
                : "The article could not be generated.";
            setError(message);
            stopStream();
            return;
          }
          if (event.type === "paused" || event.type === "cancelled") {
            const targetDocumentId = event.document_id ?? previewDocumentRef.current;
            stopStream();
            if (targetDocumentId) {
              // The final node may persist a draft just before pausing.
              void refreshLivePreview(activeProjectId, sessionId, targetDocumentId);
            }
            void loadState(activeProjectId, sessionId, true);
            return;
          }
          if (event.type === "done") {
            stopStream();
            setPreviewReloadToken((token) => token + 1);
            void loadState(activeProjectId, sessionId, true);
          }
        },
        onConnectionError: (reason) => {
          if (activeSessionRef.current !== sessionId) return;
          setError(`${reason.message} Reconnecting is safe.`);
        },
      });
      stopStreamRef.current = cleanup;
    },
    [accessToken, dispatch, loadState, refreshLivePreview, stopStream],
  );

  const initializeWorkspace = useCallback(
    async (isCancelled?: () => boolean) => {
      stopStream();
      setIsLoading(!hydratedRef.current);
      setError(null);
      try {
        const workspace = await openWorkspace(accessToken);
        if (isCancelled?.()) return;
        if (!workspace.project_id) {
          if (!hydratedRef.current) {
            setError("Your workspace could not be opened. Check the backend connection.");
          }
          return;
        }
        const activeProjectId = asBlogProjectId(workspace.project_id);
        projectIdRef.current = activeProjectId;
        setProjectId(activeProjectId);

        let available = await listBlogSessions(accessToken, activeProjectId);
        if (isCancelled?.()) return;
        if (available.length === 0) {
          const created = await createBlogSession(
            accessToken,
            activeProjectId,
            "New article",
          );
          available = [created];
        }
        if (isCancelled?.()) return;
        sessionsRef.current = available;
        dispatch(setSessions(available));

        const stored =
          typeof window !== "undefined"
            ? window.localStorage.getItem(BLOG_SESSION_KEY)
            : null;
        const selected = selectRestoredSession(
          available,
          stored ?? activeSessionRef.current,
        );
        if (!selected) return;
        const isSameSession = activeSessionRef.current === selected.id;
        activeSessionRef.current = selected.id;
        dispatch(setSession(selected.id));
        if (typeof window !== "undefined") {
          window.localStorage.setItem(BLOG_SESSION_KEY, selected.id);
        }
        writeBootstrap(activeProjectId, available, selected.id);

        const hasCached = Boolean(readCachedState(selected.id));
        if (hasCached) setIsLoading(false);
        const state = await loadState(activeProjectId, selected.id, {
          silent: hasCached || isSameSession,
          background: hasCached || isSameSession,
        });
        if (
          state &&
          activeSessionRef.current === selected.id &&
          shouldStartBlogStreamFor(state.active_task)
        ) {
          startStream(activeProjectId, selected.id);
        }
      } catch (caught) {
        if (isCancelled?.()) return;
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        if (!hydratedRef.current) {
          setError(formatError(caught, "The article workspace could not be opened."));
        }
      } finally {
        if (!isCancelled?.()) setIsLoading(false);
      }
    },
    [
      accessToken,
      dispatch,
      loadState,
      readCachedState,
      reportAuthFailure,
      startStream,
      stopStream,
      writeBootstrap,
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

  useEffect(
    () => () => {
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
      if (livePreviewTimerRef.current !== null) {
        window.clearTimeout(livePreviewTimerRef.current);
      }
    },
    [],
  );

  // A new generation or session always returns the preview to the latest draft.
  useEffect(() => {
    setViewingDocumentId(null);
  }, [documentId]);

  // Load the preview and plan for the selected version. A sanitized cache
  // entry renders immediately, then the fresh response replaces it.
  useEffect(() => {
    if (!projectId || !previewDocumentId) {
      dispatch(setPreview(null));
      setDocumentPlan(null);
      setDocumentWarnings([]);
      setPreviewError(null);
      setIsPreviewLoading(false);
      setActionError(null);
      setActionErrorKind(null);
      setCopied(false);
      return;
    }

    let cancelled = false;
    const isCancelled = () => cancelled;

    setActionError(null);
    setActionErrorKind(null);
    setCopied(false);

    const cached = readBlogPreview(previewDocumentId);
    if (cached) dispatch(setPreview(cached));
    void loadPreview(previewDocumentId, isCancelled);

    void getBlogDocument(accessToken, projectId, previewDocumentId)
      .then((document) => {
        if (cancelled) return;
        setDocumentPlan((document.plan as BlogPlanLike | null) ?? null);
        setDocumentWarnings(Array.isArray(document.warnings) ? document.warnings : []);
      })
      .catch(async (caught) => {
        if (cancelled) return;
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
        }
        // A document that is still generating is expected; the checklist falls
        // back to live worker thoughts and the preview streams the partial draft.
      });

    return () => {
      cancelled = true;
    };
  }, [
    accessToken,
    dispatch,
    loadPreview,
    previewDocumentId,
    previewReloadToken,
    projectId,
    reportAuthFailure,
  ]);

  const handleSend = useCallback(
    async (message: string, brief: BlogBriefInput) => {
      if (!projectId || !activeSessionRef.current || isSending) return;
      if (task && (isBlogTaskActive(task.status) || task.status === "paused")) {
        setError("Resume or finish the current article before starting another.");
        return;
      }
      const sessionId = activeSessionRef.current;
      const requestId = newRequestId();
      const topic = message.split(/\s+/).filter(Boolean).join(" ").slice(0, 500);
      const optimisticId = `optimistic-${requestId}`;

      dispatch(
        addMessage({
          id: optimisticId,
          conversation_id: sessionId,
          role: "user",
          content: topic,
          content_type: "text",
          metadata_json: { surface: "blog", client_request_id: requestId },
          created_at: new Date().toISOString(),
        }),
      );
      setIsSending(true);
      setError(null);
      try {
        const accepted = await sendBlogBrief(
          accessToken,
          projectId,
          sessionId,
          topic,
          brief,
          requestId,
        );
        if (activeSessionRef.current !== sessionId) return;
        dispatch(replaceMessageId({ from: optimisticId, to: accepted.message_id }));
        if (accepted.task_id) {
          dispatch(
            setTask({
              id: accepted.task_id,
              status: "pending",
              progress_percent: 0,
              current_step: "Queued",
              completed_steps: [],
              step_index: 0,
              error: null,
              estimated_remaining_seconds: 90,
              estimated_total_seconds: 90,
              estimate_range_label: "About 68–113s left",
            }),
          );
        }
        if (accepted.status !== "duplicate") startStream(projectId, sessionId);
      } catch (caught) {
        dispatch(removeMessage(optimisticId));
        setInput(message);
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        setError(formatError(caught, "Your brief could not be sent. Try again."));
      } finally {
        setIsSending(false);
      }
    },
    [accessToken, dispatch, isSending, projectId, reportAuthFailure, startStream, task],
  );

  const handlePause = useCallback(async () => {
    const sessionId = activeSessionRef.current;
    if (!projectId || !sessionId || isControllingRef.current) return;
    const activeTask = task;
    if (!activeTask) {
      await loadState(projectId, sessionId, true);
      return;
    }

    isControllingRef.current = true;
    setIsPausing(true);
    stopStream();
    setError(null);
    // Paint the paused state immediately; the thread, document, images, and
    // preview are intentionally left untouched.
    dispatch(
      updateTaskSnapshot({
        id: activeTask.id,
        status: "paused",
        progress_percent: activeTask.progress_percent,
        current_step: "Paused by you",
        completed_steps: activeTask.completed_steps,
        step_index: activeTask.step_index,
        error: null,
        estimate_range_label: "Paused",
        estimated_remaining_seconds: 0,
        estimated_total_seconds: activeTask.estimated_total_seconds ?? null,
      }),
    );

    try {
      const result = await pauseBlogGeneration(
        accessToken,
        projectId,
        sessionId,
        activeTask.id,
      );
      if (activeSessionRef.current !== sessionId) return;
      await loadState(projectId, sessionId, true);
      if (result.status === "idle") setError(result.message);
    } catch (caught) {
      if (isBlogUnauthorized(caught)) {
        await reportAuthFailure(caught);
        return;
      }
      setError(formatError(caught, "The article could not be paused. Try again."));
      await loadState(projectId, sessionId, true);
    } finally {
      isControllingRef.current = false;
      setIsPausing(false);
    }
  }, [accessToken, dispatch, loadState, projectId, reportAuthFailure, stopStream, task]);

  const handleResume = useCallback(async () => {
    const sessionId = activeSessionRef.current;
    if (
      !projectId ||
      !sessionId ||
      !task ||
      task.status !== "paused" ||
      isControllingRef.current
    ) {
      return;
    }

    isControllingRef.current = true;
    setIsResuming(true);
    stopStream();
    setError(null);
    dispatch(
      updateTaskSnapshot({
        id: task.id,
        status: "pending",
        progress_percent: task.progress_percent,
        current_step: "Resuming from checkpoint",
        completed_steps: task.completed_steps,
        step_index: task.step_index,
        error: null,
        estimate_range_label: "Resuming…",
        estimated_remaining_seconds: task.estimated_remaining_seconds ?? null,
        estimated_total_seconds: task.estimated_total_seconds ?? null,
      }),
    );

    try {
      await resumeBlogGeneration(accessToken, projectId, sessionId, task.id);
      if (activeSessionRef.current !== sessionId) return;
      await loadState(projectId, sessionId, true);
      if (activeSessionRef.current === sessionId) startStream(projectId, sessionId);
    } catch (caught) {
      if (isBlogUnauthorized(caught)) {
        await reportAuthFailure(caught);
        return;
      }
      setError(formatError(caught, "The article could not be resumed. Try again."));
      await loadState(projectId, sessionId, true);
    } finally {
      isControllingRef.current = false;
      setIsResuming(false);
    }
  }, [
    accessToken,
    dispatch,
    loadState,
    projectId,
    reportAuthFailure,
    startStream,
    stopStream,
    task,
  ]);

  const handleNewDraft = useCallback(async () => {
    if (!projectId || isCreatingSessionRef.current) return;
    const token = ++createSessionRef.current;
    isCreatingSessionRef.current = true;
    const optimistic = createOptimisticBlogSession(projectId, token);
    const previousSessionId = activeSessionRef.current;

    stopStream();
    resetSessionUi();
    setIsHistoryOpen(false);
    loadRequestRef.current += 1;
    activeSessionRef.current = optimistic.id;
    dispatch(setSession(optimistic.id));
    updateSessions((current) => upsertBlogSession(current, optimistic));
    clearActiveSessionView();
    if (typeof window !== "undefined") {
      window.localStorage.setItem(BLOG_SESSION_KEY, optimistic.id);
    }
    setIsCreatingSession(true);

    try {
      const created = await createBlogSession(accessToken, projectId, "New article");
      if (token !== createSessionRef.current) return;
      if (discardedOptimisticIdsRef.current.has(optimistic.id)) return;
      const next = updateSessions((current) =>
        commitOptimisticBlogSession(current, optimistic.id, created),
      );
      if (activeSessionRef.current === optimistic.id) {
        activeSessionRef.current = created.id;
        dispatch(setSession(created.id));
        if (typeof window !== "undefined") {
          window.localStorage.setItem(BLOG_SESSION_KEY, created.id);
        }
        writeBootstrap(projectId, next, created.id);
      }
    } catch (caught) {
      if (token !== createSessionRef.current) return;
      discardedOptimisticIdsRef.current.delete(optimistic.id);
      const next = updateSessions((current) => removeBlogSession(current, optimistic.id));
      if (activeSessionRef.current === optimistic.id) {
        const previous = next.find((item) => item.id === previousSessionId) ?? null;
        if (previous) {
          activeSessionRef.current = previous.id;
          dispatch(setSession(previous.id));
          if (typeof window !== "undefined") {
            window.localStorage.setItem(BLOG_SESSION_KEY, previous.id);
          }
          writeBootstrap(projectId, next, previous.id);
          const cached = readCachedState(previous.id);
          if (cached) {
            applyState(cached);
            resetSessionUi();
          } else {
            clearActiveSessionView();
            setIsSwitchingSession(true);
          }
          void loadState(projectId, previous.id, {
            silent: Boolean(cached),
            background: Boolean(cached),
          }).finally(() => {
            if (activeSessionRef.current === previous.id) setIsSwitchingSession(false);
          });
        } else {
          activeSessionRef.current = null;
          dispatch(setSession(null));
          clearActiveSessionView();
          if (typeof window !== "undefined")
            window.localStorage.removeItem(BLOG_SESSION_KEY);
          writeBootstrap(projectId, next, null);
        }
      }
      if (isBlogUnauthorized(caught)) {
        await reportAuthFailure(caught);
        return;
      }
      setError(formatError(caught, "A new chat could not be created."));
    } finally {
      if (token === createSessionRef.current) {
        isCreatingSessionRef.current = false;
        setIsCreatingSession(false);
      }
    }
  }, [
    accessToken,
    applyState,
    clearActiveSessionView,
    dispatch,
    loadState,
    projectId,
    readCachedState,
    reportAuthFailure,
    resetSessionUi,
    stopStream,
    updateSessions,
    writeBootstrap,
  ]);

  const handleSelectSession = useCallback(
    async (sessionId: string) => {
      if (!projectId || sessionId === activeSessionRef.current) return;
      stopStream();
      activeSessionRef.current = sessionId;
      dispatch(setSession(sessionId));
      if (typeof window !== "undefined") {
        window.localStorage.setItem(BLOG_SESSION_KEY, sessionId);
      }
      writeBootstrap(projectId, sessionsRef.current, sessionId);
      resetSessionUi();

      const cached = readCachedState(sessionId);
      if (cached) {
        applyState(cached);
        setIsSwitchingSession(false);
        if (shouldStartBlogStreamFor(cached.active_task)) {
          startStream(projectId, sessionId);
        }
        void loadState(projectId, sessionId, { silent: true, background: true }).then(
          (state) => {
            if (!state || activeSessionRef.current !== sessionId) return;
            if (shouldStartBlogStreamFor(state.active_task)) {
              startStream(projectId, sessionId);
            } else {
              stopStream();
            }
          },
        );
        return;
      }

      clearActiveSessionView();
      setIsSwitchingSession(true);
      const state = await loadState(projectId, sessionId);
      if (activeSessionRef.current !== sessionId) return;
      setIsSwitchingSession(false);
      if (state && shouldStartBlogStreamFor(state.active_task)) {
        startStream(projectId, sessionId);
      }
    },
    [
      applyState,
      clearActiveSessionView,
      dispatch,
      loadState,
      projectId,
      readCachedState,
      resetSessionUi,
      startStream,
      stopStream,
      writeBootstrap,
    ],
  );

  const handleDeleteSession = useCallback(
    async (sessionId: string) => {
      if (!projectId || deletingId) return;
      const token = ++deleteSessionRef.current;
      const previousSessions = sessionsRef.current;
      const wasActive = activeSessionRef.current === sessionId;
      const isOptimistic = isOptimisticBlogSession({ id: sessionId });
      const remaining = removeBlogSession(previousSessions, sessionId);
      const fallback = wasActive ? selectRestoredSession(remaining, null) : null;

      setDeletingId(sessionId);
      setError(null);
      if (wasActive) {
        stopStream();
        loadRequestRef.current += 1;
      }
      if (isOptimistic) discardedOptimisticIdsRef.current.add(sessionId);
      updateSessions(() => remaining);
      removeCachedState(sessionId);
      if (wasActive) {
        resetSessionUi();
        clearActiveSessionView();
        if (fallback) {
          activeSessionRef.current = fallback.id;
          dispatch(setSession(fallback.id));
          if (typeof window !== "undefined") {
            window.localStorage.setItem(BLOG_SESSION_KEY, fallback.id);
          }
          writeBootstrap(projectId, remaining, fallback.id);
          const cached = readCachedState(fallback.id);
          if (cached) {
            applyState(cached);
            setIsSwitchingSession(false);
            if (shouldStartBlogStreamFor(cached.active_task))
              startStream(projectId, fallback.id);
            void loadState(projectId, fallback.id, { silent: true, background: true });
          } else {
            setIsSwitchingSession(true);
            void loadState(projectId, fallback.id).finally(() => {
              if (activeSessionRef.current === fallback.id) setIsSwitchingSession(false);
            });
          }
        } else {
          activeSessionRef.current = null;
          dispatch(setSession(null));
          if (typeof window !== "undefined")
            window.localStorage.removeItem(BLOG_SESSION_KEY);
          writeBootstrap(projectId, remaining, null);
        }
      }

      try {
        if (!isOptimistic) {
          await deleteBlogSession(accessToken, projectId, sessionId);
        }
        if (token !== deleteSessionRef.current) return;
        const afterDelete = updateSessions((current) =>
          removeBlogSession(current, sessionId),
        );
        if (afterDelete.length === 0 && !isOptimistic) void handleNewDraft();
      } catch (caught) {
        if (token !== deleteSessionRef.current) return;
        if (!isOptimistic) {
          const restored = updateSessions((current) =>
            restoreBlogSession(current, previousSessions, sessionId),
          );
          const restoreSelection =
            wasActive &&
            (fallback
              ? activeSessionRef.current === fallback.id
              : activeSessionRef.current === null);
          if (restoreSelection) {
            activeSessionRef.current = sessionId;
            dispatch(setSession(sessionId));
            if (typeof window !== "undefined") {
              window.localStorage.setItem(BLOG_SESSION_KEY, sessionId);
            }
            writeBootstrap(projectId, restored, sessionId);
            const cached = readCachedState(sessionId);
            if (cached) applyState(cached);
            void loadState(projectId, sessionId, {
              silent: Boolean(cached),
              background: Boolean(cached),
            });
          }
        }
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        setError(formatError(caught, "The chat could not be deleted."));
      } finally {
        if (token === deleteSessionRef.current) setDeletingId(null);
      }
    },
    [
      accessToken,
      applyState,
      clearActiveSessionView,
      deletingId,
      dispatch,
      handleNewDraft,
      loadState,
      projectId,
      readCachedState,
      removeCachedState,
      reportAuthFailure,
      resetSessionUi,
      startStream,
      stopStream,
      updateSessions,
      writeBootstrap,
    ],
  );

  const handleCopy = useCallback(async () => {
    const markdown = visiblePreview?.markdown ?? "";
    if (!markdown) return;
    setActionBusy("copy");
    setActionError(null);
    setActionErrorKind(null);
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Clipboard is unavailable.");
      }
      await navigator.clipboard.writeText(markdown);
      setCopied(true);
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
      copyTimerRef.current = window.setTimeout(() => setCopied(false), 2200);
    } catch {
      setActionError(
        "The article could not be copied. Select the text and copy it manually.",
      );
      setActionErrorKind("copy");
    } finally {
      setActionBusy(null);
    }
  }, [visiblePreview?.markdown]);

  const handleDownloadPdf = useCallback(async () => {
    if (!projectId || !exportDocument) return;
    setActionBusy("pdf");
    setActionError(null);
    setActionErrorKind(null);
    try {
      await downloadBlogPdf(
        accessToken,
        projectId,
        exportDocument.id,
        exportDocument.title,
        exportDocument.version,
      );
    } catch (caught) {
      if (isBlogUnauthorized(caught)) {
        await reportAuthFailure(caught);
        return;
      }
      setActionError(formatError(caught, "The PDF could not be generated."));
      setActionErrorKind("pdf");
    } finally {
      setActionBusy(null);
    }
  }, [accessToken, exportDocument, projectId, reportAuthFailure]);

  const startDocumentRun = useCallback(
    async (kind: "revise" | "regenerate", instruction?: string) => {
      if (!projectId || !activeDocument || !activeSessionRef.current) return;
      const sessionId = activeSessionRef.current;
      setActionBusy(kind);
      setActionError(null);
      setActionErrorKind(null);
      try {
        if (kind === "revise") {
          await reviseBlog(accessToken, projectId, activeDocument.id, instruction ?? "");
        } else {
          await regenerateBlog(accessToken, projectId, activeDocument.id, true);
        }
        await loadState(projectId, sessionId, true);
        if (activeSessionRef.current === sessionId) {
          startStream(projectId, sessionId);
        }
      } catch (caught) {
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        setActionError(
          formatError(
            caught,
            kind === "revise"
              ? "The revision could not be started."
              : "The article could not be regenerated.",
          ),
        );
        setActionErrorKind(kind);
      } finally {
        setActionBusy(null);
      }
    },
    [accessToken, activeDocument, loadState, projectId, reportAuthFailure, startStream],
  );

  const handleRevise = useCallback(
    (instruction: string) => {
      void startDocumentRun("revise", instruction);
    },
    [startDocumentRun],
  );

  const handleRegenerate = useCallback(() => {
    void startDocumentRun("regenerate");
  }, [startDocumentRun]);

  const handleRetryPreview = useCallback(() => {
    if (!documentId) return;
    setPreviewReloadToken((token) => token + 1);
    void loadPreview(documentId, () => false);
  }, [documentId, loadPreview]);

  const handlePreviewImageRefresh = useCallback(async () => {
    if (!projectId || !currentSessionId || !previewDocumentId) return;
    await refreshLivePreview(projectId, currentSessionId, previewDocumentId, true);
  }, [currentSessionId, previewDocumentId, projectId, refreshLivePreview]);

  const handleRetryAction = useCallback(() => {
    // Retry needs the instruction from the form, so revision errors are best
    // handled by reopening the form; the other three actions are one-click.
    if (actionErrorKind === "pdf") void handleDownloadPdf();
    else if (actionErrorKind === "copy") void handleCopy();
    else if (actionErrorKind === "regenerate") void startDocumentRun("regenerate");
  }, [actionErrorKind, handleCopy, handleDownloadPdf, startDocumentRun]);

  return (
    <BlogShell onSignOut={handleSignOut}>
      <div className="ws-blog-layout">
        <BlogSidebar
          busyId={deletingId}
          currentSessionId={currentSessionId}
          onClose={() => setIsHistoryOpen(false)}
          onDelete={(id) => void handleDeleteSession(id)}
          onNew={() => void handleNewDraft()}
          onSelect={(id) => void handleSelectSession(id)}
          open={isHistoryOpen}
          sessions={sessions}
        />
        <div className="ws-blog-main">
          <BlogHeader
            onNewDraft={() => void handleNewDraft()}
            progressPercent={isQueued ? 0 : (task?.progress_percent ?? 0)}
            showProgress={isStreaming || isSending}
            statusLabel={isQueued ? "Queued" : blogTaskStatusLabel(task?.status)}
            title={
              sessions.find((session) => session.id === currentSessionId)?.title ?? null
            }
          />

          <div className="ws-blog-content">
            {thoughts.length > 0 ? (
              <div className="ws-blog-activity-wrap">
                <BlogActivity
                  isGenerating={isBusy && viewState === "generating"}
                  thoughts={thoughts}
                />
                <BlogSectionChecklist items={checklist} />
              </div>
            ) : null}
            {viewState === "loading" || isSwitchingSession ? (
              <div className="flex flex-col gap-4 px-4 py-6 lg:px-8">
                <SkeletonBlock className="h-20 w-full" />
                <SkeletonBlock className="h-32 w-4/5" />
                <SkeletonBlock className="h-24 w-2/3" />
              </div>
            ) : null}
            {viewState === "error" ? (
              <div className="px-4 py-6 lg:px-8">
                <ErrorState
                  failure={{
                    message: error ?? "Something went wrong.",
                    nextStep: "Try again.",
                  }}
                  onRetry={() => {
                    setError(null);
                    void initializeWorkspace();
                  }}
                  title="Blog workspace"
                />
              </div>
            ) : null}
            {viewState === "empty" ? <BlogEmptyState onPickBrief={setInput} /> : null}
            {!isSwitchingSession &&
            (viewState === "ready" || viewState === "generating") ? (
              <BlogThread
                hasDocument={Boolean(activeDocument)}
                isGenerating={isBusy && viewState === "generating"}
                isPausing={isPausing}
                isQueued={isQueued}
                isResuming={isResuming}
                messages={messages}
                onPause={canPause ? () => void handlePause() : undefined}
                onPreview={() => setShowMobilePreview(true)}
                onResume={canResume ? () => void handleResume() : undefined}
                task={task}
                thoughts={thoughts}
              />
            ) : null}
          </div>

          <div className="ws-blog-composer-wrap">
            <BlogComposer
              busy={isBusy}
              disabled={!projectId}
              onStop={canPause ? () => void handlePause() : undefined}
              onValueChange={setInput}
              onSubmit={(message, brief) => void handleSend(message, brief)}
              value={input}
            />
          </div>
        </div>

        <div
          className={`ws-blog-preview ${showMobilePreview ? "ws-blog-preview--open" : ""}`}
        >
          <div className="ws-blog-preview-bar">
            <div className="flex min-w-0 flex-wrap items-center gap-2.5">
              <h2 className="ws-blog-preview-bar-title">Preview</h2>
              <BlogVersionPicker
                isViewingOlder={isViewingOlder}
                onBackToLatest={() => setViewingDocumentId(null)}
                onSelect={setViewingDocumentId}
                options={versionOptions}
                selectedId={previewDocumentId}
                summary={versionSummary}
              />
            </div>
            <button
              aria-label="Close preview"
              className="ws-btn3d ws-btn3d--ghost ws-blog-preview-close xl:hidden"
              onClick={() => setShowMobilePreview(false)}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[16px]">
                close
              </span>
            </button>
          </div>

          <BlogWarningsBanner key={documentId ?? "none"} warnings={documentWarnings} />

          <BlogPreview
            error={previewError}
            isLoading={isPreviewLoading}
            isRefreshing={isPreviewRefreshing}
            liveStage={task?.current_step ?? null}
            onImageRefresh={handlePreviewImageRefresh}
            onRetry={handleRetryPreview}
            preview={visiblePreview}
          />

          {activeDocument ? (
            <BlogActions
              busy={actionBusy}
              canRegenerate={!isBusy && !isViewingOlder}
              canRevise={!isBusy && !isViewingOlder}
              copied={copied}
              disabled={isBusy}
              error={actionError}
              errorKind={actionErrorKind}
              onCopy={() => void handleCopy()}
              onDownloadPdf={() => void handleDownloadPdf()}
              onRegenerate={handleRegenerate}
              onRetryError={actionErrorKind === "revise" ? null : handleRetryAction}
              onRevise={handleRevise}
            />
          ) : null}
        </div>
      </div>
    </BlogShell>
  );
}
