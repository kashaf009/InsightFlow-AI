import { apiRequest } from "./client";

export type WorkspaceConversation = {
  id: string;
  project_id: string;
  title: string | null;
  status: string;
  created_at: string;
  updated_at: string;
};

export type Workspace = {
  project_id: string | null;
  name: string | null;
  created_at: string | null;
  conversations: WorkspaceConversation[];
};

export function openWorkspace(accessToken: string): Promise<Workspace> {
  return apiRequest<Workspace>("/workspace", accessToken, { method: "POST" });
}

export function getWorkspace(accessToken: string): Promise<Workspace> {
  return apiRequest<Workspace>("/workspace", accessToken);
}
