import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { emptyMapping, type ColumnMappingResponse } from "@/lib/api/mapping";

import { ColumnsContent } from "./ColumnsView";

const mapping: ColumnMappingResponse = {
  dataset_id: "dataset-1",
  schema_version: "1.0",
  columns: [
    { name: "order_date", position: 1, inferred_type: "date" },
    { name: "amount", position: 2, inferred_type: "number" },
    { name: "business_unit", position: 3, inferred_type: "string" },
  ],
  suggestions: [
    {
      field: "date",
      suggested_column: "order_date",
      confidence: "high",
      reason: "Exact alias match for the date field.",
    },
    {
      field: "revenue",
      suggested_column: "amount",
      confidence: "high",
      reason: "Exact alias match for the revenue field.",
    },
    {
      field: "category",
      suggested_column: null,
      confidence: "none",
      reason: "No deterministic alias or type match was found.",
    },
  ],
  confirmed_mapping: emptyMapping(),
  confirmed_at: null,
};

function render(props: React.ComponentProps<typeof ColumnsContent>): string {
  return renderToStaticMarkup(React.createElement(ColumnsContent, props));
}

describe("ColumnsContent", () => {
  it("shows suggestions as unconfirmed evidence with required warnings", () => {
    const html = render({
      draft: { ...emptyMapping(), date: "order_date" },
      draftFromSuggestions: true,
      justSaved: false,
      mapping,
      onChange: vi.fn(),
      onSave: vi.fn(),
      onUseSuggestions: vi.fn(),
      saveError: null,
      savedAt: null,
      saving: false,
    });

    expect(html).toContain("of 8 fields mapped");
    expect(html).toContain("3 required fields missing");
    expect(html).toContain("Suggestions are prefilled but not saved.");
    expect(html).toContain("Exact alias match for the date field.");
    expect(html).toContain("No match");
    expect(html).toContain("Unassigned — select a column");
    expect(html).toContain("Confirm mapping");
  });

  it("shows a confirmed mapping and save state", () => {
    const confirmed = { ...emptyMapping(), date: "order_date", revenue: "amount" };
    const html = render({
      draft: confirmed,
      draftFromSuggestions: false,
      justSaved: true,
      mapping: {
        ...mapping,
        confirmed_mapping: confirmed,
        confirmed_at: "2026-10-30T10:00:00Z",
      },
      onChange: vi.fn(),
      onSave: vi.fn(),
      onUseSuggestions: vi.fn(),
      saveError: null,
      savedAt: "2026-10-30T10:00:00Z",
      saving: false,
    });

    expect(html).toContain("Required fields complete");
    expect(html).toContain("Mapping confirmed and saved.");
    expect(html).toContain("Confirmed");
    expect(html).toContain("Update confirmed mapping");
  });

  it("renders a duplicate assignment error and keeps save disabled", () => {
    const html = render({
      draft: {
        ...emptyMapping(),
        date: "order_date",
        revenue: "amount",
        quantity: "order_date",
      },
      draftFromSuggestions: false,
      justSaved: false,
      mapping,
      onChange: vi.fn(),
      onSave: vi.fn(),
      onUseSuggestions: vi.fn(),
      saveError: null,
      savedAt: null,
      saving: false,
    });

    expect(html).toContain("This column is already assigned to another field.");
    expect(html).toContain("Required fields complete");
    expect(html).toContain("Confirm mapping");
    expect(html).toContain('disabled=""');
  });
});
