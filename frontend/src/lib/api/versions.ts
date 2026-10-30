import { apiRequest } from "./client";

export type DatasetVersionItem = {
  id: string;
  version: number;
  kind: "raw" | "cleaned";
  parent_version_id: string | null;
  row_count: number | null;
  cleaning_run_id: string | null;
  created_at: string;
  is_latest: boolean;
  parquet_ready: boolean;
};

export type DatasetVersionListResponse = {
  dataset_id: string;
  versions: DatasetVersionItem[];
};

export type CleaningAuditOperation = {
  id: string;
  operation_type: string;
  parameters: Record<string, unknown>;
  affected_rows: number;
  affected_cells: number;
  created_at: string;
};

export type DatasetVersionAuditResponse = {
  dataset_id: string;
  version: DatasetVersionItem;
  applied: boolean;
  source_version_id: string | null;
  preview_id: string | null;
  approved: boolean;
  approved_by: string | null;
  run_id: string | null;
  run_status: string | null;
  started_at: string | null;
  finished_at: string | null;
  operations: CleaningAuditOperation[];
};

export function listDatasetVersions(
  accessToken: string,
  datasetId: string,
): Promise<DatasetVersionListResponse> {
  return apiRequest<DatasetVersionListResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/versions`,
    accessToken,
  );
}

export function getVersionAudit(
  accessToken: string,
  datasetId: string,
  versionId: string,
): Promise<DatasetVersionAuditResponse> {
  return apiRequest<DatasetVersionAuditResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/versions/${encodeURIComponent(versionId)}/audit`,
    accessToken,
  );
}
