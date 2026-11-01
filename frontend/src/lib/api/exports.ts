import { apiRequest } from "./client";

export type ExportKind = "csv" | "report";

export type ExportCreateRequest = {
  kind: ExportKind;
  dataset_id?: string;
  dataset_version_id?: string;
  dashboard_id?: string;
};

export type ExportDetail = {
  id: string;
  project_id: string;
  kind: ExportKind;
  filename: string;
  content_type: string;
  created_at: string;
  expires_at: string;
  expires_in_seconds: number;
  download_url: string;
};

export function createExport(
  accessToken: string,
  projectId: string,
  payload: ExportCreateRequest,
): Promise<ExportDetail> {
  return apiRequest<ExportDetail>(
    `/projects/${encodeURIComponent(projectId)}/exports`,
    accessToken,
    {
      body: JSON.stringify(payload),
      method: "POST",
    },
  );
}

export function getExport(accessToken: string, exportId: string): Promise<ExportDetail> {
  return apiRequest<ExportDetail>(
    `/exports/${encodeURIComponent(exportId)}`,
    accessToken,
  );
}
