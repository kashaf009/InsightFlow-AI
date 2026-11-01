import { describe, expect, it } from "vitest";

import type { DatasetVersionItem } from "@/lib/api/versions";

import {
  chooseCsvVersion,
  exportKindLabel,
  formatExportExpiry,
  formatExportTimestamp,
} from "./export-model";

function version(id: string, number: number, parquetReady = true): DatasetVersionItem {
  return {
    id,
    version: number,
    kind: number === 1 ? "raw" : "cleaned",
    parent_version_id: null,
    row_count: 120,
    cleaning_run_id: null,
    created_at: "2026-03-31T10:00:00Z",
    is_latest: false,
    parquet_ready: parquetReady,
  };
}

describe("exportKindLabel", () => {
  it("labels the supported export formats without claiming Excel", () => {
    expect(exportKindLabel("csv")).toBe("CSV data");
    expect(exportKindLabel("report")).toBe("HTML report");
  });
});

describe("formatExportExpiry", () => {
  const now = new Date("2026-03-31T14:45:00Z");

  it("describes a short-lived download link", () => {
    expect(formatExportExpiry("2026-03-31T14:45:30Z", now)).toBe("Expires in 30 seconds");
    expect(formatExportExpiry("2026-03-31T14:49:00Z", now)).toBe("Expires in 4 minutes");
    expect(formatExportExpiry("2026-03-31T16:45:00Z", now)).toBe("Expires in 2 hours");
  });

  it("marks expired and invalid timestamps honestly", () => {
    expect(formatExportExpiry("2026-03-31T14:44:00Z", now)).toBe("Download link expired");
    expect(formatExportExpiry("not-a-date", now)).toBe("Expiry unavailable");
  });
});

describe("formatExportTimestamp", () => {
  it("formats a valid expiry and rejects invalid values", () => {
    expect(formatExportTimestamp("2026-03-31T14:45:00Z")).toContain("2026");
    expect(formatExportTimestamp("not-a-date")).toBe("time unavailable");
  });
});

describe("chooseCsvVersion", () => {
  it("prefers the report version when it is exportable", () => {
    const versions = [version("v1", 1), version("v2", 2), version("v3", 3)];

    expect(chooseCsvVersion(versions, [2])?.id).toBe("v2");
  });

  it("falls back to the latest exportable version for mixed or missing versions", () => {
    const versions = [version("v1", 1), version("v2", 2, false), version("v3", 3)];

    expect(chooseCsvVersion(versions, [])?.id).toBe("v3");
    expect(chooseCsvVersion(versions, [1, 2])?.id).toBe("v3");
  });

  it("returns null when no version has a Parquet artifact", () => {
    expect(
      chooseCsvVersion([version("v1", 1, false), version("v2", 2, false)], [1]),
    ).toBeNull();
  });
});
