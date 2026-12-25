import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { SecurityKey } from "@/api/security";

import { type KeysView, keysView, when } from "./keys";
import { AddKey, KeyList } from "./SecurityKeys";

const KEY: SecurityKey = {
  id: "id-1",
  label: "Desk key",
  created_at: "2026-12-25T10:05:00+00:00",
  last_used_at: null,
  revoked_at: null,
  revoked_reason: null,
  backup_eligible: false,
  backup_state: false,
  transports: ["usb"],
  aaguid: null,
};
const html = (view: KeysView) => renderToStaticMarkup(<KeyList view={view} onRevoke={() => undefined} />);
const plain = (markup: string) => markup.replace(/<[^>]*>/g, " ");
const ready = (...keys: SecurityKey[]) => keysView({ ok: true, data: keys });

describe("the list shows only what the API returned (A40)", () => {
  it.each<[string, KeysView]>([
    ["while checking", { kind: "checking" }],
    ["when the API fails", keysView({ ok: false, status: 503, code: "x" })],
    ["when the answer is not a list", keysView({ ok: true, data: {} as SecurityKey[] })],
    ["when there is no key", ready()],
  ])("no number and no key %s", (_name, view) => {
    const shown = plain(html(view));
    expect(shown.trim().length).toBeGreaterThan(0);
    expect(shown).not.toMatch(/\d/);
    expect(html(view)).not.toContain("<button");
  });

  it("an ended session goes to sign-in", () => {
    expect(keysView({ ok: false, status: 401, code: "not_signed_in" })).toEqual({ kind: "signin" });
  });

  it("shows times in UTC, never a guess", () => {
    expect(when("2026-12-25T23:30:00-02:00")).toBe("26 Dec 2026, 01:30 UTC");
    expect(when("nonsense")).toBe("unavailable");
    expect(plain(html(ready(KEY)))).toContain("never");
  });
});

describe("backup and revoke", () => {
  const spare = { ...KEY, id: "id-2", label: "Spare" };
  const old = { ...KEY, id: "id-3", label: "Lost", revoked_at: "2026-12-25T11:00:00+00:00" };

  it("one active key: warns about the missing backup and offers no revoke", () => {
    const shown = html(ready(KEY, old));
    expect(shown).toContain("no backup key");
    expect(shown).not.toContain("<button");
  });

  it("two active keys: no warning, and a revoke for each active key only", () => {
    const shown = html(ready(KEY, spare, old));
    expect(shown).not.toContain("no backup key");
    expect(shown.match(/<button/g)).toHaveLength(2);
    expect(shown).not.toContain("Revoke Lost");
  });
});

describe("adding a key", () => {
  it("says that a further key needs an active one", () => {
    const markup = (first: boolean) => renderToStaticMarkup(<AddKey step="form" first={first} error={null} />);
    expect(markup(false)).toContain("one of your active keys");
    expect(markup(true)).not.toContain("one of your active keys");
  });
});
