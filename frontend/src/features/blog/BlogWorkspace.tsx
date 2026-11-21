"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api/client";
import {
  createBlogSession,
  deleteBlogSession,
  getBlogState,
  listBlogSessions,
  sendBlogBrief,
  streamBlogEvents,
  type BlogBriefInput,
  type BlogState,
} from "@/lib/api/blog";
import { openWorkspace } from "@/lib/api/workspace";
import { useAppDispatch, useAppSelector } from "@/store/hooks";
import {
  addSession,
  addThought,
  removeSession,
  setActiveDocument,
  setDocuments,
  setMessages,
  setSession,
  setSessions,
  setStreaming,
  setThoughts,
  setTask,
  updateTaskSnapshot,
} from "@/store/slices/blogSlice";
import { ErrorState, SkeletonBlock } from "@/features/workspace/States";

import { BlogComposer } from "./BlogComposer";
import { BlogShell } from "./BlogShell";
import { BlogEmptyState } from "./BlogEmptyState";
import { BlogHeader } from "./BlogHeader";
import { BlogSidebar } from "./BlogSidebar";
import { BlogThread } from "./BlogThread";
import type { BlogAuthRecoveryResult } from "./blog-auth-recovery";
import {
  activeBlogDocument,
  blogTaskStatusLabel,
  mapBlogState,
  thoughtFromStreamEvent,
} from "./blog-model";
import {
  BLOG_SESSION_KEY,
  BLOG_STATE_CACHE_PREFIX,
  deriveBlogViewState,
  isBlogUnauthorized,
  parseCachedBlogState,
  selectRestoredSession,
  serializeCachedBlogState,
} from "./blog-workspace-model";

const TERMINAL_TASK_STATUSES = new Set(["completed", "failed", "cancelled"]);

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

