import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { DatasetValidationResponse } from "@/lib/api/validation";

import { ValidationContent } from "./ValidationView";

const base: DatasetValidationResponse = {
  dataset_id: "dataset-1",
  status: "ready",
  version_id: "version-1",
  version: 1,
  version_kind: "raw",
  row_count: 24,
  mapping_confirmed: true,
  checks: [
    {
      key: "required_mapping",
      title: "Required schema mapping",
      status: "passed",
      summary: "Every field required for revenue analysis is confirmed.",
      details: [],
    },
    {
      key: "mapped_columns_present",
      title: "Mapped columns in the latest version",
      status: "passed",
      summary: "All 3 mapped columns exist in the latest version.",
      details: [],
    },
    {
      key: "column_types",
      title: "Analytical column types",
      status: "passed",
      summary: "Mapped date and numeric columns have compatible types.",
      details: [],
    },
    {
      key: "row_availability",
      title: "Rows available for analysis",
      status: "passed",
      summary: "24 rows are stored in the latest version.",
      details: [],
    },
    {
      key: "version_artifact",
      title: "Stored version readiness",
      status: "passed",
      summary: "The latest immutable Parquet artifact is readable.",
      details: [],
    },
  ],
  checked_at: "2026-10-30T10:00:00Z",
};

function render(props: React.ComponentProps<typeof ValidationContent>): string {
  return renderToStaticMarkup(React.createElement(ValidationContent, props));
}

describe("ValidationContent", () => {
  it("reports a ready dataset with all checks", () => {
    const html = render({
      datasetId: "dataset-1",
      onRefresh: vi.fn(),
      projectId: "project-1",
      validation: base,
    });

    expect(html).toContain("Ready for analysis");
    expect(html).toContain("All checks passed");
    expect(html).toContain("Automated integrity proofs");
    expect(html).toContain("24 rows are stored in the latest version.");
    expect(html).toContain("Latest version");
    expect(html).toContain("v1");
  });

  it("surfaces exact action-required details and the fix path", () => {
    const validation: DatasetValidationResponse = {
      ...base,
      status: "action_required",
      checks: base.checks.map((check) =>
        check.key === "column_types"
          ? {
              ...check,
              status: "action_required",
              summary:
                "Some mapped columns still need an explicit deterministic type conversion.",
              details: [
                "date (order_date) is string; parse it as a date.",
                "revenue (amount) is string; parse it as a number.",
              ],
            }
          : check,
      ),
    };
    const html = render({
      datasetId: "dataset-1",
      onRefresh: vi.fn(),
      projectId: "project-1",
      validation,
    });

    expect(html).toContain("Almost ready for analysis");
    expect(html).toContain("1 action required");
    expect(html).toContain("date (order_date) is string; parse it as a date.");
    expect(html).toContain("Preview a type fix");
    expect(html).toContain("Validation never modifies data.");
  });
});
