import { describe, expect, it } from "vitest";

import { healthContract } from "./health-contract";

describe("backend health contract", () => {
  it("documents the public API response used by the foundation build", () => {
    expect(healthContract.method).toBe("GET");
    expect(healthContract.path).toBe("/api/v1/health");
    expect(healthContract.access).toBe("public");
    expect(healthContract.response).toEqual({
      status: "ok",
      version: "0.1.0",
    });
  });
});
