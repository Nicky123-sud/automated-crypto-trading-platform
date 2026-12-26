import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { type ActivityPage, type ApiResult, createClient, type CurrentSession, type Fetcher } from "@/api/client";

import { Activity } from "./Activity";
import { type Events, eventsView, filterOf, noScope, queryOf, scopeOf, TYPES, utc, withOlder } from "./view";

type Item = ActivityPage["items"][number];
const ITEM: Item = {
  reference: "41",
  at: "2026-12-25T10:05:07.123+00:00",
  type: "risk",
  severity: "critical",
  description: "Trading was stopped",
  by: "you",
  details: { level: "L2", trading_day: "2026-12-25" },
};
const page = (items: Item[], next_cursor: string | null = null): ApiResult<ActivityPage> => ({
  ok: true,
  data: { items, next_cursor, as_of: "2026-12-25T11:00:00+00:00" },
});
const text = (events: Events, account: string | null = "Main") =>
  renderToStaticMarkup(<Activity account={account} events={events} filter={{}} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ");

describe("the list", () => {
  it("shows time, severity, description, reference and details", () => {
    const shown = text(eventsView(page([ITEM]), false));
    for (const part of [
      "Events of Main only",
      "2026-12-25 10:05:07 UTC",
      "Trading was stopped",
      "Critical",
      "You",
      "41",
      "level: L2; trading day: 2026-12-25",
    ]) {
      expect(shown).toContain(part);
    }
    expect(shown).not.toContain("User ID");
  });
  it("names the user only in the platform owner's list", () => {
    const events = eventsView(page([{ ...ITEM, user_id: "u-7" } as Item]), false);
    expect(text(events, null)).toContain("User ID");
    expect(text(events, null)).toContain("u-7");
    expect(text(events, null)).toContain("not those of any account");
    expect(text(events)).not.toContain("u-7");
  });
  it.each([
    [401, "loading"],
    [403, "forbidden"],
    [404, "error"],
    [503, "error"],
  ])("a %i answer shows no event", (status, kind) => {
    const events = eventsView({ ok: false, status, code: "x" }, false);
    expect(events.state.kind).toBe(kind);
    expect(events.signin).toBe(status === 401);
  });
  it("an empty log and an empty filter say different things", () => {
    expect(text(eventsView(page([]), false))).toContain("Nothing is recorded yet.");
    expect(text(eventsView(page([]), true))).toContain("Nothing matches this filter.");
  });
  it("offers every type the API knows, and no other", () => {
    const source = readFileSync(
      fileURLToPath(new URL("../../../../api/src/tradeapi/audit/catalogue.py", import.meta.url)),
      "utf8",
    );
    const known = /^Category = Literal\[(.*)\]$/m.exec(source)?.[1];
    expect(known).toBe(TYPES.map((t) => `"${t.value}"`).join(", "));
  });
  it("an unreadable time is never guessed", () => expect(utc("soon")).toBe("unavailable"));
});

describe("whose events", () => {
  const session = (change: Partial<CurrentSession>): ApiResult<CurrentSession> => ({
    ok: true,
    data: {
      context: "viewer",
      active_account_id: "a-1",
      accounts: [{ account_id: "a-1", display_name: "Main", role: "account_viewer" }],
      ...change,
    } as CurrentSession,
  });
  it("the active account's in the account view, the platform's in the admin view", () => {
    expect(scopeOf(session({}))).toEqual({ id: "a-1", name: "Main" });
    expect(scopeOf(session({ context: "admin" }))).toBeNull(); // even with an active account
  });
  it("nothing is read without an account or a session", () => {
    const none = session({ active_account_id: null });
    expect(scopeOf(none)).toBeUndefined();
    expect(noScope(none).state.kind).toBe("forbidden");
    expect(noScope({ ok: false, status: 401, code: "x" }).signin).toBe(true);
    expect(noScope({ ok: false, status: 0, code: "x" }).state.kind).toBe("error");
  });
});

describe("older events", () => {
  const first = eventsView(page([ITEM], "next"), false);
  it("come after the ones shown", () => {
    const both = withOlder(first, eventsView(page([{ ...ITEM, reference: "40" }]), false));
    expect(both?.state.kind === "ready" && both.state.data.map((e) => e.reference)).toEqual(["41", "40"]);
    expect(both?.nextCursor).toBeNull();
  });
  it("a failed read keeps what is shown and its place", () => {
    expect(withOlder(first, eventsView({ ok: false, status: 503, code: "x" }, false))).toBeNull();
  });
});

describe("the filter", () => {
  it("covers whole days in UTC, the last one included", () => {
    expect(queryOf(filterOf({ type: "risk", from: "2026-12-30", to: "2026-12-31" }), "c")).toEqual({
      type: "risk",
      since: "2026-12-30T00:00:00Z",
      until: "2027-01-01T00:00:00.000Z",
      cursor: "c",
    });
  });
  it.each([{ type: "x" }, { from: "2026-02-30" }, { to: "yesterday" }, { type: ["risk", "system"] }, {}])(
    "leaves out %j",
    (params) => expect(filterOf(params)).toEqual({}),
  );
  it("reaches the right address", async () => {
    const fetcher = vi.fn<Fetcher>(() => Promise.resolve(Response.json({ items: [] })));
    await createClient(fetcher).activity("a-1", { type: "risk" });
    await createClient(fetcher).platformActivity();
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/accounts/a-1/activity?type=risk",
      "/api/v1/platform/activity?",
    ]);
  });
});
