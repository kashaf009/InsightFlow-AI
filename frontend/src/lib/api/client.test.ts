import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiBaseUrl, apiRequest } from "./client";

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
    expect((err as ApiError).nextStep).toContain("HTTPS page cannot call an HTTP API");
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
