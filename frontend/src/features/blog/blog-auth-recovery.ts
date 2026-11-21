export type BlogAuthRecoveryResult = "recovered" | "failed";

export type BlogAuthRecoverySession = { accessToken: string | null };

export type BlogAuthRecoveryOptions = {
  /** Return the session Supabase currently holds locally. */
  getSession: () => Promise<BlogAuthRecoverySession>;
  /** Force a refresh; return null when Supabase rejects the refresh token. */
  refreshSession: () => Promise<BlogAuthRecoverySession | null>;
  /** Called once per successful recovery so the caller can remount with a new token. */
  onRecovered: () => void;
  /** Total recoveries allowed per page mount; defaults to one. */
  maxRecoveries?: number;
};

export type BlogAuthRecovery = {
  handleExpired: (failedToken?: string | null) => Promise<BlogAuthRecoveryResult>;
  isRecovering: () => boolean;
};

/**
 * Coordinates recovery from blog API 401s.
 *
 * Several requests can 401 together when the access token goes stale. They must
 * share one recovery attempt: otherwise a second 401 signs the user out while
 * the first refresh is still in flight. Recovery is also bounded so a backend
 * that rejects every token cannot trap the page in a refresh/remount loop.
 */
export function createBlogAuthRecovery(
  options: BlogAuthRecoveryOptions,
): BlogAuthRecovery {
  const maxRecoveries = options.maxRecoveries ?? 1;
  const attempted = new Set<string>();
  let recoveries = 0;
  let inFlight: Promise<BlogAuthRecoveryResult> | null = null;

  const run = async (failedToken?: string | null): Promise<BlogAuthRecoveryResult> => {
    const token = failedToken ?? "";
    const key = token || "<unknown>";

    // Supabase may already have rotated the token; adopt it without refreshing.
    try {
      const current = await options.getSession();
      if (current.accessToken && current.accessToken !== token) {
        options.onRecovered();
        return "recovered";
      }
    } catch {
      // Fall through to an explicit refresh.
    }

    if (recoveries >= maxRecoveries || attempted.has(key)) return "failed";
    attempted.add(key);
    recoveries += 1;

    try {
      const refreshed = await options.refreshSession();
      if (refreshed?.accessToken) {
        options.onRecovered();
        return "recovered";
      }
    } catch {
      // A rejected refresh means the session is genuinely gone.
    }
    return "failed";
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
