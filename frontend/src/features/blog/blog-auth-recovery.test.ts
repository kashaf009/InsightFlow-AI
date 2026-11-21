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

  it("forces one refresh when Supabase still holds the rejected token", async () => {
    const onRecovered = vi.fn();
    const refreshSession = vi.fn(async () => ({ accessToken: "fresh" }));
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "stale" }),
      refreshSession,
      onRecovered,
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");
    expect(refreshSession).toHaveBeenCalledTimes(1);
    expect(onRecovered).toHaveBeenCalledWith("fresh");
  });

  it("does not refresh when Supabase already has a newer token", async () => {
    const refreshSession = vi.fn(async () => ({ accessToken: "unused" }));
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "already-refreshed" }),
      refreshSession,
      onRecovered: vi.fn(),
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");
    expect(refreshSession).not.toHaveBeenCalled();
  });

  it("shares the forced refresh across concurrent 401s", async () => {
    const refresh = deferred<{ accessToken: string }>();
    const refreshSession = vi.fn(() => refresh.promise);
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "stale" }),
      refreshSession,
      onRecovered: vi.fn(),
    });

    const first = recovery.handleExpired("stale");
    const second = recovery.handleExpired("stale");
    refresh.resolve({ accessToken: "fresh" });

    await expect(Promise.all([first, second])).resolves.toEqual([
      "recovered",
      "recovered",
    ]);
    expect(refreshSession).toHaveBeenCalledTimes(1);
  });

  it("keeps the session when the forced refresh fails", async () => {
    const onRecovered = vi.fn();
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "stale" }),
      refreshSession: async () => {
        throw new Error("refresh token rejected");
      },
      onRecovered,
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("rejected");
    expect(onRecovered).not.toHaveBeenCalled();
  });

  it("reports failure when the refresh clears the Supabase session", async () => {
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "stale" }),
      refreshSession: async () => ({ accessToken: null }),
      onRecovered: vi.fn(),
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("failed");
  });

  it("stays rejected when the refresh returns the same token", async () => {
    const refreshSession = vi.fn(async () => ({ accessToken: "stale" }));
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "stale" }),
      refreshSession,
      onRecovered: vi.fn(),
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("rejected");
    expect(refreshSession).toHaveBeenCalledTimes(1);
  });

  it("stops refreshing when the backend rejects the refreshed token too", async () => {
    const refreshSession = vi.fn(async () => ({ accessToken: "fresh" }));
    const getSession = vi.fn(async () => ({ accessToken: "stale" }));
    const onRecovered = vi.fn();
    const recovery = createBlogAuthRecovery({ getSession, refreshSession, onRecovered });

    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");

    // The server rejected the fresh token as well. Without a cooldown each
    // 401 would mint another token and remount the workspace forever.
    getSession.mockResolvedValue({ accessToken: "fresh" });
    await expect(recovery.handleExpired("fresh")).resolves.toBe("rejected");
    expect(refreshSession).toHaveBeenCalledTimes(1);
    expect(onRecovered).toHaveBeenCalledTimes(1);
  });
});
