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

export type DatasetSummary = {
  id: string;
  project_id: string;
  name: string;
  source_filename: string;
  row_count: number | null;
  column_count: number | null;
  created_at: string;
  raw_version: DatasetVersion;
};

export type DatasetListResponse = {
  items: DatasetSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type InferredType = "empty" | "boolean" | "integer" | "number" | "date" | "string";

export type AnomalyKind =
  | "date_conversion_failure"
  | "number_conversion_failure"
  | "negative_values"
  | "outlier_values"
  | "empty_column";

export type NumericSummary = {
  minimum: number;
  maximum: number;
  mean: number;
  median: number;
  p25: number;
  p75: number;
};

export type CategoricalValue = {
  value: string;
  count: number;
};

export type CategoricalSummary = {
  distinct_count: number;
  top_values: CategoricalValue[];
};

export type ProfileAnomaly = {
  column: string | null;
  kind: AnomalyKind;
  count: number;
  message: string;
};

export type ProfileColumn = {
  name: string;
  position: number;
  inferred_type: InferredType;
  non_null_count: number;
  missing_count: number;
  missing_percent: number;
  distinct_count: number;
  numeric_summary: NumericSummary | null;
  categorical_summary: CategoricalSummary | null;
  anomalies: ProfileAnomaly[];
};

export type DatasetProfile = {
  profile_version: string;
  row_count: number;
  column_count: number;
  missing_value_count: number;
  missing_value_percent: number;
  duplicate_row_count: number;
  columns: ProfileColumn[];
  anomalies: ProfileAnomaly[];
};

export type ProfileStatus =
  | "not_ready"
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "interrupted";

export type ProfileResponse = {
  dataset_id: string;
  status: ProfileStatus;
  run: IngestionRun | null;
  profile: DatasetProfile | null;
  error_code: string | null;
};

export type PreviewColumn = {
  name: string;
  inferred_type: string;
};

export type PreviewResponse = {
  dataset_id: string;
  version: number;
  page: number;
  page_size: number;
  total_rows: number;
  total_pages: number;
  columns: PreviewColumn[];
  rows: Array<Record<string, unknown>>;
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

export function listProjectDatasets(
  accessToken: string,
  projectId: string,
  limit = 20,
  offset = 0,
): Promise<DatasetListResponse> {
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  return apiRequest<DatasetListResponse>(
    `/projects/${encodeURIComponent(projectId)}/datasets?${query.toString()}`,
    accessToken,
  );
}

export function getProfile(
  accessToken: string,
  datasetId: string,
): Promise<ProfileResponse> {
  return apiRequest<ProfileResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/profile`,
    accessToken,
  );
}

export function retryProfile(
  accessToken: string,
  datasetId: string,
): Promise<ProfileResponse> {
  return apiRequest<ProfileResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/profile/retry`,
    accessToken,
    { method: "POST" },
  );
}

export function getPreview(
  accessToken: string,
  datasetId: string,
  page = 1,
  pageSize = 10,
): Promise<PreviewResponse> {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  return apiRequest<PreviewResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/preview?${query.toString()}`,
    accessToken,
  );
}
