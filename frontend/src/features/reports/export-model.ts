import type { ExportKind } from "@/lib/api/exports";
import type { DatasetVersionItem } from "@/lib/api/versions";

export function exportKindLabel(kind: ExportKind): string {
  return kind === "csv" ? "CSV data" : "HTML report";
}

export function formatExportExpiry(expiresAt: string, now: Date = new Date()): string {
  const date = new Date(expiresAt);
  if (Number.isNaN(date.getTime())) return "Expiry unavailable";

  const seconds = Math.round((date.getTime() - now.getTime()) / 1000);
  if (seconds <= 0) return "Download link expired";
  if (seconds < 60) {
    return `Expires in ${seconds} second${seconds === 1 ? "" : "s"}`;
  }

  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) {
    return `Expires in ${minutes} minute${minutes === 1 ? "" : "s"}`;
  }

  const hours = Math.ceil(minutes / 60);
  return `Expires in ${hours} hour${hours === 1 ? "" : "s"}`;
}

export function formatExportTimestamp(expiresAt: string): string {
  const date = new Date(expiresAt);
  if (Number.isNaN(date.getTime())) return "time unavailable";
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function chooseCsvVersion(
  versions: DatasetVersionItem[],
  preferredVersions: number[],
): DatasetVersionItem | null {
  const ready = versions.filter((version) => version.parquet_ready);
  if (ready.length === 0) return null;

  if (preferredVersions.length === 1) {
    const preferred = ready.find((version) => version.version === preferredVersions[0]);
    if (preferred) return preferred;
  }

  return ready.reduce((latest, version) =>
    version.version > latest.version ? version : latest,
  );
}
