import { describe, expect, it } from "vitest";

import {
  authErrorMessage,
  isDuplicateEmailError,
  isEmailNotConfirmedError,
} from "./errors";

describe("safe Supabase auth error mapping", () => {
  it("maps invalid credentials without exposing provider payloads", () => {
    const error = { code: "invalid_credentials", message: "Invalid login credentials" };

    expect(authErrorMessage(error, "signin")).toBe(
      "The email or password you entered is incorrect. Please check and try again.",
    );
  });

  it("recognizes confirmation and duplicate-account errors", () => {
    expect(isEmailNotConfirmedError({ message: "Email not confirmed" })).toBe(true);
    expect(isDuplicateEmailError({ code: "user_already_exists" })).toBe(true);
    expect(authErrorMessage({ code: "user_already_exists" }, "signup")).toContain(
      "already exists",
    );
  });

  it("uses safe generic copy for provider failures", () => {
    expect(
      authErrorMessage({ message: "provider internals: secret=abc" }, "signup"),
    ).toBe("We could not complete account creation. Check your details and try again.");
  });
});
