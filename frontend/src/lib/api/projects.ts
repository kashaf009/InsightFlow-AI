import { apiRequest } from "./client";

export { ApiError } from "./client";

export type Project = {
  id: string;
  name: string;
  created_at: string;
};

export function listProjects(accessToken: string): Promise<Project[]> {
  return apiRequest<Project[]>("/projects", accessToken);
}

export function getProject(accessToken: string, projectId: string): Promise<Project> {
  return apiRequest<Project>(`/projects/${encodeURIComponent(projectId)}`, accessToken);
}

export function createProject(accessToken: string, name: string): Promise<Project> {
  return apiRequest<Project>("/projects", accessToken, {
    body: JSON.stringify({ name }),
    method: "POST",
  });
}

export function deleteProject(accessToken: string, projectId: string): Promise<void> {
  return apiRequest<void>(`/projects/${encodeURIComponent(projectId)}`, accessToken, {
    method: "DELETE",
  });
}
