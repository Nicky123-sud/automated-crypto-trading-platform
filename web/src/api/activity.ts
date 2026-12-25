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

/** The header for the next request: none if the user acted since the last one. */
export function activityHeaders(): Record<string, string> {
  listen();
  const used = active;
  active = false;
  return used ? {} : { "X-Background": "1" };
}
