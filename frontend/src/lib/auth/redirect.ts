export const DEFAULT_AUTH_REDIRECT = "/projects";

export function safeNext(
  value: string | null | undefined,
  fallback = DEFAULT_AUTH_REDIRECT,
): string {
  if (!value) return fallback;

  try {
    const decoded = decodeURIComponent(value);
    if (
      decoded.startsWith("/") &&
      !decoded.startsWith("//") &&
      !decoded.includes("\\") &&
      !decoded.includes("\n") &&
      !decoded.includes("\r")
    ) {
      return decoded;
    }
  } catch {
    // Use the protected default for malformed encoded values.
  }

  return fallback;
}

export function authCallbackUrl(next: string): string {
  const path = `/auth/callback?next=${encodeURIComponent(safeNext(next))}`;
  if (typeof window === "undefined") return path;
  return new URL(path, window.location.origin).toString();
}
