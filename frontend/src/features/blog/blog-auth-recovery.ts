export type BlogAuthRecoveryResult = "recovered" | "rejected" | "failed";

export type BlogAuthRecoverySession = { accessToken: string | null };

export type BlogAuthRecoveryOptions = {
  /**
   * Return the session Supabase currently holds. `getSession()` refreshes an
   * expired access token itself, using Supabase's own single-flight refresh and
   * rotating-refresh-token handling. Do not force a second refresh here: a
   * manual refresh can race the auto-refresh and invalidate the rotating
   * refresh token, which signs the user out of every tab.
   */
  getSession: () => Promise<BlogAuthRecoverySession>;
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
 * - `recovered`: Supabase now holds a different access token; the caller should
 *   retry with it. A successful refresh is never followed by a sign-out.
 * - `rejected`: the session exists but the server rejected its current token.
 *   This is a backend/configuration problem, not an expired session, so the
 *   user must stay signed in and see a recoverable error.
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

  const run = async (failedToken?: string | null): Promise<BlogAuthRecoveryResult> => {
    let current: BlogAuthRecoverySession;
    try {
      current = await options.getSession();
    } catch {
      // A storage/transport error is not proof that the session is gone.
      return "rejected";
    }

    if (!current.accessToken) return "failed";
    if (current.accessToken !== (failedToken ?? "")) {
      options.onRecovered(current.accessToken);
      return "recovered";
    }
    // Supabase considers this token current, so the server rejected a token it
    // should accept. Never destroy a live session for that.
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
