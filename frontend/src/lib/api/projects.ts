export type Project = {
  id: string;
  name: string;
  created_at: string;
};

type ErrorEnvelope = {
  error?: {
    code?: string;
    message?: string;
    next_step?: string;
    request_id?: string;
  };
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly nextStep: string;
  readonly requestId?: string;

  constructor(
    status: number,
    code: string,
    message: string,
    nextStep: string,
    requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.nextStep = nextStep;
    this.requestId = requestId;
  }
}

const apiBaseUrl = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1"
).replace(/\/$/, "");

async function request<T>(
  path: string,
  accessToken: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...options,
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as ErrorEnvelope;
    const error = body.error;
    throw new ApiError(
      response.status,
      error?.code ?? "API_ERROR",
      error?.message ?? "The request could not be completed.",
      error?.next_step ?? "Try again.",
      error?.request_id,
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function listProjects(accessToken: string): Promise<Project[]> {
  return request<Project[]>("/projects", accessToken);
}

export function createProject(accessToken: string, name: string): Promise<Project> {
  return request<Project>("/projects", accessToken, {
    body: JSON.stringify({ name }),
    method: "POST",
  });
}

export function deleteProject(accessToken: string, projectId: string): Promise<void> {
  return request<void>(`/projects/${encodeURIComponent(projectId)}`, accessToken, {
    method: "DELETE",
  });
}
