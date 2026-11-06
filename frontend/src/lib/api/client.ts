export type ErrorDetails = Record<string, unknown>;

type ErrorEnvelope = {
  error?: {
    code?: string;
    message?: string;
    next_step?: string;
    request_id?: string;
    details?: ErrorDetails;
  };
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly nextStep: string;
  readonly requestId?: string;
  readonly details?: ErrorDetails;

  constructor(
    status: number,
    code: string,
    message: string,
    nextStep: string,
    requestId?: string,
    details?: ErrorDetails,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.nextStep = nextStep;
    this.requestId = requestId;
    this.details = details;
  }
}

const apiBaseUrl = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1"
).replace(/\/$/, "");

export { apiBaseUrl };

function networkError(cause: unknown): ApiError {
  if (cause instanceof Error && cause.name === "AbortError") {
    throw cause;
  }
  return new ApiError(
    0,
    "NETWORK_ERROR",
    "Could not reach the InsightFlow API.",
    `Check that the backend is running and NEXT_PUBLIC_API_BASE_URL is correct (${apiBaseUrl}), and that CORS allows this origin.`,
  );
}

export async function apiRequest<T>(
  path: string,
  accessToken: string,
  options?: RequestInit,
): Promise<T> {
  const providedHeaders = new Headers(options?.headers);
  const headers: Record<string, string> = {};
  providedHeaders.forEach((value, key) => {
    headers[key] = value;
  });
  headers.Accept = "application/json";
  headers.Authorization = `Bearer ${accessToken}`;

  const isMultipart =
    typeof FormData !== "undefined" && options?.body instanceof FormData;
  if (!isMultipart && !providedHeaders.has("Content-Type")) {
    headers["Content-Type"] = "application/json";
  }

  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...options,
      headers,
    });
  } catch (cause) {
    throw networkError(cause);
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as ErrorEnvelope;
    const error = body.error;
    throw new ApiError(
      response.status,
      error?.code ?? "API_ERROR",
      error?.message ?? "The request could not be completed.",
      error?.next_step ?? "Try again.",
      error?.request_id,
      error?.details,
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
