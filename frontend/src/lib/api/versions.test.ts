import { afterEach, describe, expect, it, vi } from "vitest";

import { getVersionAudit, listDatasetVersions } from "./versions";

describe("versions API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("lists versions for a dataset", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            dataset_id: "dataset-1",
            versions: [
              {
                id: "version-1",
                version: 1,
                kind: "raw",
                parent_version_id: null,
                row_count: 2,
                cleaning_run_id: null,
                created_at: "2026-10-30T10:00:00Z",
                is_latest: true,
                parquet_ready: true,
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const result = await listDatasetVersions("token", "dataset-1");

    expect(result.versions[0].kind).toBe("raw");
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset-1/versions",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer token" }),
      }),
    );
  });

  it("reads one version audit", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            dataset_id: "dataset-1",
            version: {
              id: "version-2",
              version: 2,
              kind: "cleaned",
              parent_version_id: "version-1",
              row_count: 2,
              cleaning_run_id: "run-1",
              created_at: "2026-10-30T10:05:00Z",
              is_latest: true,
              parquet_ready: true,
            },
            applied: true,
            source_version_id: "version-1",
            preview_id: "preview-1",
            approved: true,
            approved_by: "user-1",
            run_id: "run-1",
            run_status: "succeeded",
            started_at: "2026-10-30T10:00:00Z",
            finished_at: "2026-10-30T10:01:00Z",
            operations: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const result = await getVersionAudit("token", "dataset-1", "version-2");

    expect(result.approved).toBe(true);
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset-1/versions/version-2/audit",
      expect.anything(),
    );
  });
});
