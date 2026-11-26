import { describe, expect, it } from "vitest";

import type { ChatState, Conversation } from "@/lib/api/chat";
import { ApiError, networkError } from "@/lib/api/client";

import {
  activityFromThought,
  buildChatActivities,
  collectChatArtifacts,
  canComposerEdit,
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
  parseChatArtifact,
  reportPreviewLayout,
  restoreConversation,
  shouldIgnoreStreamEvent,
  shouldStartStreamFor,
  upsertConversation,
  withOptimisticConversation,
  workspaceConnectionMessage,
} from "./chat-workspace-model";

function conversation(id: string, updatedAt = "2026-01-01T00:00:00Z"): Conversation {
  return {
    id,
    project_id: "project-1",
    title: id,
    status: "active",
    created_at: updatedAt,
    updated_at: updatedAt,
  };
}

describe("chat workspace conversation model", () => {
  it("builds identifiable temporary conversations", () => {
    const optimistic = createOptimisticConversation(
      "project-1",
      7,
      "2026-01-02T00:00:00Z",
    );

    expect(optimistic).toEqual({
      id: "optimistic-7",
      project_id: "project-1",
      title: "New analysis",
      status: "active",
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    });
    expect(isOptimisticConversation(optimistic)).toBe(true);
    expect(isOptimisticConversation(conversation("real-id"))).toBe(false);
  });

  it("shows a new chat immediately without duplicating rapid creates", () => {
    const existing = [conversation("c1"), conversation("c2")];
    const first = createOptimisticConversation("project-1", 1);
    const second = createOptimisticConversation("project-1", 2);

    let list = withOptimisticConversation(existing, first);
    list = withOptimisticConversation(list, second);

    expect(list.map((item) => item.id)).toEqual([
      "optimistic-2",
      "optimistic-1",
      "c1",
      "c2",
    ]);
    expect(existing.map((item) => item.id)).toEqual(["c1", "c2"]);
  });

  it("commits a created chat in place and removes duplicates", () => {
    const optimistic = createOptimisticConversation("project-1", 3);
    const original = [conversation("older"), conversation("newer")];

    let list = withOptimisticConversation(original, optimistic);
    list = commitOptimisticConversation(list, optimistic.id, conversation("newer"));

    expect(list.map((item) => item.id)).toEqual(["newer", "older"]);
  });

  it("rolls back a failed delete without discarding newer local changes", () => {
    const previous = [conversation("c1"), conversation("c2"), conversation("c3")];
    let list = removeConversation(previous, "c2");
    list = upsertConversation(list, conversation("c4"));

    expect(list.map((item) => item.id)).toEqual(["c4", "c1", "c3"]);

    const restored = restoreConversation(list, previous, "c2");
    expect(restored.map((item) => item.id)).toEqual(["c4", "c1", "c2", "c3"]);
    expect(restoreConversation(restored, previous, "c2")).toBe(restored);
  });

  it("keeps rapid create/delete/switch state consistent", () => {
    const first = createOptimisticConversation("project-1", 1);
    const second = createOptimisticConversation("project-1", 2);
    let list = withOptimisticConversation(
      [conversation("c1"), conversation("c2")],
      first,
    );
    list = withOptimisticConversation(list, second);
    list = removeConversation(list, first.id);
    list = commitOptimisticConversation(list, second.id, conversation("created"));

    expect(list.map((item) => item.id)).toEqual(["created", "c1", "c2"]);
    expect(
      isStaleConversationResponse({
        conversationId: first.id,
        activeConversationId: "created",
      }),
    ).toBe(true);
  });

  it("picks the next chat immediately and handles deleting the last one", () => {
    const [first, second, third] = [
      conversation("c1"),
      conversation("c2"),
      conversation("c3"),
    ];
    const remaining = removeConversation([first, second, third], second.id);

    expect(pickFallbackConversation(remaining)).toEqual(first);
    expect(pickFallbackConversation(removeConversation([second], second.id))).toBeNull();
    expect(pickFallbackConversation(remaining, third.id)).toEqual(third);
  });

  it("restores the stored chat or falls back to the newest one", () => {
    const [first, second] = [conversation("c1"), conversation("c2")];

    expect(pickRestoredConversation([first, second], "c2")).toEqual(second);
    expect(pickRestoredConversation([first, second], "missing")).toEqual(first);
    expect(pickRestoredConversation([], "c1")).toBeNull();
  });

  it("keeps the composer editable while a task is busy", () => {
    expect(canComposerEdit({ workspaceReady: true, isLoading: false })).toBe(true);
    expect(canComposerEdit({ workspaceReady: false, isLoading: false })).toBe(false);

    const busy = {
      workspaceReady: true,
      isSending: true,
      isCreatingConversation: false,
      isSwitchingConversation: false,
      hasContent: true,
    };
    expect(canComposerSend(busy)).toBe(false);
    expect(canComposerSend({ ...busy, isSending: false })).toBe(true);
    expect(canComposerSend({ ...busy, isSending: false, hasContent: false })).toBe(false);
    expect(canComposerSend({ ...busy, isCreatingConversation: true })).toBe(false);
    expect(canComposerSend({ ...busy, isSwitchingConversation: true })).toBe(false);
  });

  it("only reconnects streams for active tasks", () => {
    expect(shouldStartStreamFor({ status: "pending" })).toBe(true);
    expect(shouldStartStreamFor({ status: "running" })).toBe(true);
    expect(shouldStartStreamFor({ status: "waiting_human" })).toBe(true);
    expect(shouldStartStreamFor({ status: "completed" })).toBe(false);
    expect(shouldStartStreamFor({ status: "failed" })).toBe(false);
    expect(shouldStartStreamFor({ status: "cancelled" })).toBe(false);
    expect(shouldStartStreamFor({ status: "paused" })).toBe(false);
    expect(shouldStartStreamFor({ status: "stopped" })).toBe(false);
    expect(shouldStartStreamFor(null)).toBe(false);
  });

  it("shows control actions only while a run is actively streaming", () => {
    expect(
      canControlTask({ isStreaming: true, status: "running", isControlling: false }),
    ).toBe(true);
    expect(
      canControlTask({ isStreaming: true, status: "pending", isControlling: false }),
    ).toBe(true);
    expect(
      canControlTask({ isStreaming: false, status: "running", isControlling: false }),
    ).toBe(false);
    expect(
      canControlTask({ isStreaming: true, status: "paused", isControlling: false }),
    ).toBe(false);
    expect(
      canControlTask({ isStreaming: true, status: "stopped", isControlling: false }),
    ).toBe(false);
    expect(
      canControlTask({ isStreaming: true, status: "running", isControlling: true }),
    ).toBe(false);
  });

  it("ignores frames from superseded runs and other tasks", () => {
    expect(
      shouldIgnoreStreamEvent({
        runId: 1,
        currentRunId: 2,
        eventTaskId: "task-1",
        activeTaskId: "task-1",
      }),
    ).toBe(true);
    expect(
      shouldIgnoreStreamEvent({
        runId: 2,
        currentRunId: 2,
        eventTaskId: "old-task",
        activeTaskId: "task-1",
      }),
    ).toBe(true);
    expect(
      shouldIgnoreStreamEvent({
        runId: 2,
        currentRunId: 2,
        eventTaskId: "task-1",
        activeTaskId: "task-1",
      }),
    ).toBe(false);
  });

  it("ignores responses from stale conversations and superseded loads", () => {
    expect(
      isStaleConversationResponse({
        conversationId: "c1",
        activeConversationId: "c2",
      }),
    ).toBe(true);
    expect(
      isStaleConversationResponse({
        conversationId: "c1",
        activeConversationId: "c1",
        requestId: 2,
        currentRequestId: 3,
      }),
    ).toBe(true);
    expect(
      isStaleConversationResponse({
        conversationId: "c1",
        activeConversationId: "c1",
        requestId: 3,
        currentRequestId: 3,
      }),
    ).toBe(false);
    expect(
      isStaleConversationResponse({
        conversationId: "c1",
        activeConversationId: "c1",
      }),
    ).toBe(false);
  });

  it("keeps exact queries and web pages in typed activity items", () => {
    const activities = buildChatActivities([
      {
        id: "query-1",
        content: "Searching: “LangGraph checkpointing”",
        createdAt: "2026-01-01T00:00:00Z",
        metadata: {
          phase: "search_query",
          query: "LangGraph checkpointing",
          node: "research",
        },
      },
      {
        id: "result-1",
        content: "Found 2 pages for “LangGraph checkpointing”.",
        createdAt: "2026-01-01T00:00:01Z",
        metadata: {
          phase: "search_result",
          query: "LangGraph checkpointing",
          count: 2,
        },
      },
      {
        id: "source-1",
        content: "Found: LangGraph docs — langchain.ai",
        createdAt: "2026-01-01T00:00:02Z",
        metadata: {
          phase: "source_found",
          title: "LangGraph docs",
          url: "https://langchain.ai/langgraph/",
          domain: "langchain.ai",
        },
      },
    ]);

    expect(activities.map((activity) => activity.kind)).toEqual([
      "search_query",
      "search_result",
      "source",
    ]);
    expect(activities[0].content).toBe("LangGraph checkpointing");
    expect(activities[1].detail).toBe("Query: LangGraph checkpointing");
    expect(activities[2]).toMatchObject({
      content: "LangGraph docs",
      detail: "https://langchain.ai/langgraph/",
      href: "https://langchain.ai/langgraph/",
    });
  });

  it("maps narrated steps and falls back for legacy thoughts", () => {
    const step = activityFromThought({
      id: "step-1",
      content: "Researching: exploring patterns in the persisted data.",
      createdAt: "2026-01-01T00:00:00Z",
      metadata: {
        phase: "step",
        node: "analyze",
        status: "running",
        activity: "researching",
      },
    });
    const legacy = activityFromThought({
      id: "legacy-1",
      content: "Analysis complete.",
      createdAt: "2026-01-01T00:00:01Z",
      metadata: {},
    });

    expect(step).toMatchObject({
      kind: "step",
      label: "Step",
      content: "Researching: exploring patterns in the persisted data.",
      detail: "researching",
    });
    expect(legacy.kind).toBe("step");
  });

  it("parses report artifacts and ignores incomplete or unrelated metadata", () => {
    expect(
      parseChatArtifact({
        type: "report",
        id: "report-1",
        version: "2.0",
        title: "Sales report",
        preview_url: "/reports/report-1",
        pdf_url: "/api/v1/reports/report-1/pdf",
        generated_at: "2026-01-02T03:04:00+00:00",
        etag: '"etag"',
      }),
    ).toMatchObject({
      id: "report-1",
      version: "2.0",
      title: "Sales report",
      pdf_url: "/api/v1/reports/report-1/pdf",
      etag: '"etag"',
    });
    expect(parseChatArtifact({ type: "report", id: "" })).toBeNull();
    expect(parseChatArtifact({ type: "dashboard", id: "d1" })).toBeNull();
    expect(parseChatArtifact(null)).toBeNull();
  });

  it("collects artifacts from persisted messages and task state without duplicates", () => {
    const artifact = {
      type: "report",
      id: "report-1",
      version: "2.0",
      title: "Sales report",
      preview_url: "/reports/report-1",
      pdf_url: "/api/v1/reports/report-1/pdf",
    };
    const state = {
      conversation: conversation("c1"),
      messages: [
        {
          id: "m1",
          conversation_id: "c1",
          role: "assistant",
          content: "Your report is ready.",
          content_type: "text",
          metadata_json: { report_id: "report-1", artifact },
          created_at: "2026-01-01T00:00:00Z",
        },
      ],
      uploads: [],
      active_task: {
        id: "task-1",
        conversation_id: "c1",
        result_json: { artifacts: { report: artifact } },
      },
      thoughts: [],
      needs_human_input: false,
      human_prompt: null,
      actions: [],
    } as unknown as ChatState;

    expect(collectChatArtifacts(state)).toEqual([parseChatArtifact(artifact)]);
  });

  it("opens a report preview without removing the chat column or composer", () => {
    const reportId = openReportPreview({
      id: "report-1",
      report_id: "report-1",
    });
    const layout = reportPreviewLayout({ reportId, composerEnabled: true });

    expect(layout).toEqual({
      reportId: "report-1",
      surface: "report-preview",
      rightSideColumn: false,
      chatVisible: true,
      composerEnabled: true,
    });
    expect(reportPreviewLayout({ reportId: null, composerEnabled: false })).toMatchObject(
      { surface: "none", chatVisible: true, composerEnabled: false },
    );
  });

  it("uses recoverable wording for workspace connection errors", () => {
    const serverError = workspaceConnectionMessage(
      new ApiError(500, "INTERNAL_ERROR", "Boom", "Retry the request."),
    );
    const networkFailure = workspaceConnectionMessage(
      networkError(new TypeError("Failed to fetch")),
    );
    const fallback = workspaceConnectionMessage(null);

    for (const message of [serverError, networkFailure, fallback]) {
      expect(message).not.toContain("Workspace unavailable");
      expect(message).not.toContain("INTERNAL_ERROR");
      expect(message).not.toContain("NETWORK_ERROR");
      expect(message.length).toBeGreaterThan(0);
    }
    expect(serverError).toContain("temporary problem");
    expect(networkFailure).toContain("backend is running");
    expect(fallback.toLowerCase()).toContain("try again");
  });
});
