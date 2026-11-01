import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./client";
import { createExport, getExport, type ExportDetail } from "./exports";

const detail: ExportDetail = {
  id: "export-1",
  project_id: "project-1",
  kind: "report",
  filename: "executive-revenue-report.html",
  content_type: "text/html; charset=utf-8",
  created_at: "2026-03-31T14:45:00Z",
  expires_at: "2026-03-31T14:50:00Z",
  expires_in_seconds: 300,
  download_url:
    "http://localhost:8000/api/v1/exports/export-1/download?expires=1&signature=abc",
};

describe("exports API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("creates a report export with only the dashboard selection", async () => {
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
      createExport("access-token", "project 1", {
        kind: "report",
        dashboard_id: "dashboard-1",
      }),
    ).resolves.toMatchObject({ id: "export-1", kind: "report" });

    const [url, request] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe("http://localhost:8000/api/v1/projects/project%201/exports");
    expect(request).toEqual(
      expect.objectContaining({
        body: JSON.stringify({
          kind: "report",
          dashboard_id: "dashboard-1",
        }),
        method: "POST",
      }),
    );
  });

  it("creates a CSV export for one explicit immutable version", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ ...detail, kind: "csv" }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await createExport("access-token", "project-1", {
      kind: "csv",
      dataset_id: "dataset-1",
      dataset_version_id: "version-2",
    });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects/project-1/exports",
      expect.objectContaining({
        body: JSON.stringify({
          kind: "csv",
          dataset_id: "dataset-1",
          dataset_version_id: "version-2",
        }),
      }),
    );
  });

  it("refreshes one export through the owner-scoped route", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(detail), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(getExport("access-token", "export 1")).resolves.toMatchObject({
      id: "export-1",
    });
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/exports/export%201",
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer access-token",
        }),
      }),
    );
  });

  it("preserves expired-link and session errors from the shared envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "EXPORT_NOT_FOUND",
              message: "The export is no longer available.",
              next_step: "Create a new export.",
              request_id: "req_export",
            },
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const result = getExport("access-token", "export-1");
    await expect(result).rejects.toBeInstanceOf(ApiError);
    await expect(result).rejects.toMatchObject({
      code: "EXPORT_NOT_FOUND",
      requestId: "req_export",
      status: 404,
    });
  });
});
