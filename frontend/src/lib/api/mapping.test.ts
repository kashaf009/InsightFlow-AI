import { afterEach, describe, expect, it, vi } from "vitest";

import {
  confirmColumnMapping,
  emptyMapping,
  getColumnMapping,
  type ColumnMappingResponse,
} from "./mapping";

const mapping: ColumnMappingResponse = {
  dataset_id: "dataset-1",
  schema_version: "1.0",
  columns: [
    { name: "order_date", position: 1, inferred_type: "date" },
    { name: "amount", position: 2, inferred_type: "number" },
  ],
  suggestions: [
    {
      field: "date",
      suggested_column: "order_date",
      confidence: "high",
      reason: "Exact alias match for the date field.",
    },
  ],
  confirmed_mapping: { ...emptyMapping(), date: "order_date" },
  confirmed_at: null,
};

describe("mapping API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("reads suggestions for one dataset", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(mapping), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    const result = await getColumnMapping("token", "dataset 1");

    expect(result.suggestions[0].confidence).toBe("high");
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset%201/column-mapping",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer token" }),
      }),
    );
  });

  it("confirms a mapping with an explicit PUT body", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(mapping), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await confirmColumnMapping("token", "dataset-1", mapping.confirmed_mapping);

    const [, request] = vi.mocked(fetch).mock.calls[0];
    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset-1/column-mapping",
      expect.objectContaining({ method: "PUT" }),
    );
    expect(JSON.parse(String(request?.body))).toEqual({
      mapping: mapping.confirmed_mapping,
    });
  });

  it("surfaces the safe backend error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "INVALID_COLUMN_MAPPING",
              message: "The mapping references unknown columns.",
              next_step: "Choose columns from the dataset schema.",
              request_id: "req_mapping",
            },
          }),
          { status: 400, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(
      confirmColumnMapping("token", "dataset-1", mapping.confirmed_mapping),
    ).rejects.toMatchObject({
      code: "INVALID_COLUMN_MAPPING",
      requestId: "req_mapping",
    });
  });
});
