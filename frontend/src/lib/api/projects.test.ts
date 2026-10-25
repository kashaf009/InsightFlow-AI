import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, createProject, getProject, listProjects } from "./projects";

describe("projects API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends the bearer token when listing projects", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify([{ id: "project-1", name: "Sales", created_at: "2026-01-01" }]),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        ),
      ),
    );

    await expect(listProjects("access-token")).resolves.toEqual([
      { id: "project-1", name: "Sales", created_at: "2026-01-01" },
    ]);

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects",
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer access-token",
        }),
      }),
    );
  });

  it("loads one owner-scoped project for the overview route", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ id: "project-1", name: "Sales", created_at: "2026-01-01" }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        ),
      ),
    );

    await expect(getProject("access-token", "project-1")).resolves.toEqual({
      id: "project-1",
      name: "Sales",
      created_at: "2026-01-01",
    });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects/project-1",
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer access-token",
        }),
      }),
    );
  });

  it("preserves the backend error envelope for UI recovery", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "PROJECT_NOT_FOUND",
              message: "Project not found.",
              next_step: "Check the project ID and try again.",
              request_id: "req_test",
            },
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const result = createProject("access-token", "Missing");
    await expect(result).rejects.toBeInstanceOf(ApiError);
    await expect(result).rejects.toMatchObject({
      code: "PROJECT_NOT_FOUND",
      nextStep: "Check the project ID and try again.",
      requestId: "req_test",
      status: 404,
    });
  });
});
