import { apiRequest } from "./client";
import type { IngestionRun } from "./datasets";

export type TrimWhitespaceOperation = {
  operation: "trim_whitespace";
  columns?: string[] | null;
};

export type NormalizeColumnNamesOperation = {
  operation: "normalize_column_names";
};

export type ParseDatesOperation = {
  operation: "parse_dates";
  column: string;
  format: string;
  errors?: "quarantine" | "leave";
};

export type ParseNumbersOperation = {
  operation: "parse_numbers";
  column: string;
  decimal_separator?: "." | ",";
  thousands_separator?: "." | "," | null;
  errors?: "quarantine" | "leave";
};

export type FlagDuplicatesOperation = {
  operation: "flag_duplicates";
  columns?: string[] | null;
};

export type FlagOutliersOperation = {
  operation: "flag_outliers";
  columns?: string[] | null;
  multiplier?: number;
};

export type MissingValuesOperation = {
  operation: "missing_values";
  columns: string[];
  policy: "leave" | "quarantine" | "fill_constant";
  fill_value?: string | number | boolean | null;
};

export type CleaningOperation =
  | TrimWhitespaceOperation
  | NormalizeColumnNamesOperation
  | ParseDatesOperation
  | ParseNumbersOperation
  | FlagDuplicatesOperation
  | FlagOutliersOperation
  | MissingValuesOperation;

export type CleaningPlan = {
  cleaning_version?: string;
  operations: CleaningOperation[];
  key_columns: string[];
};

export type CleaningChangeSample = {
  source_row_number: number | null;
  column: string;
  before: unknown;
  after: unknown;
};

export type CleaningOperationSummary = {
  operation: string;
  parameters: Record<string, unknown>;
  rows_before: number;
  rows_after: number;
  affected_rows: number;
  affected_cells: number;
  affected_row_percent: number;
  affected_cell_percent: number;
  quarantined_rows: number;
  requires_approval: boolean;
  anomaly_labels: string[];
  details: Record<string, unknown>;
  samples: CleaningChangeSample[];
};

export type QuarantinedRow = {
  source_row_number: number;
  operation: string;
  reason: string;
  values: Record<string, unknown>;
};

export type CleaningPreviewSummary = {
  cleaning_version: string;
  row_count_before: number;
  row_count_after: number;
  column_names_before: string[];
  column_names_after: string[];
  operations: CleaningOperationSummary[];
  quarantined_row_count: number;
  quarantined_rows: QuarantinedRow[];
};

export type CleaningPreviewResponse = {
  id: string;
  dataset_id: string;
  source_version_id: string;
  source_version: number;
  run_id: string;
  status: "succeeded";
  requires_approval: boolean;
  summary: CleaningPreviewSummary;
  created_at: string;
};

export type CleaningApplyResponse = {
  preview_id: string;
  approved: boolean;
  run: IngestionRun;
};

export function createCleaningPreview(
  accessToken: string,
  datasetId: string,
  plan: CleaningPlan,
  sourceVersionId?: string,
): Promise<CleaningPreviewResponse> {
  return apiRequest<CleaningPreviewResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/cleaning-previews`,
    accessToken,
    {
      body: JSON.stringify({ plan, source_version_id: sourceVersionId ?? null }),
      method: "POST",
    },
  );
}

export function getCleaningPreview(
  accessToken: string,
  previewId: string,
): Promise<CleaningPreviewResponse> {
  return apiRequest<CleaningPreviewResponse>(
    `/cleaning-previews/${encodeURIComponent(previewId)}`,
    accessToken,
  );
}

export function applyCleaningPreview(
  accessToken: string,
  previewId: string,
  approved: boolean,
): Promise<CleaningApplyResponse> {
  return apiRequest<CleaningApplyResponse>(
    `/cleaning-previews/${encodeURIComponent(previewId)}/apply`,
    accessToken,
    { body: JSON.stringify({ approved }), method: "POST" },
  );
}
