import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, getRun, uploadDataset } from "./datasets";

describe("datasets API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends an authenticated multipart upload without overriding the browser boundary", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            id: "dataset-1",
            project_id: "project-1",
            name: "sales",
            source_filename: "sales.xlsx",
            row_count: 12,
            column_count: 3,
            dataset_schema: null,
            created_at: "2026-10-20T12:00:00Z",
            raw_version: {
              id: "version-1",
              version: 1,
              kind: "raw",
              row_count: 12,
              created_at: "2026-10-20T12:00:00Z",
              parquet_ready: false,
            },
            ingestion_run: null,
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const file = new File(["date,revenue\n2026-01-01,12\n"], "sales.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    await uploadDataset("access-token", "project-1", file, "Sales");

    const [, request] = vi.mocked(fetch).mock.calls[0];
    const formData = request?.body as FormData;
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects/project-1/datasets/upload",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
        method: "POST",
      }),
    );
    expect(formData.get("file")).toBe(file);
    expect(formData.get("worksheet")).toBe("Sales");
    expect(request?.headers).not.toHaveProperty("Content-Type");
  });

  it("preserves worksheet choices from the safe backend error details", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "WORKSHEET_REQUIRED",
              message: "This workbook contains more than one worksheet.",
              next_step: "Choose a worksheet, then retry.",
              request_id: "req_sheet",
              details: { available_worksheets: ["Sales", "Notes"] },
            },
          }),
          { status: 400, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const file = new File(["workbook"], "sales.xlsx");
    const result = uploadDataset("access-token", "project-1", file);
    await expect(result).rejects.toBeInstanceOf(ApiError);
    await expect(result).rejects.toMatchObject({
      code: "WORKSHEET_REQUIRED",
      details: { available_worksheets: ["Sales", "Notes"] },
      requestId: "req_sheet",
    });
  });

  it("reads the owner-scoped run status for polling", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            id: "run-1",
            project_id: "project-1",
            dataset_id: "dataset-1",
            dataset_version_id: "version-1",
            run_type: "ingestion",
            status: "succeeded",
            started_at: "2026-10-20T12:00:00Z",
            finished_at: "2026-10-20T12:00:01Z",
            created_at: "2026-10-20T12:00:00Z",
            summary_json: { row_count: 12, format: "parquet" },
            error_code: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(getRun("access-token", "run-1")).resolves.toMatchObject({
      id: "run-1",
      status: "succeeded",
    });
  });
});
