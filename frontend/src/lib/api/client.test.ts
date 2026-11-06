import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiBaseUrl, apiRequest } from "./client";

describe("apiRequest network handling", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("wraps fetch failures as NETWORK_ERROR ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(apiRequest("/workspace", "token")).rejects.toMatchObject({
      name: "ApiError",
      status: 0,
      code: "NETWORK_ERROR",
    });
    const err = await apiRequest("/workspace", "token").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).nextStep).toContain(apiBaseUrl);
  });

  it("rethrows AbortError without wrapping", async () => {
    const abort = Object.assign(new Error("aborted"), { name: "AbortError" });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abort));

    await expect(apiRequest("/workspace", "token")).rejects.toBe(abort);
  });
});
