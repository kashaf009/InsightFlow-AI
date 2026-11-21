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
  it("shares one refresh across concurrent 401s", async () => {
    const refresh = deferred<{ accessToken: string } | null>();
    const onRecovered = vi.fn();
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "stale" }),
      refreshSession: () => refresh.promise,
      onRecovered,
    });

    const first = recovery.handleExpired("stale");
    const second = recovery.handleExpired("stale");
    const third = recovery.handleExpired("stale");
    expect(recovery.isRecovering()).toBe(true);

    refresh.resolve({ accessToken: "fresh" });

    await expect(Promise.all([first, second, third])).resolves.toEqual([
      "recovered",
      "recovered",
      "recovered",
    ]);
    expect(onRecovered).toHaveBeenCalledTimes(1);
    expect(recovery.isRecovering()).toBe(false);
  });

  it("adopts a token Supabase already refreshed without a second refresh", async () => {
    const refreshSession = vi.fn(async () => ({ accessToken: "fresh" }));
    const onRecovered = vi.fn();
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "fresh" }),
      refreshSession,
      onRecovered,
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");
    // A late 401 from an old request is also stale, not a lost session.
    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");

    expect(refreshSession).not.toHaveBeenCalled();
    expect(onRecovered).toHaveBeenCalledTimes(2);
  });

  it("refreshes only once per failed token", async () => {
    const refreshSession = vi.fn(async () => null);
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: "stale" }),
      refreshSession,
      onRecovered: vi.fn(),
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("failed");
    await expect(recovery.handleExpired("stale")).resolves.toBe("failed");

    expect(refreshSession).toHaveBeenCalledTimes(1);
  });

  it("bounds recoveries so a backend that rejects every token cannot loop", async () => {
    const refreshSession = vi.fn(async () => ({ accessToken: "fresh" }));
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: null }),
      refreshSession,
      onRecovered: vi.fn(),
      maxRecoveries: 1,
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");
    await expect(recovery.handleExpired("another")).resolves.toBe("failed");

    expect(refreshSession).toHaveBeenCalledTimes(1);
  });

  it("treats a thrown refresh as a failed recovery", async () => {
    const recovery = createBlogAuthRecovery({
      getSession: async () => ({ accessToken: null }),
      refreshSession: async () => {
        throw new Error("refresh rejected");
      },
      onRecovered: vi.fn(),
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("failed");
  });

  it("still attempts a refresh when getSession throws", async () => {
    const refreshSession = vi.fn(async () => ({ accessToken: "fresh" }));
    const recovery = createBlogAuthRecovery({
      getSession: async () => {
        throw new Error("storage unavailable");
      },
      refreshSession,
      onRecovered: vi.fn(),
    });

    await expect(recovery.handleExpired("stale")).resolves.toBe("recovered");
    expect(refreshSession).toHaveBeenCalledTimes(1);
  });
});
