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
const SESSION_ERROR_CODES = new Set(["AUTH_REQUIRED", "INVALID_TOKEN", "TOKEN_EXPIRED"]);
const TIMEOUT_ERROR_CODES = new Set(["REQUEST_TIMEOUT", "AGENT_TIMEOUT"]);
const TEMPORARY_API_CODES = new Set([
  "INTERNAL_ERROR",
  "UNAVAILABLE",
  "AGENT_LLM_INVALID_OUTPUT",
]);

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

/**
 * Browser-only hints for a failed request. A server that answered with an HTTP
 * status already gave us the real problem, so callers must not add these hints
 * to 4xx/5xx responses.
 */
export function browserRequestHint(url: string): string {
  if (typeof window === "undefined" || !window.location?.origin) return "";

  let page: URL;
  let target: URL;
  try {
    page = new URL(window.location.origin);
    target = new URL(url, page);
  } catch {
    return "";
  }

  const hints: string[] = [];
  if (page.protocol === "https:" && target.protocol === "http:") {
    hints.push(
      `An HTTPS page cannot call this HTTP API at ${target.origin}; use an HTTPS or same-origin proxy URL.`,
    );
  }
  if (page.origin !== target.origin) {
    hints.push(
      `Page origin: ${page.origin}. API origin: ${target.origin}. Check NEXT_PUBLIC_API_BASE_URL and CORS.`,
    );
  }
  return hints.length > 0 ? ` ${hints.join(" ")}` : "";
}

export function networkError(cause: unknown, url: string = apiBaseUrl): ApiError {
  if (cause instanceof Error && cause.name === "AbortError") {
    throw cause;
  }
  const hint = browserRequestHint(url);
  return new ApiError(
    0,
    "NETWORK_ERROR",
    "The API could not be reached.",
    `Check that the backend is running and that this browser can reach ${url}.${hint}`,
  );
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function toApiError(value: unknown): ApiError | null {
  if (value instanceof ApiError) return value;
  if (!isRecord(value) || typeof value.message !== "string") return null;

  const status = typeof value.status === "number" ? value.status : 0;
  const code =
    typeof value.code === "string" && value.code.length > 0 ? value.code : "API_ERROR";
  const nextStep =
    typeof value.nextStep === "string"
      ? value.nextStep
      : typeof value.next_step === "string"
        ? value.next_step
        : "Try again.";
  const requestId =
    typeof value.requestId === "string"
      ? value.requestId
      : typeof value.request_id === "string"
        ? value.request_id
        : undefined;
  const details = isRecord(value.details) ? (value.details as ErrorDetails) : undefined;

  return new ApiError(status, code, value.message, nextStep, requestId, details);
}

function friendlyFields({
  status,
  code,
  message,
  nextStep,
}: {
  status: number;
  code: string;
  message: string;
  nextStep: string;
}): { message: string; nextStep: string } {
  if (status === 401 || SESSION_ERROR_CODES.has(code)) {
    return {
      message: "Your session needs attention.",
      nextStep: "Sign in again to continue.",
    };
  }
  if (status === 504 || TIMEOUT_ERROR_CODES.has(code)) {
    return {
      message: "The request took too long.",
      nextStep: "Try again. Any work that started continues from its saved checkpoint.",
    };
  }
  if (status === 503 || code === "UNAVAILABLE") {
    return {
      message: "The API is starting or temporarily busy.",
      nextStep: "Wait a moment and try again.",
    };
  }
  if (status === 502 || status >= 500 || TEMPORARY_API_CODES.has(code)) {
    return {
      message: "The server had a temporary problem.",
      nextStep:
        "Try again in a moment. If it continues, share the request ID with support.",
    };
  }
  return {
    message: message.length > 0 ? message : "The request could not be completed.",
    nextStep: nextStep.length > 0 ? nextStep : "Try again.",
  };
}

/** Central parser for HTTP envelopes, SSE error frames, and plain failures. */
export function normalizeApiError(value: unknown): ApiError | null {
  const error = toApiError(value);
  if (!error) return null;
  // networkError() already has browser-specific guidance; do not replace it.
  if (error.status === 0 && error.code === "NETWORK_ERROR") return error;

  const fields = friendlyFields({
    status: error.status,
    code: error.code,
    message: error.message,
    nextStep: error.nextStep,
  });
  return new ApiError(
    error.status,
    error.code,
    fields.message,
    fields.nextStep,
    error.requestId,
    error.details,
  );
}

/** User-facing text: never includes raw error codes such as INTERNAL_ERROR. */
export function formatApiError(value: unknown, fallback: string): string {
  const error = normalizeApiError(value);
  if (!error) return fallback;
  const nextStep = error.nextStep.trim();
  if (!nextStep || nextStep === "Try again.") return error.message;
  return `${error.message} ${nextStep}`;
}

export function isSessionApiError(value: unknown): boolean {
  const error = toApiError(value);
  return error !== null && (error.status === 401 || SESSION_ERROR_CODES.has(error.code));
}

export async function apiErrorFromResponse(response: Response): Promise<ApiError> {
  const body = (await response.json().catch(() => ({}))) as ErrorEnvelope;
  const error = body.error;
  const raw = new ApiError(
    response.status,
    error?.code ?? "API_ERROR",
    error?.message ?? "The request could not be completed.",
    error?.next_step ?? "Try again.",
    error?.request_id,
    error?.details,
  );
  return normalizeApiError(raw) ?? raw;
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

  const url = `${apiBaseUrl}${path}`;
  let response: Response;
  try {
    response = await fetch(url, {
      ...options,
      headers,
    });
  } catch (cause) {
    throw networkError(cause, url);
  }

  if (!response.ok) {
    throw await apiErrorFromResponse(response);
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
