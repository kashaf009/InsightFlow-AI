import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  apiBaseUrl,
  apiRequest,
  browserRequestHint,
  formatApiError,
  normalizeApiError,
} from "./client";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("apiRequest network handling", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("wraps fetch failures as NETWORK_ERROR after retrying an idempotent read", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);

    const err = await apiRequest("/workspace", "token").catch((e: unknown) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ name: "ApiError", status: 0, code: "NETWORK_ERROR" });
    expect((err as ApiError).nextStep).toContain(apiBaseUrl);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("includes the browser origin and mixed-content guidance in network errors", async () => {
    vi.stubGlobal("window", {
      location: { origin: "https://app.example", protocol: "https:" },
    });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const err = await apiRequest("/workspace", "token").catch((e: unknown) => e);

    expect((err as ApiError).nextStep).toContain("Page origin: https://app.example");
    expect((err as ApiError).nextStep).toContain("HTTPS page cannot call this HTTP API");
  });

  it("does not retry writes", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiRequest("/workspace", "token", { method: "POST", body: "{}" }),
    ).rejects.toMatchObject({ code: "NETWORK_ERROR" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("retries a transient 503 before succeeding", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({ error: { code: "UNAVAILABLE", message: "starting" } }, 503),
      )
      .mockResolvedValueOnce(jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/dashboards/id", "token")).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not retry client errors", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(
          { error: { code: "NOT_FOUND", message: "gone", next_step: "Go back." } },
          404,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/dashboards/id", "token")).rejects.toMatchObject({
      status: 404,
      code: "NOT_FOUND",
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("rethrows AbortError without wrapping", async () => {
    const abort = Object.assign(new Error("aborted"), { name: "AbortError" });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abort));

    await expect(apiRequest("/workspace", "token")).rejects.toBe(abort);
  });

  it("normalizes a 504 timeout without exposing the raw code", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: "REQUEST_TIMEOUT",
            message: "timeout",
            next_step: "Try again.",
          },
        },
        504,
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const err = await apiRequest("/workspace", "token", {
      method: "POST",
      body: "{}",
    }).catch((e: unknown) => e);

    expect(err).toMatchObject({ status: 504, code: "REQUEST_TIMEOUT" });
    expect((err as ApiError).message).toBe("The request took too long.");
    expect((err as ApiError).message).not.toContain("REQUEST_TIMEOUT");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("normalizes 401 as a session problem and never retries it", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: "AUTH_REQUIRED",
            message: "Invalid token",
            next_step: "Try again.",
          },
        },
        401,
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const err = await apiRequest("/workspace", "token").catch((e: unknown) => e);

    expect(err).toMatchObject({ status: 401, code: "AUTH_REQUIRED" });
    expect((err as ApiError).message).toBe("Your session needs attention.");
    expect((err as ApiError).nextStep).toContain("Sign in again");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("normalizes 5xx envelopes without leaking INTERNAL_ERROR to the UI", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: "INTERNAL_ERROR",
            message: "Boom",
            next_step: "Retry the request.",
          },
        },
        500,
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const err = await apiRequest("/workspace", "token", {
      method: "POST",
      body: "{}",
    }).catch((e: unknown) => e);
    const text = formatApiError(err, "Fallback");

    expect(text).toContain("temporary problem");
    expect(text).not.toContain("INTERNAL_ERROR");
    expect(text).not.toContain("Boom");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("retries a 504 on an idempotent read", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ error: { code: "REQUEST_TIMEOUT" } }, 504))
      .mockResolvedValueOnce(jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/health", "token")).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("adds browser-origin guidance only for network failures", async () => {
    vi.stubGlobal("window", {
      location: { origin: "https://app.example", protocol: "https:" },
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({ error: { code: "INTERNAL_ERROR", message: "Boom" } }, 500),
      )
      .mockResolvedValueOnce(jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    const err = await apiRequest("/workspace", "token", {
      method: "POST",
      body: "{}",
    }).catch((e: unknown) => e);

    expect((err as ApiError).nextStep).not.toContain("Page origin");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("omits origin hints for same-origin network failures", async () => {
    vi.stubGlobal("window", {
      location: { origin: "http://localhost:8000", protocol: "http:" },
    });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const err = await apiRequest("/workspace", "token").catch((e: unknown) => e);

    expect((err as ApiError).nextStep).not.toContain("Page origin");
    expect((err as ApiError).nextStep).not.toContain("mixed-content");
  });

  it("normalizes stream error envelopes with snake_case next steps", () => {
    const normalized = normalizeApiError({
      code: "AGENT_TIMEOUT",
      message: "The analysis took too long.",
      next_step: "Try again.",
    });

    expect(normalized).toMatchObject({ status: 0, code: "AGENT_TIMEOUT" });
    expect(normalized?.message).toBe("The request took too long.");
    expect(formatApiError(normalized, "Fallback")).toContain("saved checkpoint");
    expect(browserRequestHint("http://localhost:8000/api/v1")).toBe("");
  });
});

describe("apiBaseUrl resolution", () => {
  beforeEach(() => {
    vi.resetModules();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it("reuses the page hostname when the configured API host is loopback", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://localhost:8000/api/v1");
    vi.stubGlobal("window", {
      location: { origin: "http://10.0.0.7:3000", hostname: "10.0.0.7" },
    });

    const resolved = await import("./client");

    expect(resolved.apiBaseUrl).toBe("http://10.0.0.7:8000/api/v1");
  });

  it("keeps the configured origin when the page is local", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://localhost:8000/api/v1");
    vi.stubGlobal("window", {
      location: { origin: "http://localhost:3000", hostname: "localhost" },
    });

    const resolved = await import("./client");

    expect(resolved.apiBaseUrl).toBe("http://localhost:8000/api/v1");
  });
});
