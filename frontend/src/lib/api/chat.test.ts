import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./client";
import {
  controlChatTask,
  createConversation,
  deleteConversation,
  listConversations,
  streamChatEvents,
} from "./chat";

describe("chat API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("creates a session for the requested project", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            id: "conv-1",
            project_id: "project-1",
            title: "New analysis",
            status: "active",
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(
      createConversation("access-token", "project 1", "New analysis"),
    ).resolves.toMatchObject({ id: "conv-1" });

    const [url, request] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe("http://localhost:8000/api/v1/projects/project%201/chat/sessions");
    expect(request).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ title: "New analysis" }),
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
  });

  it("lists sessions for a project", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("[]", {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(listConversations("access-token", "project-1")).resolves.toEqual([]);
    expect(vi.mocked(fetch).mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/projects/project-1/chat/sessions",
    );
  });

  it("deletes a session and propagates failures for rollback", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(new Response(null, { status: 204 })),
    );

    await expect(
      deleteConversation("access-token", "project-1", "conv 1"),
    ).resolves.toBeUndefined();

    const [url, request] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe(
      "http://localhost:8000/api/v1/projects/project-1/chat/sessions/conv%201",
    );
    expect(request).toEqual(expect.objectContaining({ method: "DELETE" }));

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: { code: "not_found", message: "Session not found" },
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(
      deleteConversation("access-token", "project-1", "missing"),
    ).rejects.toMatchObject({ status: 404 } satisfies Partial<ApiError>);
  });

  it("calls pause and stop once with the active task id", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              task_id: "task-1",
              status: "paused",
              message: "Paused by you.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        ),
      ),
    );

    await expect(
      controlChatTask("access-token", "project-1", "conv 1", "pause", "task-1"),
    ).resolves.toEqual({
      task_id: "task-1",
      status: "paused",
      message: "Paused by you.",
    });

    expect(vi.mocked(fetch).mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/projects/project-1/chat/sessions/conv%201/pause",
    );
    expect(vi.mocked(fetch).mock.calls[0][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ task_id: "task-1" }),
      }),
    );

    await controlChatTask("access-token", "project-1", "conv-1", "stop");
    expect(vi.mocked(fetch).mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/projects/project-1/chat/sessions/conv-1/stop",
    );
    expect(vi.mocked(fetch).mock.calls[1][1]).toEqual(
      expect.objectContaining({ body: JSON.stringify({}) }),
    );
  });

  it("streams typed activity, artifact, and eta frames with their metadata", async () => {
    const stream = [
      "event: search_query",
      `data: ${JSON.stringify({
        type: "search_query",
        task_id: "task-1",
        content: "Searching: “LangGraph”",
        metadata: { phase: "search_query", query: "LangGraph" },
      })}`,
      "",
      "event: eta",
      `data: ${JSON.stringify({
        type: "eta",
        task_id: "task-1",
        estimate_range_label: "About 24–38s left",
        estimated_remaining_seconds: 30,
      })}`,
      "",
      "event: artifact",
      `data: ${JSON.stringify({
        type: "artifact",
        task_id: "task-1",
        content: "Report ready: Sales report.",
        metadata: { phase: "artifact", version: "2.0" },
        artifact: {
          type: "report",
          id: "report-1",
          preview_url: "/reports/report-1",
          pdf_url: "/api/v1/reports/report-1/pdf",
        },
      })}`,
      "",
      "",
    ].join("\n");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(stream, {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
    );
    const events: Array<Record<string, unknown>> = [];

    await streamChatEvents({
      accessToken: "access-token",
      onEvent: (event) => events.push(event as Record<string, unknown>),
      projectId: "project-1",
      sessionId: "conv-1",
      signal: new AbortController().signal,
    });

    expect(events).toHaveLength(3);
    expect(events[0]).toMatchObject({
      type: "search_query",
      metadata: { query: "LangGraph" },
    });
    expect(events[1]).toMatchObject({
      type: "eta",
      estimate_range_label: "About 24–38s left",
    });
    expect(events[2]).toMatchObject({
      type: "artifact",
      artifact: { id: "report-1", pdf_url: "/api/v1/reports/report-1/pdf" },
    });
  });

  it("throws a typed ApiError when the stream is unauthorized", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: { code: "AUTH_REQUIRED", message: "Invalid token" },
          }),
          { status: 401, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const err = await streamChatEvents({
      accessToken: "access-token",
      onEvent: () => undefined,
      projectId: "project-1",
      sessionId: "conv-1",
      signal: new AbortController().signal,
    }).catch((e: unknown) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 401, code: "AUTH_REQUIRED" });
    expect((err as ApiError).message).toBe("Your session needs attention.");
  });

  it("normalizes a 5xx stream response without browser hints", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(
            JSON.stringify({ error: { code: "INTERNAL_ERROR", message: "Boom" } }),
            { status: 500, headers: { "Content-Type": "application/json" } },
          ),
        ),
    );

    const err = await streamChatEvents({
      accessToken: "access-token",
      onEvent: () => undefined,
      projectId: "project-1",
      sessionId: "conv-1",
      signal: new AbortController().signal,
    }).catch((e: unknown) => e);

    expect(err).toMatchObject({ status: 500, code: "INTERNAL_ERROR" });
    expect((err as ApiError).message).toContain("temporary problem");
    expect((err as ApiError).nextStep).not.toContain("Page origin");
  });

  it("reports a network stream failure with a mixed-content hint when relevant", async () => {
    vi.stubGlobal("window", {
      location: { origin: "https://app.example", protocol: "https:" },
    });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const err = await streamChatEvents({
      accessToken: "access-token",
      onEvent: () => undefined,
      projectId: "project-1",
      sessionId: "conv-1",
      signal: new AbortController().signal,
    }).catch((e: unknown) => e);

    expect(err).toMatchObject({ status: 0, code: "NETWORK_ERROR" });
    expect((err as ApiError).nextStep).toContain("HTTPS page cannot call this HTTP API");
  });
});
