import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./client";
import { createConversation, deleteConversation, listConversations } from "./chat";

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
});
