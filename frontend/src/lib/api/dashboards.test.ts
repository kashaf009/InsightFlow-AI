import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./client";
import {
  createDashboard,
  deleteDashboard,
  getDashboard,
  listProjectDashboards,
  updateDashboard,
  type DashboardDetail,
} from "./dashboards";

const detail: DashboardDetail = {
  id: "dashboard-1",
  project_id: "project-1",
  dataset_id: "dataset-1",
  dataset_name: "Sales data",
  title: "Executive revenue",
  spec: {
    spec_version: 1,
    widgets: [
      {
        id: "revenue-kpi",
        type: "kpi",
        title: "Revenue",
        result_id: "result-1",
        metric: "revenue",
      },
    ],
  },
  widgets: [],
  created_at: "2026-10-31T10:00:00Z",
  updated_at: "2026-10-31T10:00:00Z",
};

describe("dashboards API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("lists project dashboards with a bounded offset query", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ items: [], limit: 5, offset: 10, total: 0 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(
      listProjectDashboards("access-token", "project 1", 5, 10),
    ).resolves.toMatchObject({ limit: 5, offset: 10 });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects/project%201/dashboards?limit=5&offset=10",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
  });

  it("creates a dashboard with the normalized spec payload", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(detail), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(
      createDashboard("access-token", "project-1", {
        dataset_id: "dataset-1",
        spec: detail.spec,
        title: "Executive revenue",
      }),
    ).resolves.toMatchObject({ id: "dashboard-1" });

    const [url, request] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe("http://localhost:8000/api/v1/projects/project-1/dashboards");
    expect(request).toEqual(
      expect.objectContaining({
        body: JSON.stringify({
          dataset_id: "dataset-1",
          spec: detail.spec,
          title: "Executive revenue",
        }),
        method: "POST",
      }),
    );
  });

  it("loads and updates one dashboard through the owner-scoped routes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() =>
        Promise.resolve(
          new Response(JSON.stringify(detail), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        ),
      ),
    );

    await getDashboard("access-token", "dashboard 1");
    await updateDashboard("access-token", "dashboard-1", {
      spec: detail.spec,
      title: "Updated revenue",
    });

    expect(fetch).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/dashboards/dashboard%201",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
    expect(fetch).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/dashboards/dashboard-1",
      expect.objectContaining({
        body: JSON.stringify({ spec: detail.spec, title: "Updated revenue" }),
        method: "PUT",
      }),
    );
  });

  it("accepts a 204 delete without parsing a body", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 204 })),
    );

    await expect(deleteDashboard("access-token", "dashboard-1")).resolves.toBeUndefined();
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/dashboards/dashboard-1",
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("preserves session-expired errors from the shared envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "SESSION_EXPIRED",
              message: "Your session has expired.",
              next_step: "Sign in again.",
              request_id: "req_session",
            },
          }),
          { status: 401, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const result = listProjectDashboards("expired-token", "project-1");
    await expect(result).rejects.toBeInstanceOf(ApiError);
    await expect(result).rejects.toMatchObject({
      code: "SESSION_EXPIRED",
      requestId: "req_session",
      status: 401,
    });
  });
});
