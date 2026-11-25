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

const DEFAULT_API_BASE_URL = "http://localhost:8000/api/v1";
const DEFAULT_INTERNAL_API_BASE_URL = "http://127.0.0.1:8000";
const RETRYABLE_STATUSES = new Set([502, 503, 504]);
const RETRY_DELAYS_MS = [250, 750];

function stripTrailingSlashes(value: string): string {
  return value.replace(/\/+$/, "");
}

function isLoopbackHostname(hostname: string): boolean {
  const normalized = hostname
    .trim()
    .toLowerCase()
    .replace(/^\[|\]$/g, "");
  return (
    normalized === "localhost" ||
    normalized === "127.0.0.1" ||
    normalized === "0.0.0.0" ||
    normalized === "::1"
  );
}

/**
 * Resolve the API origin for the current runtime.
 *
 * A localhost API only works when the page is also opened on localhost. When
 * the app is opened from another machine (LAN IP, preview host), reuse that
 * hostname so the browser reaches the same backend instead of its own loopback.
 * A relative value (for example `/api/v1` behind a proxy) is resolved against
 * the page origin in the browser and the internal URL on the server.
 */
function resolveApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim() || DEFAULT_API_BASE_URL;

  if (typeof window === "undefined") {
    if (configured.startsWith("/")) {
      return stripTrailingSlashes(
        `${process.env.API_INTERNAL_URL ?? DEFAULT_INTERNAL_API_BASE_URL}${configured}`,
      );
    }
    return stripTrailingSlashes(configured);
  }

  try {
    const resolved = new URL(configured, window.location.origin);
    if (
      isLoopbackHostname(resolved.hostname) &&
      !isLoopbackHostname(window.location.hostname)
    ) {
      resolved.hostname = window.location.hostname;
    }
    return stripTrailingSlashes(resolved.toString());
  } catch {
    return stripTrailingSlashes(configured);
  }
}

export const apiBaseUrl = resolveApiBaseUrl();

function networkHint(): string {
  if (typeof window === "undefined" || !window.location?.origin) return "";
  const hints = [`Page origin: ${window.location.origin}.`];
  if (window.location.protocol === "https:" && apiBaseUrl.startsWith("http://")) {
    hints.push(
      "An HTTPS page cannot call an HTTP API; use an HTTPS or same-origin proxy URL.",
    );
  }
  return ` ${hints.join(" ")}`;
}

function networkError(cause: unknown): ApiError {
  if (cause instanceof Error && cause.name === "AbortError") {
    throw cause;
  }
  return new ApiError(
    0,
    "NETWORK_ERROR",
    "Could not reach the InsightFlow API.",
    `Check that the backend is running and NEXT_PUBLIC_API_BASE_URL is correct (${apiBaseUrl}), and that CORS allows this origin.${networkHint()}`,
  );
}

function isRetryable(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.code === "NETWORK_ERROR" || RETRYABLE_STATUSES.has(error.status))
  );
}

function abortError(signal: AbortSignal): unknown {
  return signal.reason ?? new DOMException("The request was aborted.", "AbortError");
}

function wait(ms: number, signal?: AbortSignal | null): Promise<void> {
  if (!signal) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }
  if (signal.aborted) {
    return Promise.reject(abortError(signal));
  }
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      clearTimeout(timer);
      reject(abortError(signal));
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

async function performRequest<T>(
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

export async function apiRequest<T>(
  path: string,
  accessToken: string,
  options?: RequestInit,
): Promise<T> {
  const method = (options?.method ?? "GET").toUpperCase();
  // Only safe/idempotent reads are retried; a failed write must surface once.
  const attempts = method === "GET" || method === "HEAD" ? RETRY_DELAYS_MS.length + 1 : 1;
  let lastError: unknown;

  for (let attempt = 0; attempt < attempts; attempt += 1) {
    if (attempt > 0) {
      await wait(RETRY_DELAYS_MS[attempt - 1], options?.signal);
    }
    try {
      return await performRequest<T>(path, accessToken, options);
    } catch (error) {
      lastError = error;
      if (attempt === attempts - 1 || !isRetryable(error)) {
        throw error;
      }
    }
  }

  throw lastError;
}
