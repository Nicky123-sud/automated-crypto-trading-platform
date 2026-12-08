import type { ApiFailure } from "@/api/client";

export type Step = "password" | "totp";

/** A short, fixed message for a failed sign-in step. Never echoes input or server detail. */
export function messageFor(step: Step, failure: ApiFailure): string {
  if (failure.status === 0 || failure.status >= 500) {
    return "Service unavailable. Try again later.";
  }
  if (failure.status === 429) {
    return "Too many attempts. Wait a moment and try again.";
  }
  if (failure.status === 403 && failure.code === "csrf_failed") {
    return "Security check failed. Reload the page and try again.";
  }
  if (failure.status === 422) {
    return step === "totp" ? "Enter the six-digit code." : "Check the email and password.";
  }
  if (failure.status === 401) {
    if (step === "password") {
      return "Email or password is incorrect.";
    }
    return failure.code === "invalid_code" ? "That code is not valid." : "Sign-in expired. Start again.";
  }
  return "Sign-in failed. Try again.";
}

/** After a TOTP failure, should the form go back to the password step? */
export function restartAfter(failure: ApiFailure): boolean {
  return failure.status === 401 && failure.code !== "invalid_code";
}
