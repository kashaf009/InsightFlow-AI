import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { DatasetVersionAuditResponse, DatasetVersionItem } from "@/lib/api/versions";

import { VersionsContent } from "./VersionsView";

const rawVersion: DatasetVersionItem = {
  id: "version-1",
  version: 1,
  kind: "raw",
  parent_version_id: null,
  row_count: 24,
  cleaning_run_id: null,
  created_at: "2026-10-29T10:00:00Z",
  is_latest: false,
  parquet_ready: true,
};

const cleanedVersion: DatasetVersionItem = {
  id: "version-2",
  version: 2,
  kind: "cleaned",
  parent_version_id: "version-1",
  row_count: 23,
  cleaning_run_id: "run-1",
  created_at: "2026-10-30T10:00:00Z",
  is_latest: true,
  parquet_ready: true,
};

const audit: DatasetVersionAuditResponse = {
  dataset_id: "dataset-1",
  version: cleanedVersion,
  applied: true,
  source_version_id: "version-1",
  preview_id: "preview-1",
  approved: true,
  approved_by: "user-1",
  run_id: "run-1",
  run_status: "succeeded",
  started_at: "2026-10-30T10:00:00Z",
  finished_at: "2026-10-30T10:01:00Z",
  operations: [
    {
      id: "operation-1",
      operation_type: "parse_numbers",
      parameters: { column: "amount", decimal_separator: "." },
      affected_rows: 23,
      affected_cells: 23,
      created_at: "2026-10-30T10:01:00Z",
    },
  ],
};

function render(props: React.ComponentProps<typeof VersionsContent>): string {
  return renderToStaticMarkup(React.createElement(VersionsContent, props));
}

describe("VersionsContent", () => {
  it("renders lineage, the locked raw source, and an expanded audit", () => {
    const html = render({
      auditError: {},
      auditLoading: null,
      audits: { "version-2": audit },
      expanded: "version-2",
      onToggleAudit: vi.fn(),
      versions: [rawVersion, cleanedVersion],
    });

    expect(html).toContain("Dataset lineage &amp; versions");
    expect(html).toContain("Cleaned version 2 · from v1");
    expect(html).toContain("Raw file ingestion");
    expect(html).toContain("Read-only source snapshot.");
    expect(html).toContain("Hide audit trail");
    expect(html).toContain("parse_numbers");
    expect(html).toContain("Yes · user-1");
    expect(html).toContain("Stored versions");
    expect(html).toContain("2");
    expect(html).not.toContain("WORM");
    expect(html).not.toContain("SHA-256");
  });

  it("shows the raw audit as an unmodified source", () => {
    const rawAudit: DatasetVersionAuditResponse = {
      ...audit,
      version: rawVersion,
      applied: false,
      source_version_id: null,
      approved: false,
      approved_by: null,
      operations: [],
    };
    const html = render({
      auditError: {},
      auditLoading: null,
      audits: { "version-1": rawAudit },
      expanded: "version-1",
      onToggleAudit: vi.fn(),
      versions: [rawVersion, cleanedVersion],
    });

    expect(html).toContain(
      "This is the raw source version. No cleaning operation has been applied to it.",
    );
  });
});
