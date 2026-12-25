/**
 * Whether the user did anything since the last request (TD-32, A67).
 *
 * A session ends after 30 minutes in which the user did nothing. Pages refresh themselves every few
 * seconds, so those requests say `X-Background: 1` and the API does not count them as use. The first
 * request of a page counts: opening it was an action. Only the server decides when a session ends.
 */

const ACTIONS = ["pointerdown", "keydown", "wheel", "touchmove"] as const;

let active = true;
let listening = false;

function listen(): void {
  if (listening || typeof window === "undefined") return;
  listening = true;
  for (const name of ACTIONS) {
    window.addEventListener(
      name,
      () => {
        active = true;
      },
      { capture: true, passive: true },
    );
  }
}

/**
 * The header for the next request: none if the user acted since the last one. A change is always
 * the user's own (pages refresh themselves with reads only), so it never says background. Fetching
 * the token for a change does not reach the session, so it must not use up the action.
 */
export function activityHeaders(method = "GET", path = ""): Record<string, string> {
  listen();
  if (method !== "GET" || path === "/api/v1/auth/csrf") return {};
  const used = active;
  active = false;
  return used ? {} : { "X-Background": "1" };
}
