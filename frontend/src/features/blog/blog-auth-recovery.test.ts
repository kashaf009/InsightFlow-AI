import { describe, expect, it, vi } from "vitest";

import { createBlogAuthRecovery } from "./blog-auth-recovery";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, reject, resolve };
}

describe("createBlogAuthRecovery", () => {
  it("shares one session check across concurrent 401s", async () => {
    const check = deferred<{ accessToken: string }>();
    const onRecovered = vi.fn();
    const getSession = vi.fn(() => check.promise);
    const recovery = createBlogAuthRecovery({ getSession, onRecovered });

    const first = recovery.handleExpired("stale");
    const second = recovery.handleExpired("stale");
    const third = recovery.handleExpired("stale");
    expect(recovery.isRecovering()).toBe(true);

    check.resolve({ accessToken: "fresh" });

    await expect(Promise.all([first, second, third])).resolves.toEqual([
      "recovered",
      "recovered",
      "recovered",
    ]);
    expect(getSession).toHaveBeenCalledTimes(1);
    expect(onRecovered).toHaveBeenCalledTimes(1);
    expect(onRecovered).toHaveBeenCalledWith("fresh");
    expect(recovery.isRecovering()).toBe(false);
  });

  it("recovers with the token Supabase refreshed on its own", async () => {
    const onRecovered = vi.fn();
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "fresh" }),
      onRecovered,
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");
    expect(onRecovered).toHaveBeenCalledWith("fresh");
  });

  it("never signs out when the session still holds the rejected token", async () => {
    const onRecovered = vi.fn();
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "still-current" }),
      onRecovered,
    });

    await expect(recovery.handleExpired("still-current")).resolves.toBe("rejected");
    expect(onRecovered).not.toHaveBeenCalled();
  });

  it("reports failure only when Supabase has no session at all", async () => {
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: null }),
      onRecovered: vi.fn(),
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("failed");
  });

  it("treats a session-read error as rejected, not as a lost session", async () => {
    const recovery = createBlogAuthRecovery({
      getSession: async () => {
        throw new Error("storage unavailable");
      },
      onRecovered: vi.fn(),
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("rejected");
  });

  it("allows a later check after the in-flight one settles", async () => {
    let calls = 0;
    const getSession = vi.fn(async () => {
      calls += 1;
      return { accessToken: calls === 1 ? "fresh" : null };
    });
    const recovery = createBlogAuthRecovery({ getSession, onRecovered: vi.fn() });

    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");
    await expect(recovery.handleExpired("fresh")).resolves.toBe("failed");
    expect(getSession).toHaveBeenCalledTimes(2);
  });
});
