export type BlogAuthRecoveryResult = "recovered" | "rejected" | "failed";

export type BlogAuthRecoverySession = { accessToken: string | null };

/**
 * A second forced refresh inside this window means the backend is rejecting
 * every token we produce. Retrying would keep minting a new token and remounting
 * the workspace, so stop and show the recoverable error instead.
 */
const REFRESH_COOLDOWN_MS = 60_000;

export type BlogAuthRecoveryOptions = {
  /**
   * Return the session Supabase currently holds. This may still be the token
   * the server rejected, because Supabase's auto-refresh is timer-driven and
   * `getSession()` itself does not refresh on demand.
   */
  getSession: () => Promise<BlogAuthRecoverySession>;
  /**
   * Force exactly one explicit refresh through the shared Supabase client.
   * `getSession()` only exposes the cached token, so it can keep returning the
   * very token the server just rejected (expired, or signed by a rotated key).
   * This is called only after `getSession()` confirms that state, and at most
   * once per 401 batch, so it cannot loop or run concurrently with itself.
   */
  refreshSession?: () => Promise<BlogAuthRecoverySession>;
  /** Called with the fresh token so the caller can remount with it directly. */
  onRecovered: (accessToken: string) => void;
};

export type BlogAuthRecovery = {
  handleExpired: (failedToken?: string | null) => Promise<BlogAuthRecoveryResult>;
  isRecovering: () => boolean;
};

/**
 * Classifies a 401 from a blog endpoint.
 *
 * - `recovered`: a usable new token was found; the caller retries with it.
 *   A successful refresh is never followed by a sign-out.
 * - `rejected`: the session exists but the server keeps rejecting its token.
 *   This is not proof the user signed out, so the error stays recoverable.
 * - `failed`: Supabase holds no session at all. Only then may the caller clear
 *   auth state and return to the login screen.
 *
 * Concurrent 401s share one in-flight check so they cannot produce conflicting
 * outcomes (for example, one recovering while another signs out).
 */
export function createBlogAuthRecovery(
  options: BlogAuthRecoveryOptions,
): BlogAuthRecovery {
  let inFlight: Promise<BlogAuthRecoveryResult> | null = null;
  let lastForcedRefreshAt = 0;

  const run = async (failedToken?: string | null): Promise<BlogAuthRecoveryResult> => {
    let current: BlogAuthRecoverySession;
    try {
      current = await options.getSession();
    } catch {
      // A storage/transport error is not proof that the session is gone.
      return "rejected";
    }

    if (!current.accessToken) return "failed";

    // Supabase already moved on (its auto-refresh timer or another tab).
    if (current.accessToken !== (failedToken ?? "")) {
      options.onRecovered(current.accessToken);
      return "recovered";
    }

    /**
     * The server rejected the exact token Supabase still reports as current.
     * `getSession()` does not refresh on demand, so this is the one case where
     * an explicit refresh is required: an expired access token, or a token
     * signed by a key the backend no longer has. The shared client serializes
     * refresh with its own auto-refresh, and the rotating refresh token is
     * handled by Supabase, so one forced refresh is safe here.
     */
    if (
      options.refreshSession &&
      Date.now() - lastForcedRefreshAt >= REFRESH_COOLDOWN_MS
    ) {
      lastForcedRefreshAt = Date.now();
      try {
        const refreshed = await options.refreshSession();
        if (!refreshed.accessToken) {
          // Supabase cleared the session while refreshing.
          return "failed";
        }
        if (refreshed.accessToken !== current.accessToken) {
          options.onRecovered(refreshed.accessToken);
          return "recovered";
        }
      } catch {
        // A failed refresh must never destroy a live session.
        return "rejected";
      }
    }

    // Still the same token: keep the user signed in with a retryable error.
    return "rejected";
  };

  return {
    handleExpired(failedToken) {
      if (inFlight) return inFlight;
      inFlight = run(failedToken).finally(() => {
        inFlight = null;
      });
      return inFlight;
    },
    isRecovering: () => inFlight !== null,
  };
}
