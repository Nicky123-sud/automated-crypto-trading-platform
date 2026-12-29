/** S2-15j (#283): one shell with the owner's 13 items, and a top bar that never guesses. */
import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult, Bot, Prices } from "@/api/client";

import { ADMIN_NAV, entriesFor, HELP_NAV, isActive, NAV, pageTitle } from "./nav";
import { Shell, type ShellView } from "./Shell";
import { botNote, botStatus, priceFreshness } from "./top-bar";

const PAGES = fileURLToPath(new URL("../../app/(app)", import.meta.url));
const DOWN = { ok: false as const, status: 503, code: "unavailable" };

function sidebar(context: "viewer" | "admin", path = "/"): string {
  const view: ShellView = { kind: "ready", context, accounts: [], activeAccountId: null, switchError: null };
  const page = renderToStaticMarkup(<Shell view={view} onSwitch={() => undefined} path={path} />);
  return page.slice(page.indexOf("<aside"), page.indexOf("</aside>"));
}

describe("sidebar", () => {
  it("has the owner's 13 items in order, none of them planned", () => {
    expect(NAV.map((e) => e.label)).toEqual([
      "Overview", "Markets", "Strategies", "Research & backtests", "Orders", "Positions", "Performance",
      "Risk Management", "Capital Management", "Activity Logs", "Notifications", "System Health", "Settings",
    ]);
    expect(NAV.filter((e) => e.href === null)).toHaveLength(0);
    for (const context of ["viewer", "admin"] as const) {
      const html = sidebar(context);
      expect(html.match(/<li>/g)).toHaveLength(NAV.length + HELP_NAV.length + (context === "admin" ? ADMIN_NAV.length : 0));
      expect(html).not.toContain(", planned, unavailable");
    }
  });

  it("links only to pages that exist", () => {
    for (const { href } of [...NAV, ...HELP_NAV, ...ADMIN_NAV]) {
      if (href !== null) expect(existsSync(join(PAGES, href, "page.tsx")), href).toBe(true);
    }
  });

  it("links Orders in the account view only and backtests in the admin view only", () => {
    expect(sidebar("viewer")).toContain('href="/orders"');
    expect(sidebar("viewer")).not.toContain('href="/backtests"');
    expect(sidebar("admin")).toContain('href="/backtests"');
    expect(sidebar("admin")).not.toContain('href="/orders"');
    expect(entriesFor(NAV, "admin").find((e) => e.label === "Orders")?.otherView).toBe("Account view");
  });

  it("links Notifications in both views: a person's own sign-in notices belong to no account", () => {
    for (const context of ["viewer", "admin"] as const) expect(sidebar(context)).toContain('href="/notifications"');
  });

  it("lists Users in the admin view only", () => {
    expect(sidebar("admin")).toContain('href="/users"');
    expect(sidebar("viewer")).not.toContain("Users and invitations");
  });

  it("lists Accounts in the admin view only", () => {
    expect(sidebar("admin")).toContain('href="/accounts"');
    expect(sidebar("viewer")).not.toContain('href="/accounts"');
  });

  it("lists the practice balance in the admin view only", () => {
    expect(sidebar("admin")).toContain('href="/practice-balance"');
    expect(sidebar("viewer")).not.toContain("Practice balance");
  });

  it("marks the current page once, for a page below it too", () => {
    expect(sidebar("admin", "/backtests/run-1").match(/aria-current="page"/g)).toHaveLength(1);
    expect(isActive("/", "/orders")).toBe(false);
    expect(isActive("/orders", "/orders-old")).toBe(false);
    expect(pageTitle("/backtests/run-1")).toBe("Research & backtests");
    expect(pageTitle("/no-such-page")).toBe("Page not found");
    for (const { name } of readdirSync(PAGES, { withFileTypes: true }).filter((entry) => entry.isDirectory())) {
      expect(pageTitle(`/${name}`), name).not.toBe("Page not found");
    }
  });
});

describe("top bar", () => {
  const bot = (data: Partial<Bot>): ApiResult<Bot> => ({ ok: true, data: { mode: "practice", state: "running", ...data } as Bot });

  it.each<[string, ApiResult<Bot> | null, string]>([
    ["running in practice", bot({}), "RUNNING"],
    ["stopped", bot({ state: "stopped" }), "STOPPED"],
    ["paused", bot({ state: "paused" }), "WARNING"],
    ["state unknown", bot({ state: "unknown" }), "UNVERIFIED"],
    ["mode unverified", bot({ mode: "unverified" }), "UNVERIFIED"],
    ["not read yet", null, "UNVERIFIED"],
    ["the read failed", DOWN, "UNVERIFIED"],
  ])("bot: %s", (_name, result, status) => {
    expect(botStatus(result)).toBe(status);
  });

  it.each<[string, Partial<Bot>, string | null]>([
    ["a placeholder strategy", { state: "running", placeholder_strategy: true }, "not trading: no strategy is loaded"],
    ["an unknown strategy", { state: "running", placeholder_strategy: null }, "strategy unknown"],
    ["a strategy the answer leaves out", { state: "running" }, "strategy unknown"],
    ["a real strategy", { state: "running", placeholder_strategy: false }, null],
    ["a stopped bot", { state: "stopped", placeholder_strategy: true }, null],
  ])("RUNNING with %s", (_name, bot, note) => {
    expect(botNote({ ok: true, data: { mode: "practice", ...bot } as Bot })).toBe(note);
  });

  it("no note without a confirmed answer", () => {
    expect(botNote(null)).toBeNull();
    expect(botNote(DOWN)).toBeNull();
  });

  const price = (stale: boolean | null, exchange_ts: string | null, last: string | null = "1") =>
    ({ symbol: "BTC/USDT", source: last === null ? "unavailable" : "live", last, stale, exchange_ts }) as Prices["prices"][number];
  const prices = (...rows: Prices["prices"]): ApiResult<Prices> => ({ ok: true, data: { prices: rows } as Prices });
  const early = "2026-12-25T09:00:00+00:00";
  const late = "2026-12-25T09:00:07+00:00";

  it.each<[string, ApiResult<Prices> | null, string | null, string]>([
    ["all fresh: the oldest time", prices(price(false, late), price(false, early)), null, "Prices as of 09:00:00 UTC"],
    ["one stale", prices(price(false, late), price(true, early)), "STALE DATA", "Prices since 09:00:00 UTC"],
    ["freshness unknown", prices(price(null, late)), "STALE DATA", "Prices since 09:00:07 UTC"],
    ["no time", prices(price(false, null)), "STALE DATA", "Price time unknown"],
    ["one missing", prices(price(false, late), price(null, null, null)), null, "Prices: some UNAVAILABLE"],
    ["no price", prices(), null, "Prices: UNAVAILABLE"],
    ["the read failed", DOWN, null, "Prices: UNAVAILABLE"],
    ["not read yet", null, null, "Prices: checking…"],
  ])("prices: %s", (_name, result, status, text) => {
    expect(priceFreshness(result)).toEqual({ status, text });
  });
});

describe("before the session is known", () => {
  it.each<ShellView>([{ kind: "checking" }, { kind: "unavailable" }])("shows no page, menu or state", (view) => {
    const html = renderToStaticMarkup(
      <Shell view={view} onSwitch={() => undefined} status="STATUS" halt="HALT">PAGE</Shell>,
    );
    expect(html).not.toMatch(/STATUS|HALT|PAGE|<nav/);
    expect(html).toContain("Sign out");
  });
});
