import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/client";

import { isSessionError, toRequestFailure } from "./States";

describe("shared request failures", () => {
  it("normalizes server and timeout failures for display", () => {
    const server = toRequestFailure(
      new ApiError(500, "INTERNAL_ERROR", "Boom", "Retry the request."),
    );
    const timeout = toRequestFailure({
      code: "AGENT_TIMEOUT",
      message: "The analysis took too long.",
      next_step: "Try again.",
    });

    expect(server.message).toBe("The server had a temporary problem.");
    expect(server.message).not.toContain("INTERNAL_ERROR");
    expect(timeout.message).toBe("The request took too long.");
    expect(timeout.nextStep).toContain("saved checkpoint");
  });

  it("recognizes session failures from status and stable codes", () => {
    expect(isSessionError(new ApiError(401, "API_ERROR", "No", "Sign in"))).toBe(true);
    expect(isSessionError({ code: "TOKEN_EXPIRED", message: "Expired" })).toBe(true);
    expect(isSessionError(new ApiError(404, "NOT_FOUND", "No", "Back"))).toBe(false);
  });
});
