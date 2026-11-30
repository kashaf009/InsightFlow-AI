import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./client";
import {
  cancelBlogGeneration,
  createBlogSession,
  deleteBlogSession,
  downloadBlogPdf,
  getBlogDocument,
  getBlogPreview,
  getBlogState,
  isBlogTerminalEvent,
  listBlogSessions,
  parseBlogEventBlock,
  pauseBlogGeneration,
  prefetchBlogPdf,
  regenerateBlog,
  resumeBlogGeneration,
  reviseBlog,
  sendBlogBrief,
  streamBlogEvents,
  warmBlogPdf,
  asBlogAccessToken,
  asBlogProjectId,
  type BlogStreamEvent,
} from "./blog";

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

function sseResponse(frames: string[]): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const frame of frames) controller.enqueue(encoder.encode(frame));
      controller.close();
    },
  });
  return new Response(stream, { status: 200 });
}

const frame = (event: string, data: Record<string, unknown>) =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

function waitForTerminal(onDone: (resolve: () => void) => void): Promise<void> {
  return new Promise<void>((resolve) => onDone(resolve));
}

describe("blog API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("creates, lists, and deletes sessions through owner-scoped routes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((_url: string, request?: RequestInit) => {
        if (request?.method === "DELETE") {
          return Promise.resolve(new Response(null, { status: 204 }));
        }
        return Promise.resolve(
          jsonResponse({ id: "session-1" }, request?.method === "POST" ? 201 : 200),
        );
      }),
    );

    await expect(
      createBlogSession(
        asBlogAccessToken("access-token"),
        asBlogProjectId("project 1"),
        "Draft",
      ),
    ).resolves.toMatchObject({ id: "session-1" });
    expect(fetch).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/projects/project%201/blog/sessions",
      expect.objectContaining({
        body: JSON.stringify({ title: "Draft" }),
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
        method: "POST",
      }),
    );

    await expect(
      listBlogSessions(asBlogAccessToken("access-token"), asBlogProjectId("project-1")),
    ).resolves.toMatchObject({
      id: "session-1",
    });
    await expect(
      deleteBlogSession(
        asBlogAccessToken("access-token"),
        asBlogProjectId("project-1"),
        "session 1",
      ),
    ).resolves.toBeUndefined();

    expect(fetch).toHaveBeenNthCalledWith(
      3,
      "http://localhost:8000/api/v1/projects/project-1/blog/sessions/session%201",
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("submits a brief with optional client request id and omits an empty brief", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() => jsonResponse({ status: "processing" })),
    );
    const url =
      "http://localhost:8000/api/v1/projects/project-1/blog/sessions/session-1/messages";

    await sendBlogBrief(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "session-1",
      "Write a guide",
      {
        tone: "practical",
        keywords: ["data quality"],
      },
      "client-1",
    );
    await sendBlogBrief(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "session-1",
      "Write another guide",
    );

    expect(fetch).toHaveBeenNthCalledWith(
      1,
      url,
      expect.objectContaining({
        body: JSON.stringify({
          message: "Write a guide",
          brief: { tone: "practical", keywords: ["data quality"] },
          client_request_id: "client-1",
        }),
        method: "POST",
      }),
    );
    expect(fetch).toHaveBeenNthCalledWith(
      2,
      url,
      expect.objectContaining({
        body: JSON.stringify({ message: "Write another guide" }),
      }),
    );
  });

  it("posts a stop request to the owner-scoped cancel route", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      jsonResponse({
        task_id: "task-1",
        status: "cancelled",
        message: "Stopped by you.",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      cancelBlogGeneration(
        asBlogAccessToken("access-token"),
        asBlogProjectId("project-1"),
        "session 1",
      ),
    ).resolves.toMatchObject({ status: "cancelled", task_id: "task-1" });
    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/projects/project-1/blog/sessions/session%201/cancel",
    );
    expect(fetchMock.mock.calls[0][1]).toEqual(
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("posts pause and resume through owner-scoped routes with the active task id", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.endsWith("/pause")) {
        return jsonResponse({
          task_id: "task-1",
          status: "paused",
          message: "Paused by you.",
        });
      }
      return jsonResponse({
        id: "task-1",
        conversation_id: "session 1",
        task_type: "blog_generate",
        status: "pending",
        progress_percent: 25,
        current_step: "Resuming from checkpoint",
        step_index: 1,
        completed_steps: ["router"],
        result_json: null,
        error_json: null,
        created_at: "2026-11-26T10:00:00Z",
        updated_at: "2026-11-26T10:00:00Z",
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      pauseBlogGeneration(
        asBlogAccessToken("access-token"),
        asBlogProjectId("project-1"),
        "session 1",
        "task-1",
      ),
    ).resolves.toMatchObject({ status: "paused", task_id: "task-1" });
    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/projects/project-1/blog/sessions/session%201/pause",
    );
    expect(fetchMock.mock.calls[0][1]).toEqual(
      expect.objectContaining({
        body: JSON.stringify({ task_id: "task-1" }),
        method: "POST",
      }),
    );

    await expect(
      resumeBlogGeneration(
        asBlogAccessToken("access-token"),
        asBlogProjectId("project-1"),
        "session 1",
        "task-1",
      ),
    ).resolves.toMatchObject({ id: "task-1", status: "pending" });
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/projects/project-1/blog/sessions/session%201/resume",
    );
    expect(fetchMock.mock.calls[1][1]).toEqual(
      expect.objectContaining({
        body: JSON.stringify({ task_id: "task-1" }),
        method: "POST",
      }),
    );
  });

  it("reads state, documents, and previews with encoded ids", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() => jsonResponse({ ok: true })),
    );

    await getBlogState(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "session 1",
    );
    await getBlogDocument(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document 1",
    );
    await getBlogPreview(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document 1",
    );

    expect(vi.mocked(fetch).mock.calls.map(([url]) => url)).toEqual([
      "http://localhost:8000/api/v1/projects/project-1/blog/sessions/session%201/state",
      "http://localhost:8000/api/v1/projects/project-1/blog/documents/document%201",
      "http://localhost:8000/api/v1/projects/project-1/blog/documents/document%201/preview",
    ]);
  });

  it("sends the access token as Bearer and the project id in the path", async () => {
    const fetchMock = vi.fn().mockImplementation(() => jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await getBlogState(
      asBlogAccessToken("jwt-token"),
      asBlogProjectId("project-uuid"),
      "session-uuid",
    );

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      "http://localhost:8000/api/v1/projects/project-uuid/blog/sessions/session-uuid/state",
    );
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer jwt-token");
    expect(headers.get("Accept")).toBe("application/json");
  });

  it("posts revision and regeneration payloads", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() => jsonResponse({ status: "revision_started" })),
    );

    await reviseBlog(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-1",
      "Shorten the intro.",
      {
        tone: "authoritative",
      },
    );
    await regenerateBlog(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-1",
      false,
    );

    expect(fetch).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/projects/project-1/blog/documents/document-1/revise",
      expect.objectContaining({
        body: JSON.stringify({
          instruction: "Shorten the intro.",
          brief: { tone: "authoritative" },
        }),
        method: "POST",
      }),
    );
    expect(fetch).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/projects/project-1/blog/documents/document-1/regenerate",
      expect.objectContaining({
        body: JSON.stringify({ force_refresh: false }),
        method: "POST",
      }),
    );
  });

  it("preserves the standard API error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          {
            error: {
              code: "BLOG_DOCUMENT_NOT_READY",
              message: "Still generating",
              next_step: "Wait for the run to finish.",
              request_id: "req-1",
            },
          },
          409,
        ),
      ),
    );

    const error = await getBlogDocument(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-1",
    ).catch((cause: unknown) => cause);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 409,
      code: "BLOG_DOCUMENT_NOT_READY",
      nextStep: "Wait for the run to finish.",
      requestId: "req-1",
    });
  });

  it("downloads the PDF blob and revokes its object URL after the download starts", async () => {
    vi.useFakeTimers();
    const anchor = { href: "", download: "", click: vi.fn(), remove: vi.fn() };
    const createElement = vi.fn(() => anchor);
    const appendChild = vi.fn();
    vi.stubGlobal("document", { createElement, body: { appendChild } });
    const createObjectURL = vi
      .spyOn(URL, "createObjectURL")
      .mockReturnValue("blob:article-pdf");
    const revokeObjectURL = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const blob = new Blob(["%PDF-1.7"], { type: "application/pdf" });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(blob, { status: 200 })),
    );

    await downloadBlogPdf(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-1",
      "Data Quality Guide",
    );

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects/project-1/blog/documents/document-1/pdf",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
    expect(createObjectURL).toHaveBeenCalledWith(blob);
    expect(anchor.href).toBe("blob:article-pdf");
    expect(anchor.download).toBe("data-quality-guide.pdf");
    expect(appendChild).toHaveBeenCalledWith(anchor);
    expect(anchor.click).toHaveBeenCalledOnce();
    expect(anchor.remove).toHaveBeenCalledOnce();
    // The URL must survive the click so the browser can read the blob.
    expect(revokeObjectURL).not.toHaveBeenCalled();

    vi.advanceTimersByTime(1000);

    expect(revokeObjectURL).toHaveBeenCalledWith("blob:article-pdf");
    vi.useRealTimers();
  });

  it("warms the server cache then reuses a prefetched PDF on download", async () => {
    vi.useFakeTimers();
    const anchor = { href: "", download: "", click: vi.fn(), remove: vi.fn() };
    vi.stubGlobal("document", {
      createElement: vi.fn(() => anchor),
      body: { appendChild: vi.fn() },
    });
    const createObjectURL = vi
      .spyOn(URL, "createObjectURL")
      .mockReturnValue("blob:prefetched");
    const revokeObjectURL = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const blob = new Blob(["%PDF-1.7"], { type: "application/pdf" });
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.endsWith("/pdf/warm")) {
        return Promise.resolve(jsonResponse({ status: "warming" }, 202));
      }
      return Promise.resolve(new Response(blob, { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    await warmBlogPdf(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-warm",
    );
    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/projects/project-1/blog/documents/document-warm/pdf/warm",
    );
    expect(fetchMock.mock.calls[0][1]).toEqual(
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );

    await prefetchBlogPdf(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-warm",
      4,
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/projects/project-1/blog/documents/document-warm/pdf",
    );

    await downloadBlogPdf(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-warm",
      "Warmed Guide",
      4,
    );

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(createObjectURL).toHaveBeenCalledWith(blob);
    expect(anchor.download).toBe("warmed-guide.pdf");
    vi.advanceTimersByTime(1000);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:prefetched");
    vi.useRealTimers();
  });

  it("refetches the PDF when the prefetched article version is stale", async () => {
    vi.useFakeTimers();
    const anchor = { href: "", download: "", click: vi.fn(), remove: vi.fn() };
    vi.stubGlobal("document", {
      createElement: vi.fn(() => anchor),
      body: { appendChild: vi.fn() },
    });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:versioned");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const stale = new Blob(["version 1"], { type: "application/pdf" });
    const current = new Blob(["version 2"], { type: "application/pdf" });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(stale, { status: 200 }))
      .mockResolvedValueOnce(new Response(current, { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await prefetchBlogPdf(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-version",
      1,
    );
    await downloadBlogPdf(
      asBlogAccessToken("access-token"),
      asBlogProjectId("project-1"),
      "document-version",
      "Versioned Guide",
      2,
    );

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(URL.createObjectURL).toHaveBeenCalledWith(current);
    vi.advanceTimersByTime(1000);
    vi.useRealTimers();
  });

  it("reports a failed PDF download without touching object URLs", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 503 })),
    );
    const createObjectURL = vi.spyOn(URL, "createObjectURL");

    await expect(
      downloadBlogPdf(
        asBlogAccessToken("access-token"),
        asBlogProjectId("project-1"),
        "document-1",
        "Guide",
      ),
    ).rejects.toThrow("The article PDF could not be generated.");
    expect(createObjectURL).not.toHaveBeenCalled();
  });

  it("parses SSE frames and ignores keep-alive or malformed blocks", () => {
    const payload = { type: "thought", id: "thought-1", content: "Chose a direct route" };
    expect(parseBlogEventBlock(frame("thought", payload))).toEqual(payload);
    expect(parseBlogEventBlock(": keep-alive\n\n")).toBeNull();
    expect(parseBlogEventBlock("event: task\ndata: {not json}\n\n")).toBeNull();
    expect(parseBlogEventBlock('data: {"type":42}\n\n')).toBeNull();
    expect(
      parseBlogEventBlock(
        'event: thought\ndata: {"type":"thought",\ndata: "id":"t1"}\n\n',
      ),
    ).toEqual({ type: "thought", id: "t1" });
  });

  it("classifies only done and error as terminal", () => {
    expect(isBlogTerminalEvent({ type: "done" })).toBe(true);
    expect(isBlogTerminalEvent({ type: "error" })).toBe(true);
    expect(isBlogTerminalEvent({ type: "cancelled" })).toBe(true);
    expect(isBlogTerminalEvent({ type: "paused" })).toBe(true);
    expect(isBlogTerminalEvent({ type: "task" })).toBe(false);
    expect(isBlogTerminalEvent({ type: "thought" })).toBe(false);
  });

  it("streams events and stops on done without reconnecting", async () => {
    const thought: BlogStreamEvent = { type: "thought", id: "t1", content: "Routing" };
    const done: BlogStreamEvent = { type: "done", status: "completed" };
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(sseResponse([frame("thought", thought), frame("done", done)])),
    );
    const events: BlogStreamEvent[] = [];

    const cleanup = streamBlogEvents({
      accessToken: asBlogAccessToken("access-token"),
      projectId: asBlogProjectId("project-1"),
      sessionId: "session-1",
      onEvent: (event) => events.push(event),
      maxReconnects: 2,
    });
    await waitForTerminal((resolve) => {
      const check = setInterval(() => {
        if (events.some(isBlogTerminalEvent)) {
          clearInterval(check);
          resolve();
        }
      }, 1);
    });
    cleanup();

    expect(events).toEqual([thought, done]);
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects/project-1/blog/sessions/session-1/stream",
      expect.objectContaining({
        headers: expect.objectContaining({
          Accept: "text/event-stream",
          Authorization: "Bearer access-token",
        }),
      }),
    );
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("reconnects after a transport drop with no terminal event", async () => {
    const done: BlogStreamEvent = { type: "done", status: "completed" };
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(
          sseResponse([frame("thought", { type: "thought", id: "t1" })]),
        )
        .mockResolvedValueOnce(sseResponse([frame("done", done)])),
    );
    const events: BlogStreamEvent[] = [];

    const cleanup = streamBlogEvents({
      accessToken: asBlogAccessToken("access-token"),
      projectId: asBlogProjectId("project-1"),
      sessionId: "session-1",
      onEvent: (event) => events.push(event),
      maxReconnects: 1,
    });
    await waitForTerminal((resolve) => {
      const check = setInterval(() => {
        if (events.some(isBlogTerminalEvent)) {
          clearInterval(check);
          resolve();
        }
      }, 1);
    });
    cleanup();

    expect(fetch).toHaveBeenCalledTimes(2);
    expect(events.map((event) => event.type)).toEqual(["thought", "done"]);
  });

  it("aborts the in-flight stream when cleanup is called", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sseResponse([])));
    const cleanup = streamBlogEvents({
      accessToken: asBlogAccessToken("access-token"),
      projectId: asBlogProjectId("project-1"),
      sessionId: "session-1",
      onEvent: () => {},
      maxReconnects: 0,
    });

    cleanup();

    const request = vi.mocked(fetch).mock.calls[0][1];
    expect(request?.signal?.aborted).toBe(true);
  });

  it("reports connection errors and stops when reconnects are exhausted", async () => {
    const onConnectionError = vi.fn();
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));

    const cleanup = streamBlogEvents({
      accessToken: asBlogAccessToken("access-token"),
      projectId: asBlogProjectId("project-1"),
      sessionId: "session-1",
      onEvent: () => {},
      onConnectionError,
      maxReconnects: 0,
    });

    await waitForTerminal((resolve) => {
      const check = setInterval(() => {
        if (onConnectionError.mock.calls.length > 0) {
          clearInterval(check);
          resolve();
        }
      }, 1);
    });
    cleanup();

    expect(onConnectionError).toHaveBeenCalledWith(
      expect.objectContaining({ message: "offline" }),
    );
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
