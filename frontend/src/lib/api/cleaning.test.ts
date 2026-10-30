import { afterEach, describe, expect, it, vi } from "vitest";

import {
  applyCleaningPreview,
  createCleaningPreview,
  type CleaningPreviewResponse,
} from "./cleaning";
import { getDatasetValidation } from "./validation";

const preview: CleaningPreviewResponse = {
  id: "preview-1",
  dataset_id: "dataset-1",
  source_version_id: "version-1",
  source_version: 1,
  run_id: "run-1",
  status: "succeeded",
  requires_approval: true,
  summary: {
    cleaning_version: "1.0",
    row_count_before: 2,
    row_count_after: 2,
    column_names_before: ["amount"],
    column_names_after: ["amount"],
    operations: [],
    quarantined_row_count: 0,
    quarantined_rows: [],
  },
  created_at: "2026-10-30T10:00:00Z",
};

describe("cleaning and validation API clients", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("creates a preview with the typed plan and source version", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(preview), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    const plan = {
      operations: [{ operation: "trim_whitespace" as const, columns: ["amount"] }],
      key_columns: ["order_id"],
    };
    await createCleaningPreview("token", "dataset-1", plan, "version-1");

    const [, request] = vi.mocked(fetch).mock.calls[0];
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset-1/cleaning-previews",
      expect.objectContaining({ method: "POST" }),
    );
    expect(JSON.parse(String(request?.body))).toEqual({
      plan,
      source_version_id: "version-1",
    });
  });

  it("sends explicit approval on apply", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            preview_id: "preview-1",
            approved: true,
            run: {
              id: "run-2",
              project_id: "project-1",
              dataset_id: "dataset-1",
              dataset_version_id: "version-1",
              run_type: "cleaning",
              status: "queued",
              started_at: null,
              finished_at: null,
              created_at: "2026-10-30T10:00:00Z",
              summary_json: null,
              error_code: null,
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await applyCleaningPreview("token", "preview-1", true);

    const [, request] = vi.mocked(fetch).mock.calls[0];
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/cleaning-previews/preview-1/apply",
      expect.objectContaining({ method: "POST" }),
    );
    expect(JSON.parse(String(request?.body))).toEqual({ approved: true });
  });

  it("reads deterministic validation checks", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            dataset_id: "dataset-1",
            status: "ready",
            version_id: "version-1",
            version: 1,
            version_kind: "raw",
            row_count: 2,
            mapping_confirmed: true,
            checks: [
              {
                key: "required_mapping",
                title: "Required schema mapping",
                status: "passed",
                summary: "Every field required for revenue analysis is confirmed.",
                details: [],
              },
            ],
            checked_at: "2026-10-30T10:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const result = await getDatasetValidation("token", "dataset-1");

    expect(result.status).toBe("ready");
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset-1/validation",
      expect.anything(),
    );
  });
});
