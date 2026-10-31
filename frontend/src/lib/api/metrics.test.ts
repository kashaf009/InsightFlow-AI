import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./client";
import { queryMetrics } from "./metrics";

describe("metrics API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts a bounded metric query and returns the stored result ID", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            result_id: "result-1",
            dataset_id: "dataset-1",
            dataset_version_id: "version-1",
            dataset_version: 1,
            version_kind: "raw",
            row_count: 12,
            metric_version: "1.0",
            computed_at: null,
            anchor_date: "2026-03-31",
            date_range: null,
            filters: [],
            returns_policy: "net",
            metrics: [],
            groups: null,
            series: null,
            comparison: null,
            assumptions: [],
            warnings: [],
            missing_fields: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(
      queryMetrics("access-token", "dataset 1", {
        granularity: "month",
        metrics: ["revenue"],
      }),
    ).resolves.toMatchObject({ result_id: "result-1" });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset%201/metrics/query",
      expect.objectContaining({
        body: JSON.stringify({ granularity: "month", metrics: ["revenue"] }),
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
        method: "POST",
      }),
    );
  });

  it("surfaces dashboard data errors with the shared envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "MISSING_FIELDS",
              message: "Revenue cannot be calculated for this dataset.",
              next_step: "Map the revenue column, then retry.",
              request_id: "req_metric",
            },
          }),
          { status: 400, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const result = queryMetrics("access-token", "dataset-1", {
      metrics: ["revenue"],
    });

    await expect(result).rejects.toBeInstanceOf(ApiError);
    await expect(result).rejects.toMatchObject({
      code: "MISSING_FIELDS",
      nextStep: "Map the revenue column, then retry.",
      requestId: "req_metric",
    });
  });
});