export function BlogWorkspace({
  accessToken,
  onSessionExpired,
  onSignOut,
}: {
  accessToken: string;
  onSessionExpired: (failedToken: string) => Promise<BlogAuthRecoveryResult>;
  onSignOut: () => void;
}) {
  const dispatch = useAppDispatch();
  const {
    sessions,
    currentSessionId,
    messages,
    task,
    documents,
    activeDocumentId,
    isStreaming,
  } = useAppSelector((state) => state.blog);

  const [projectId, setProjectId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [showMobilePreview, setShowMobilePreview] = useState(false);

  const activeSessionRef = useRef<string | null>(null);
  const loadRequestRef = useRef(0);
  const stopStreamRef = useRef<(() => void) | null>(null);
  const cacheRef = useRef<Map<string, BlogState>>(new Map());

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
  const viewState = deriveBlogViewState({
    isLoading,
    error,
    messages,
    task,
  });

  const readCachedState = useCallback((sessionId: string): BlogState | null => {
    const mem = cacheRef.current.get(sessionId);
    if (mem) return mem;
    if (typeof window === "undefined") return null;
    try {
      const state = parseCachedBlogState(
        window.localStorage.getItem(BLOG_STATE_CACHE_PREFIX + sessionId),
      );
      if (state) cacheRef.current.set(sessionId, state);
      return state;
    } catch {
      return null;
    }
  }, []);

  const writeCachedState = useCallback((state: BlogState) => {
    cacheRef.current.set(state.conversation.id, state);
    if (typeof window === "undefined") return;
    try {
      window.localStorage.setItem(
        BLOG_STATE_CACHE_PREFIX + state.conversation.id,
        serializeCachedBlogState(state, Date.now()),
      );
    } catch {
      // Cache is best-effort; a quota error must not block the workspace.
    }
  }, []);

  const removeCachedState = useCallback((sessionId: string) => {
    cacheRef.current.delete(sessionId);
    if (typeof window === "undefined") return;
    try {
      window.localStorage.removeItem(BLOG_STATE_CACHE_PREFIX + sessionId);
    } catch {
      // Ignore storage errors.
    }
  }, []);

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

  const stopStream = useCallback(() => {
    stopStreamRef.current?.();
    stopStreamRef.current = null;
    dispatch(setStreaming(false));
  }, [dispatch]);

  const loadState = useCallback(
    async (activeProjectId: string, sessionId: string, silent = false) => {
      const requestId = ++loadRequestRef.current;
      const cached = readCachedState(sessionId);
      if (cached && activeSessionRef.current === sessionId) applyState(cached);
      try {
        const state = await getBlogState(activeProjectId, accessToken, sessionId);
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
        if (!silent) setError(formatError(caught, "The draft could not be loaded."));
        return null;
      }
    },
    [accessToken, applyState, readCachedState, reportAuthFailure],
  );

  const startStream = useCallback(
    (activeProjectId: string, sessionId: string) => {
      stopStream();
      if (activeSessionRef.current !== sessionId) return;
      dispatch(setStreaming(true));
      const cleanup = streamBlogEvents({
        accessToken,
        projectId: activeProjectId,
        sessionId,
        onEvent: (event) => {
          if (activeSessionRef.current !== sessionId) return;
          if (event.type === "thought") {
            const thought = thoughtFromStreamEvent(event, event.task_id ?? "");
            if (thought) dispatch(addThought(thought));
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
          if (event.type === "done") {
            stopStream();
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
    [accessToken, dispatch, loadState, stopStream],
  );

  const initializeWorkspace = useCallback(
    async (isCancelled?: () => boolean) => {
      stopStream();
      setIsLoading(true);
      setError(null);
      setProjectId(null);
      try {
        const workspace = await openWorkspace(accessToken);
        if (isCancelled?.()) return;
        if (!workspace.project_id) {
          setError("Your workspace could not be opened. Check the backend connection.");
          return;
        }
        const activeProjectId = workspace.project_id;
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
        dispatch(setSessions(available));

        const stored =
          typeof window !== "undefined"
            ? window.localStorage.getItem(BLOG_SESSION_KEY)
            : null;
        const selected = selectRestoredSession(available, stored);
        if (!selected) return;
        activeSessionRef.current = selected.id;
        dispatch(setSession(selected.id));
        if (typeof window !== "undefined") {
          window.localStorage.setItem(BLOG_SESSION_KEY, selected.id);
        }

        const state = await loadState(activeProjectId, selected.id);
        if (
          state &&
          activeSessionRef.current === selected.id &&
          state.active_task &&
          !TERMINAL_TASK_STATUSES.has(state.active_task.status)
        ) {
          startStream(activeProjectId, selected.id);
        }
      } catch (caught) {
        if (isCancelled?.()) return;
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        setError(formatError(caught, "The article workspace could not be opened."));
      } finally {
        if (!isCancelled?.()) setIsLoading(false);
      }
    },
    [accessToken, dispatch, loadState, reportAuthFailure, startStream, stopStream],
  );

  useEffect(() => {
    let cancelled = false;
    void initializeWorkspace(() => cancelled);
    return () => {
      cancelled = true;
      stopStream();
    };
  }, [initializeWorkspace, stopStream]);

  const handleSend = useCallback(
    async (message: string, brief: BlogBriefInput) => {
      if (!projectId || !activeSessionRef.current || isSending) return;
      const sessionId = activeSessionRef.current;
      setIsSending(true);
      setError(null);
      try {
        const accepted = await sendBlogBrief(
          accessToken,
          projectId,
          sessionId,
          message,
          brief,
          newRequestId(),
        );
        await loadState(projectId, sessionId, true);
        if (accepted.status !== "duplicate" && activeSessionRef.current === sessionId) {
          startStream(projectId, sessionId);
        }
      } catch (caught) {
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        setError(formatError(caught, "Your brief could not be sent. Try again."));
        setInput(message);
      } finally {
        setIsSending(false);
      }
    },
    [accessToken, isSending, loadState, projectId, reportAuthFailure, startStream],
  );

  const handleNewDraft = useCallback(async () => {
    if (!projectId || isSending) return;
    stopStream();
    setIsSending(true);
    setError(null);
    try {
      const created = await createBlogSession(accessToken, projectId, "New article");
      dispatch(addSession(created));
      dispatch(setSession(created.id));
      dispatch(setMessages([]));
      dispatch(setThoughts([]));
      dispatch(setTask(null));
      dispatch(setDocuments([]));
      dispatch(setActiveDocument(null));
      activeSessionRef.current = created.id;
      if (typeof window !== "undefined") {
        window.localStorage.setItem(BLOG_SESSION_KEY, created.id);
      }
      setShowMobilePreview(false);
      setIsHistoryOpen(false);
      await loadState(projectId, created.id, true);
    } catch (caught) {
      if (isBlogUnauthorized(caught)) {
        await reportAuthFailure(caught);
        return;
      }
      setError(formatError(caught, "A new draft could not be created."));
    } finally {
      setIsSending(false);
    }
  }, [
    accessToken,
    dispatch,
    isSending,
    loadState,
    projectId,
    reportAuthFailure,
    stopStream,
  ]);

  const handleSelectSession = useCallback(
    async (sessionId: string) => {
      if (!projectId || sessionId === activeSessionRef.current) return;
      stopStream();
      activeSessionRef.current = sessionId;
      dispatch(setSession(sessionId));
      dispatch(setMessages([]));
      dispatch(setThoughts([]));
      dispatch(setTask(null));
      setError(null);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(BLOG_SESSION_KEY, sessionId);
      }
      setShowMobilePreview(false);
      const state = await loadState(projectId, sessionId);
      if (
        state &&
        activeSessionRef.current === sessionId &&
        state.active_task &&
        !TERMINAL_TASK_STATUSES.has(state.active_task.status)
      ) {
        startStream(projectId, sessionId);
      }
    },
    [dispatch, loadState, projectId, startStream, stopStream],
  );

  const handleDeleteSession = useCallback(
    async (sessionId: string) => {
      if (!projectId || deletingId) return;
      setDeletingId(sessionId);
      setError(null);
      try {
        await deleteBlogSession(accessToken, projectId, sessionId);
        stopStream();
        dispatch(removeSession(sessionId));
        removeCachedState(sessionId);
        if (activeSessionRef.current === sessionId) {
          const remaining = sessions.filter((session) => session.id !== sessionId);
          const next = selectRestoredSession(remaining, null);
          activeSessionRef.current = next?.id ?? null;
          dispatch(setSession(next?.id ?? null));
          if (typeof window !== "undefined") {
            if (next) window.localStorage.setItem(BLOG_SESSION_KEY, next.id);
            else window.localStorage.removeItem(BLOG_SESSION_KEY);
          }
          if (next) {
            dispatch(setMessages([]));
            dispatch(setThoughts([]));
            dispatch(setTask(null));
            await loadState(projectId, next.id, true);
          }
        }
      } catch (caught) {
        if (isBlogUnauthorized(caught)) {
          await reportAuthFailure(caught);
          return;
        }
        setError(formatError(caught, "The draft could not be deleted."));
      } finally {
        setDeletingId(null);
      }
    },
    [
      accessToken,
      deletingId,
      dispatch,
      loadState,
      projectId,
      removeCachedState,
      reportAuthFailure,
      sessions,
      stopStream,
    ],
  );

  const isBusy = isStreaming || isSending;

  return (
    <BlogShell onSignOut={onSignOut}>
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
            onToggleHistory={() => setIsHistoryOpen((current) => !current)}
            progressPercent={task?.progress_percent ?? 0}
            showProgress={isBusy}
            statusLabel={blogTaskStatusLabel(task?.status)}
            title={
              sessions.find((session) => session.id === currentSessionId)?.title ?? null
            }
          />

          <div className="ws-blog-content">
            {viewState === "loading" ? (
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
            {viewState === "ready" || viewState === "generating" ? (
              <BlogThread
                hasDocument={Boolean(activeDocument)}
                isGenerating={isBusy && viewState === "generating"}
                messages={messages}
                onPreview={() => setShowMobilePreview(true)}
                task={task}
              />
            ) : null}
          </div>

          <div className="ws-blog-composer-wrap">
            <BlogComposer
              busy={isSending}
              disabled={isBusy || !projectId}
              onValueChange={setInput}
              onSubmit={(message, brief) => void handleSend(message, brief)}
              value={input}
            />
          </div>
        </div>

        <div
          className={`ws-blog-preview ${showMobilePreview ? "ws-blog-preview--open" : ""}`}
        >
          <div className="flex items-center justify-between gap-2 border-b border-[#1b3d6b] px-4 py-3">
            <h2 className="font-display text-[15px] text-[#eef7ff]">Preview</h2>
            <button
              aria-label="Close preview"
              className="ws-btn3d ws-btn3d--ghost xl:hidden"
              onClick={() => setShowMobilePreview(false)}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[16px]">
                close
              </span>
            </button>
          </div>
          {activeDocument ? (
            <div className="flex flex-col gap-2 p-4" data-ws-reveal>
              <span className="text-[11px] uppercase tracking-wide text-[#7f9ab9]">
                Version {activeDocument.version} · {activeDocument.mode}
              </span>
              <h3 className="font-display text-[18px] text-[#eef7ff]">
                {activeDocument.title}
              </h3>
              <p className="text-[13px] text-[#93aac8]">
                {activeDocument.word_count ?? 0} words ·{" "}
                {activeDocument.reading_time_minutes ?? 0} min read
              </p>
              <p className="mt-2 text-[12px] text-[#7f9ab9]">
                Full preview, sources, and export arrive in the next workspace update.
              </p>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-3 px-6 py-12 text-center">
              <span aria-hidden="true" className="ws-icon text-[28px] text-[#7dd3fc]">
                article
              </span>
              <p className="text-[13px] text-[#93aac8]">
                Your finished article will appear here.
              </p>
            </div>
          )}
        </div>
      </div>
    </BlogShell>
  );
}
