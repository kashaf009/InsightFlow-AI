type AuthErrorLike = {
  code?: string | null;
  message?: string | null;
  status?: number | null;
};

function errorText(error: unknown): string {
  if (!error || typeof error !== "object") return "";
  const candidate = error as AuthErrorLike;
  return `${candidate.code ?? ""} ${candidate.message ?? ""}`.toLowerCase();
}

export function isEmailNotConfirmedError(error: unknown): boolean {
  const text = errorText(error);
  return text.includes("email not confirmed") || text.includes("email_not_confirmed");
}

export function isDuplicateEmailError(error: unknown): boolean {
  const text = errorText(error);
  return (
    text.includes("already registered") ||
    text.includes("already exists") ||
    text.includes("user_already_exists")
  );
}

export function authErrorMessage(
  error: unknown,
  action: "signin" | "signup" | "resend" | "reset",
) {
  if (isEmailNotConfirmedError(error)) {
    return "Confirm your email using the link we sent, then try again.";
  }

  if (isDuplicateEmailError(error)) {
    return "An account with this email already exists. Try signing in instead.";
  }

  const text = errorText(error);
  if (text.includes("password") && (text.includes("weak") || text.includes("short"))) {
    return "Choose a stronger password that meets the requirements.";
  }

  if (
    action === "signin" &&
    (text.includes("invalid login") || text.includes("invalid_credentials"))
  ) {
    return "The email or password you entered is incorrect. Please check and try again.";
  }

  if (action === "resend") {
    return "We could not resend the confirmation email. Try again shortly.";
  }

  if (action === "reset") {
    return "We could not send the reset link. Try again shortly.";
  }

  if (text.includes("network") || text.includes("fetch") || text.includes("timeout")) {
    return "Authentication is temporarily unavailable. Try again shortly.";
  }

  return action === "signin"
    ? "Authentication is temporarily unavailable. Try again shortly."
    : "We could not complete account creation. Check your details and try again.";
}
