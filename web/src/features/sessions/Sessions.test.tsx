import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { OwnSession, OwnSessions } from "@/api/security";

import { type SessionsView, sessionsView } from "./sessions";
import { SessionList } from "./Sessions";

const SESSION: OwnSession = {
  id: "11111111-1111-4111-8111-111111111111",
  context: "viewer",
  created_at: "2026-12-25T10:05:00Z",
  last_seen_at: "2026-12-25T10:20:00Z",
  expires_at: "2026-12-25T22:05:00Z",
  browser: "chrome",
  system: "windows",
  current: true,
};
const ready = (...sessions: OwnSession[]) =>
  sessionsView({ ok: true, data: { sessions, idle_minutes: 30, as_of: "2026-12-25T10:21:00Z" } });
const plain = (view: SessionsView) =>
  renderToStaticMarkup(<SessionList view={view} />).replace(/<[^>]*>/g, " ");

describe("the session list shows only what the API returned (A40)", () => {
  it.each<[string, SessionsView]>([
    ["while checking", { kind: "checking" }],
    ["when the API fails", sessionsView({ ok: false, status: 503, code: "x" })],
    ["when the answer has no list", sessionsView({ ok: true, data: {} as OwnSessions })],
  ])("no number and no button %s", (_name, view) => {
    expect(plain(view).trim().length).toBeGreaterThan(0);
    expect(plain(view)).not.toMatch(/\d/);
    expect(renderToStaticMarkup(<SessionList view={view} />)).not.toContain("<button");
  });

  it("an ended session goes to sign-in", () => {
    expect(sessionsView({ ok: false, status: 401, code: "unauthorized" })).toEqual({ kind: "signin" });
  });

  it("marks this browser, and names the others with their times in UTC", () => {
    const other = { ...SESSION, id: "2", browser: "safari", system: "ios", current: false } as const;
    const shown = plain(ready(SESSION, { ...other, context: "admin" }));
    for (const part of [
      "Chrome on Windows (this browser)",
      "Sign out here",
      "End Safari on iPhone or iPad",
      "Admin view",
      "25 Dec 2026, 10:20 UTC",
      "25 Dec 2026, 22:05 UTC",
      "after 30 minutes",
    ]) {
      expect(shown).toContain(part);
    }
    expect(shown).not.toContain(SESSION.id);
  });
});
