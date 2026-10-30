import { apiRequest } from "./client";

export type ValidationCheckStatus = "passed" | "action_required";

export type ValidationCheck = {
  key: string;
  title: string;
  status: ValidationCheckStatus;
  summary: string;
  details: string[];
};

export type DatasetValidationResponse = {
  dataset_id: string;
  status: "ready" | "action_required";
  version_id: string | null;
  version: number | null;
  version_kind: string | null;
  row_count: number | null;
  mapping_confirmed: boolean;
  checks: ValidationCheck[];
  checked_at: string;
};

export function getDatasetValidation(
  accessToken: string,
  datasetId: string,
): Promise<DatasetValidationResponse> {
  return apiRequest<DatasetValidationResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/validation`,
    accessToken,
  );
}
