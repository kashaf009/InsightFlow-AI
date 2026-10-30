import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { CleaningPreviewResponse } from "@/lib/api/cleaning";
import { emptyMapping, type ColumnMappingResponse } from "@/lib/api/mapping";

import { CleaningContent, type CleaningDraft } from "./CleaningView";

const mapping: ColumnMappingResponse = {
  dataset_id: "dataset-1",
  schema_version: "1.0",
  columns: [
    { name: "order_date", position: 1, inferred_type: "string" },
    { name: "amount", position: 2, inferred_type: "string" },
    { name: "order_id", position: 3, inferred_type: "string" },
  ],
  suggestions: [],
  confirmed_mapping: {
    ...emptyMapping(),
    date: "order_date",
    revenue: "amount",
    order_id: "order_id",
  },
  confirmed_at: "2026-10-30T10:00:00Z",
};

const draft: CleaningDraft = {
  trim_whitespace: { enabled: true, columns: ["order_id"] },
  normalize_column_names: { enabled: false },
  parse_dates: {
    enabled: false,
    column: "order_date",
    format: "%Y-%m-%d",
    errors: "quarantine",
  },
  parse_numbers: {
    enabled: true,
    column: "amount",
    decimal_separator: ".",
    thousands_separator: ",",
    errors: "quarantine",
  },
  flag_duplicates: { enabled: false, columns: ["order_id", "amount"] },
  flag_outliers: { enabled: false, columns: ["amount"], multiplier: 1.5 },
  missing_values: {
    enabled: true,
    columns: ["order_id"],
    policy: "quarantine",
    fill_value: "",
    fill_is_number: false,
  },
};

const preview: CleaningPreviewResponse = {
  id: "preview-12345678",
  dataset_id: "dataset-1",
  source_version_id: "version-1",
  source_version: 1,
  run_id: "run-1",
  status: "succeeded",
  requires_approval: true,
  summary: {
    cleaning_version: "1.0",
    row_count_before: 3,
    row_count_after: 2,
    column_names_before: ["order_date", "amount", "order_id"],
    column_names_after: ["order_date", "amount", "order_id"],
    operations: [
      {
        operation: "trim_whitespace",
        parameters: { columns: ["order_id"] },
        rows_before: 3,
        rows_after: 3,
        affected_rows: 1,
        affected_cells: 1,
        affected_row_percent: 33.3333,
        affected_cell_percent: 11.1111,
        quarantined_rows: 0,
        requires_approval: false,
        anomaly_labels: [],
        details: { columns: ["order_id"] },
        samples: [
          {
            source_row_number: 1,
            column: "order_id",
            before: " A-1 ",
            after: "A-1",
          },
        ],
      },
      {
        operation: "parse_numbers",
        parameters: { column: "amount" },
        rows_before: 3,
        rows_after: 3,
        affected_rows: 3,
        affected_cells: 3,
        affected_row_percent: 100,
        affected_cell_percent: 33.3333,
        quarantined_rows: 1,
        requires_approval: true,
        anomaly_labels: ["number_parse_failures_detected"],
        details: { column: "amount", parse_failure_count: 1 },
        samples: [
          {
            source_row_number: 1,
            column: "amount",
            before: "1,234.50",
            after: 1234.5,
          },
        ],
      },
    ],
    quarantined_row_count: 1,
    quarantined_rows: [
      {
        source_row_number: 2,
        operation: "parse_numbers",
        reason: "number_parse_failed",
        values: { order_id: "B-2", amount: "not-a-number" },
      },
    ],
  },
  created_at: "2026-10-30T10:00:00Z",
};

function render(props: React.ComponentProps<typeof CleaningContent>): string {
  return renderToStaticMarkup(React.createElement(CleaningContent, props));
}

const baseProps: React.ComponentProps<typeof CleaningContent> = {
  applyError: null,
  applyRun: null,
  applying: false,
  approval: false,
  datasetId: "dataset-1",
  draft,
  mapping,
  onApply: vi.fn(),
  onApprovalChange: vi.fn(),
  onDraftChange: vi.fn(),
  onPreview: vi.fn(),
  plan: null,
  preview: null,
  previewError: null,
  previewLoading: false,
  projectId: "project-1",
};

describe("CleaningContent", () => {
  it("renders the plan without presenting unverified results", () => {
    const html = render({
      ...baseProps,
      draft: { ...draft, trim_whitespace: { enabled: false, columns: [] } },
    });

    expect(html).toContain("Build a cleaning plan");
    expect(html).toContain("Select common checks");
    expect(html).toContain("Preview before apply");
    expect(html).toContain("No format is guessed.");
    expect(html).not.toContain("SOC2");
    expect(html).not.toContain("WORM");
  });

  it("shows before/after samples, quarantine evidence, and an approval gate", () => {
    const html = render({
      ...baseProps,
      plan: {
        operations: [
          { operation: "trim_whitespace", columns: ["order_id"] },
          {
            operation: "parse_numbers",
            column: "amount",
            decimal_separator: ".",
            thousands_separator: ",",
            errors: "quarantine",
          },
        ],
        key_columns: ["order_id", "order_date"],
      },
      preview,
    });

    expect(html).toContain("Preview: exactly what will change");
    expect(html).toContain("Approval required");
    expect(html).toContain(
      "I reviewed the preview and approve these high-impact changes.",
    );
    expect(html).toContain("1,234.50");
    expect(html).toContain("1234.5");
    expect(html).toContain("Quarantined rows");
    expect(html).toContain("Number parse failed");
    expect(html).toContain("Raw version stays immutable");
    expect(html).toContain("Apply selected changes");
  });
});
