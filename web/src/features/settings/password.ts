/** The change-password form's messages (TD-31). Never echoes input or server detail. */

import type { ApiFailure } from "@/api/client";

/** A82: the API says this only when everything else was right, so nothing else needs checking. */
export const LEAKED = "This password is on a public list of leaked passwords. Choose another one.";

/** Mistakes the page can see before anything is sent; null when there is none. */
export function mistake(current: string, next: string, repeat: string): string | null {
  if (next !== repeat) return "The two new passwords are not the same.";
  if (next === current) return "Choose a new password that is different from the current one.";
  return null;
}

export function refusal(failure: ApiFailure): string {
  const known: Record<string, string> = {
    password_change_refused:
      "The current password or the code is not right. Nothing was changed. Wait for a new code and try again.",
    password_unchanged: "Choose a new password that is different from the current one.",
    password_leaked: LEAKED,
    validation_error: "The new password needs at least 12 characters, and the code has 6 numbers.",
    csrf_failed: "Security check failed. Reload the page and try again.",
  };
  const text = known[failure.code];
  if (text) return text;
  if (failure.status === 401) return "Your session has ended. Sign in again.";
  if (failure.status === 429) return "Too many attempts. Wait a while and try again.";
  // The change may have been made before its answer was lost.
  return "No clear answer arrived. Try the new password first the next time you sign in.";
}

export function done(ended: number): string {
  if (ended === 0) return "Your password is changed.";
  return `Your password is changed. ${ended} other ${ended === 1 ? "session was" : "sessions were"} signed out.`;
}
