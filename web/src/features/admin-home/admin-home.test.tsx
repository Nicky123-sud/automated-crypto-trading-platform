/** S2-26 (#492): the platform's home page: what is wrong comes first, and nothing unread looks fine. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ApiFailure, ApiResult, EveryHalt, PlatformActivityPage, Prices, SystemHealth } from "@/api/client";
import { createSecurityClient, type MachineAlerts, type OpenInvitation, type PlatformAccount, type PlatformUser } from "@/api/security";
import { OverviewPage } from "@/features/overview/OverviewPage";
import { ViewContext } from "@/features/shell/active-account";

import { AdminHome } from "./AdminHome";
import { firstStart, headline, homeCards, type HomeCard, latest, type Reads } from "./view";

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));

const T = "2026-12-29T10:00:00Z";
const ok = <V,>(data: V): ApiResult<V> => ({ ok: true, data });
const failed = (status: number): ApiFailure => ({ ok: false, status, code: "http_error" });

const halts = (platform: boolean | null, ...accounts: (boolean | null)[]): ApiResult<EveryHalt> =>
  ok({
    as_of: T,
    halts: [platform, ...accounts].map((halted, i) => ({
      scope: i === 0 ? "platform" : "account",
      account_id: i === 0 ? null : `account-${i}`,
      account_name: i === 0 ? null : `Account ${i}`,
      halted,
      level: null,
      reason: null,
      set_at: null,
    })),
  });
const health = (bot = "healthy"): ApiResult<SystemHealth> =>
  ok({
    checked_at: T,
    components: ["database", "bot"].map((name) => ({ name, state: name === "bot" ? bot : "healthy", reason: null })),
  } as SystemHealth);
const prices = ok({ as_of: T, prices: [{ symbol: "BTC/USDT", last: "1", stale: false, source: "simulated" }] } as unknown as Prices);
type Item = MachineAlerts["items"][number];
const alert = (change: Partial<Item> = {}): Item => ({
  kind: "disk_low",
  severity: "critical",
  opened_at: T,
  seen_at: T,
  times: 1,
  resolved_at: null,
  acknowledged_at: null,
  ...change,
});
const machine = (watching: MachineAlerts["watching"], ...items: Item[]) => ok<MachineAlerts>({ watching, last_round_at: null, items, as_of: T });
const accounts = (...states: string[]) => ok(states.map((status, i) => ({ id: `a${i}`, status }) as unknown as PlatformAccount));
const users = (...changes: Partial<PlatformUser>[]) => ok(changes.map((c) => ({ disabled: false, erased: false, ...c }) as PlatformUser));
const invitations = (n: number) => ok(Array.from({ length: n }, (_, i) => ({ id: `i${i}` }) as OpenInvitation));

const FINE: Reads = {
  halts: halts(false, false, false),
  health: health(),
  prices,
  machine: machine("running"),
  accounts: accounts("active", "active", "disabled"),
  users: users({}, {}, { disabled: true }, { disabled: true, erased: true }),
  invitations: invitations(1),
};
const by = (cards: HomeCard[], id: HomeCard["id"]): HomeCard => {
  const found = cards.find((c) => c.id === id);
  if (!found) throw new Error(`no card ${id}`);
  return found;
};
const markup = (reads: Reads, activity: Parameters<typeof latest>[0] = null) =>
  renderToStaticMarkup(
    <AdminHome cards={homeCards(reads)} activity={latest(activity)} firstStart={firstStart(reads)} marking={{ busy: null, onMark: () => undefined }} />,
  );

describe("the platform's home page", () => {
  it("counts from the reads, and says so when nothing is wrong", () => {
    const cards = homeCards(FINE);
    expect(headline(cards)).toEqual({ state: "good", text: "Nothing is wrong on the platform." });
    expect(by(cards, "halts").lines).toEqual(["The platform is not halted.", "No account is halted."]);
    expect(by(cards, "accounts").lines).toEqual(["2 active, 1 switched off."]);
    expect(by(cards, "users").lines).toEqual(["2 active, 1 disabled."]); // an erased user is not counted
    expect(by(cards, "invitations").lines).toEqual(["1 invitation waits for an answer."]);
  });

  it("puts a halt, a stopped service and an unread alert first, in words", () => {
    const reads = { ...FINE, halts: halts(true, true, false), health: health("unavailable"), machine: machine("running", alert()) };
    expect(homeCards(reads).slice(0, 3).map((c) => [c.id, c.state])).toEqual([
      ["halts", "problem"],
      ["services", "problem"],
      ["machine", "problem"],
    ]);
    const html = markup(reads);
    expect(html).toContain("Needs your attention: halts, services, backups, computer and email.");
    expect(html).toContain("The whole platform is halted: no account makes new trades.");
    expect(html).toContain("1 account is halted.");
    expect(html).toContain("Trading bot: unavailable");
    expect(html).toContain("The disk is almost full. Critical. Still true, not seen yet.");
    expect(html).toContain('aria-label="Mark as seen: The disk is almost full"');
    expect(html.match(/Needs attention/g)).toHaveLength(4); // the top line and three cards
  });

  it.each(["halts", "health", "prices", "machine", "accounts", "users", "invitations"] as const)(
    "keeps the other cards when %s cannot be read, and never shows a zero for it",
    (name) => {
      const cards = homeCards({ ...FINE, [name]: failed(503) });
      expect(cards).toHaveLength(6);
      const broken = cards.filter((c) => c.state === "unavailable" || c.state === "problem");
      expect(broken).toHaveLength(1);
      expect(cards[0]).toBe(broken[0]);
      expect(broken[0]?.lines.join(" ")).not.toMatch(/\d|none|no account/i);
      expect(headline(cards).state).not.toBe("good");
    },
  );

  it("has no card for what this role may not read", () => {
    const no = failed(403);
    const reads: Reads = { ...FINE, halts: no, machine: no, accounts: no, users: no, invitations: no };
    expect(homeCards(reads).map((c) => c.id)).toEqual(["services"]);
    expect(firstStart(reads)).toBe(false);
    expect(latest(no)).toBeNull();
  });

  it("does not call an unknown halt fine", () => {
    const { state, lines } = by(homeCards({ ...FINE, halts: halts(null, null, false) }), "halts");
    expect(state).toBe("problem");
    expect(lines).toEqual(["Whether the platform is halted is not known.", "Whether 1 account is halted is not known."]);
    expect(by(homeCards({ ...FINE, halts: ok({ as_of: T, halts: [] }) }), "halts").state).toBe("unavailable");
  });

  it("tells the owner that an email could not be sent", () => {
    const html = markup({ ...FINE, machine: machine("running", alert({ kind: "email_failed", severity: "warning" })) });
    expect(html).toContain("An email could not be sent. Still true, not seen yet.");
  });

  it("says when nobody watches the machine", () => {
    const stopped = by(homeCards({ ...FINE, machine: machine("not_running") }), "machine");
    expect([stopped.state, stopped.lines[0]]).toEqual(["problem", expect.stringContaining("Nobody is watching.")]);
    const never = by(homeCards({ ...FINE, machine: machine("no_account") }), "machine");
    expect([never.state, never.lines[0]]).toEqual(["unavailable", expect.stringContaining("Nobody checks them")]);
  });

  it("keeps an alert that was seen while it is still true, without the button", () => {
    const html = markup({ ...FINE, machine: machine("running", alert({ acknowledged_at: T })) });
    expect(html).toContain("Still true, seen.");
    expect(html).not.toContain("Mark as seen");
  });

  it("tells a new owner what to do instead of showing empty cards", () => {
    const alone = { ...FINE, users: users({}), invitations: invitations(0) };
    expect(homeCards(alone).map((c) => c.id)).not.toContain("users");
    const html = markup(alone);
    expect(html).toContain("You are the only user.");
    expect(html).toContain('href="/users"');
    expect(markup(FINE)).not.toContain("You are the only user.");
    expect(firstStart({ ...alone, invitations: failed(503) })).toBe(false); // not known is not "none"
  });

  it("shows the last ten events, and an unread list as unavailable", () => {
    const items = Array.from({ length: 12 }, (_, i) => ({
      reference: `r${i}`,
      at: T,
      by: "you",
      description: `Event ${i}`,
      details: {},
      severity: "info",
      type: "access",
      user_id: null,
    }));
    const html = markup(FINE, ok({ as_of: T, next_cursor: null, items } as unknown as PlatformActivityPage));
    expect(html).toContain("Event 9");
    expect(html).not.toContain("Event 10");
    expect(markup(FINE, failed(500))).toContain("UNAVAILABLE");
  });

  it("shows no money, whatever an answer carries", () => {
    const rich = ok([{ id: "a", status: "active", balance: "123.45", currency: "USDT" } as unknown as PlatformAccount]);
    expect(markup({ ...FINE, accounts: rich })).not.toMatch(/123\.45|USDT/);
  });

  it("is only the admin view's page at /", () => {
    const at = (view: "viewer" | "admin") => renderToStaticMarkup(<ViewContext value={view}><OverviewPage /></ViewContext>);
    expect(at("admin")).toContain("<h1>The platform</h1>");
    expect(at("admin")).not.toContain("Overview");
    expect(at("viewer")).toContain("Overview");
    expect(at("viewer")).not.toContain("The platform");
  });

  it("sends the mark for one kind with the CSRF token", async () => {
    const fetcher = vi.fn((input: RequestInfo | URL) =>
      Promise.resolve(Response.json(String(input).endsWith("/auth/csrf") ? { csrf: "token" } : { result: "acknowledged" })),
    );
    await createSecurityClient(fetcher).acknowledgeMachineAlert("disk_low");
    const [url, init] = fetcher.mock.calls.at(-1) as unknown as [string, RequestInit];
    expect(url).toContain("/api/v1/platform/machine-alerts/disk_low/acknowledge");
    expect(init.method).toBe("POST");
    expect(new Headers(init.headers).get("X-CSRF-Token")).toBe("token");
  });
});
