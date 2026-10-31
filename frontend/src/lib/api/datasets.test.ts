import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  getPreview,
  getProfile,
  getRun,
  listProjectDatasets,
  retryProfile,
  uploadDataset,
} from "./datasets";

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

  it("gets the typed profile response for a dataset", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            dataset_id: "dataset-1",
            status: "succeeded",
            run: null,
            profile: {
              profile_version: "1.0",
              row_count: 5,
              column_count: 2,
              missing_value_count: 1,
              missing_value_percent: 10,
              duplicate_row_count: 0,
              columns: [
                {
                  name: "amount",
                  position: 1,
                  inferred_type: "number",
                  non_null_count: 4,
                  missing_count: 1,
                  missing_percent: 20,
                  distinct_count: 4,
                  numeric_summary: {
                    minimum: 1,
                    maximum: 10,
                    mean: 5.5,
                    median: 5,
                    p25: 2.5,
                    p75: 8,
                  },
                  categorical_summary: null,
                  anomalies: [],
                },
              ],
              anomalies: [],
            },
            error_code: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const response = await getProfile("access-token", "dataset-1");

    expect(response.profile?.columns[0]?.numeric_summary?.p25).toBe(2.5);
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset-1/profile",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
  });

  it("posts a profile retry to the dataset endpoint", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            dataset_id: "dataset-1",
            status: "queued",
            run: null,
            profile: null,
            error_code: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(retryProfile("access-token", "dataset-1")).resolves.toMatchObject({
      dataset_id: "dataset-1",
      status: "queued",
    });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset-1/profile/retry",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
  });

  it("gets a typed paginated preview with backend query names", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            dataset_id: "dataset-1",
            version: 1,
            page: 2,
            page_size: 2,
            total_rows: 5,
            total_pages: 3,
            columns: [
              { name: "name", inferred_type: "string" },
              { name: "amount", inferred_type: "number" },
            ],
            rows: [
              { name: "A-102", amount: 7.25 },
              { name: "A-103", amount: 90 },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const response = await getPreview("access-token", "dataset-1", 2, 2);

    expect(response.rows[0]?.amount).toBe(7.25);
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset-1/preview?page=2&page_size=2",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
  });

  it("preserves session-expired ApiErrors for profile requests", async () => {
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

    const result = getProfile("expired-token", "dataset-1");

    await expect(result).rejects.toBeInstanceOf(ApiError);
    await expect(result).rejects.toMatchObject({
      status: 401,
      code: "SESSION_EXPIRED",
      nextStep: "Sign in again.",
      requestId: "req_session",
    });
  });
});

describe("project dataset list", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("requests a bounded newest-first list for the project owner", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            items: [
              {
                id: "dataset-1",
                project_id: "project-1",
                name: "Sales data",
                source_filename: "sales.csv",
                row_count: 12,
                column_count: 4,
                created_at: "2026-10-30T10:00:00Z",
                raw_version: {
                  id: "version-1",
                  version: 1,
                  kind: "raw",
                  row_count: 12,
                  created_at: "2026-10-30T10:00:00Z",
                  parquet_ready: true,
                },
              },
            ],
            limit: 5,
            offset: 0,
            total: 1,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(
      listProjectDatasets("access-token", "project 1", 5, 0),
    ).resolves.toMatchObject({ total: 1 });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects/project%201/datasets?limit=5&offset=0",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
  });
});
