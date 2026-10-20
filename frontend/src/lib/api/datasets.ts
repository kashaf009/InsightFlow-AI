import { apiRequest } from "./client";

export type UploadFormat = "csv" | "xlsx";

export type DatasetSchema = {
  columns: Array<{ name: string; position: number }>;
  format: UploadFormat;
  content_type: string;
  encoding: string;
  delimiter: string | null;
  worksheet?: string | null;
  available_worksheets?: string[];
};

export type DatasetVersion = {
  id: string;
  version: number;
  kind: "raw" | "cleaned";
  row_count: number | null;
  created_at: string;
  parquet_ready: boolean;
};

export type RunStatus =
  | "queued"
  | "running"
  | "needs_input"
  | "succeeded"
  | "failed"
  | "interrupted";

export type IngestionRun = {
  id: string;
  project_id: string;
  dataset_id: string | null;
  dataset_version_id: string | null;
  run_type: string;
  status: RunStatus;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  summary_json: Record<string, unknown> | null;
  error_code: string | null;
};

export type Dataset = {
  id: string;
  project_id: string;
  name: string;
  source_filename: string;
  row_count: number | null;
  column_count: number | null;
  dataset_schema: DatasetSchema | null;
  created_at: string;
  raw_version: DatasetVersion;
  ingestion_run: IngestionRun | null;
};

export { ApiError } from "./client";

export function uploadDataset(
  accessToken: string,
  projectId: string,
  file: File,
  worksheet?: string,
): Promise<Dataset> {
  const formData = new FormData();
  formData.append("file", file);
  if (worksheet) formData.append("worksheet", worksheet);

  return apiRequest<Dataset>(
    `/projects/${encodeURIComponent(projectId)}/datasets/upload`,
    accessToken,
    { body: formData, method: "POST" },
  );
}

export function getRun(accessToken: string, runId: string): Promise<IngestionRun> {
  return apiRequest<IngestionRun>(`/runs/${encodeURIComponent(runId)}`, accessToken);
}

export function getDataset(accessToken: string, datasetId: string): Promise<Dataset> {
  return apiRequest<Dataset>(`/datasets/${encodeURIComponent(datasetId)}`, accessToken);
}
