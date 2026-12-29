/** S6-12 (#302): every alert in plain words, and an empty list that is never false comfort. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ApiResult } from "@/api/client";
import type { AlertCount, AlertHistory, AlertItem, AlertsAnswer, SignInNotices } from "@/api/reads";

import { Bell } from "./Bell";
import { type Marking, Notifications } from "./Notifications";
import { signInView } from "./sign-in";
import { SignInNotices as SignInPart } from "./SignInNotices";
import { alertsView, bellView, historyView } from "./view";

const AT = "2026-12-20T12:00:00+00:00";
const ALERT: AlertItem = {
  id: "a1", kind: "stop_missing", severity: "critical", detail: "btc_usdt", opened_at: "2026-12-20T11:00:00+00:00",
  seen_at: AT, times: 7, resolved_at: null, acknowledged_at: null, notices: 1, notified_at: "2026-12-20T11:00:01+00:00",
  source: "simulated",
};
const DOWN = { ok: false as const, status: 503, code: "unavailable" };
const ok = <T,>(data: T): ApiResult<T> => ({ ok: true, data });
const list = (items: AlertItem[], more: Partial<AlertsAnswer> = {}) =>
  ok<AlertsAnswer>({ watching: "running", last_round_at: AT, items, as_of: AT, ...more });
const past = (items: AlertItem[], next_cursor: string | null = null) => ok<AlertHistory>({ items, next_cursor, as_of: AT });
const count = (data: Partial<AlertCount>) => ok<AlertCount>({ watching: "running", unseen: 0, critical: 0, as_of: AT, ...data });
const own = (unseen: number, notices: SignInNotices["notices"] = []) => ok<SignInNotices>({ notices, unseen, as_of: AT });
const MARKING: Marking = { busy: null, onMark: () => undefined };

const words = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/\s+/g, " ");

function page(now: ApiResult<AlertsAnswer> | null, earlier: ApiResult<AlertHistory> = past([]), marking: Marking | null = MARKING) {
  const html = renderToStaticMarkup(
    <Notifications accountName="Main" now={alertsView(now)} earlier={historyView(earlier)} marking={marking} onMore={() => undefined} />,
  );
  return { html, text: words(html) };
}

describe("notifications", () => {
  it("shows an alert with its severity, its status and what it is about", () => {
    const { text } = page(list([ALERT]));
    for (const words of [
      "An open position has no protective stop", "SIMULATED", "BTC/USDT", "Critical", "Still true, not seen yet",
      "2026-12-20 11:00:00 UTC", "2026-12-20 12:00:00 UTC", "1 (last 2026-12-20 11:00:01 UTC)",
    ]) {
      expect(text).toContain(words);
    }
  });

  it.each<[string, Partial<AlertItem>, string]>([
    ["true and seen", { acknowledged_at: AT }, "Still true, seen"],
    ["over and not seen", { resolved_at: AT }, "Over, not seen yet"],
  ])("status: %s", (_name, item, status) => {
    expect(page(list([{ ...ALERT, ...item }])).text).toContain(status);
  });

  it.each<[AlertItem["kind"], string | null, string]>([
    ["halted", "platform_l3", "The whole platform, level L3"],
    ["halted", "account_l2", "This account, level L2"],
    ["bot_silent", "halted", "The system halted the account because of it"],
    ["bot_silent", "some_new_word", "some new word"],
    ["balance_unknown", null, "The practice balance is not known"],
    ["prices_stale", null, "Prices could not be read"],
    ["exchange_rules_changed", null, "Binance changed the order rules of a pair"],
    ["exchange_rules_changed", "bnb_usdt_tick_size", "BNB/USDT, the price step"],
    ["exchange_rules_changed", "btc_usdt_new_word", "btc usdt new word"],
    ["backup_failed", null, "The last backup failed or is late"],
    ["disk_low", null, "The disk is almost full"],
    ["memory_low", null, "The memory is almost full"],
    ["email_failed", null, "An email could not be sent"],
    ["a_new_kind" as AlertItem["kind"], null, "a new kind"],
  ])("%s with %s reads: %s", (kind, detail, words) => {
    expect(page(list([{ ...ALERT, kind, detail }])).text).toContain(words);
  });

  it("offers the mark only to the account owner, only once, and one at a time", () => {
    expect(page(list([ALERT])).html).toContain('aria-label="Mark as seen: An open position has no protective stop"');
    expect(page(list([ALERT]), past([]), null).html).not.toContain("<button");
    expect(page(list([{ ...ALERT, acknowledged_at: AT }])).html).not.toContain("<button");
    const both = page(list([ALERT, { ...ALERT, id: "a2" }]), past([]), { ...MARKING, busy: "a1" }).html;
    expect(both.match(/disabled=""/g)).toHaveLength(2);
    expect(both.match(/aria-busy="true"/g)).toHaveLength(1);
  });

  it("says that nothing is wrong only while the risk service is watching", () => {
    expect(page(list([])).text).toContain("Nothing is wrong, and nothing is waiting to be seen.");
    const unwatched = page(list([], { watching: "not_running", last_round_at: null }));
    expect(unwatched.text).not.toContain("Nothing is wrong");
    expect(unwatched.text).toContain("Nobody is watching the bot.");
    expect(unwatched.text).toContain("last check: unknown");
    expect(unwatched.html).toContain('role="alert"');
  });

  it("a failed read is unavailable, never an empty list", () => {
    const { text } = page(DOWN);
    expect(text).toContain("Notifications could not be read.");
    expect(text).not.toMatch(/Nothing is wrong|No earlier alerts/);
    expect(page(list([]), DOWN).text).toContain("Earlier notifications could not be read.");
  });

  it("shows the earlier alerts, with older ones to ask for", () => {
    const over = { ...ALERT, resolved_at: AT, acknowledged_at: AT };
    expect(page(list([]), past([over], "next")).text).toContain("Show older");
    expect(page(list([]), past([over])).text).not.toContain("Show older");
    expect(page(list([])).text).toContain("No earlier alerts are recorded for this account.");
  });
});

describe("bell", () => {
  it.each<[string, ApiResult<AlertCount> | null, string | null, string]>([
    ["nothing to see", count({}), null, "Notifications: none to see"],
    ["some", count({ unseen: 3, critical: 1 }), "3", "Notifications: 3 not seen, 1 critical"],
    ["very many", count({ unseen: 120 }), "99+", "Notifications: 120 not seen"],
    ["nobody watching", count({ watching: "not_running" }), "!", "Notifications: none to see; nobody is watching the bot"],
    ["the read failed", DOWN, "?", "Notifications: count unavailable"],
    ["not read yet", null, null, "Notifications: checking"],
  ])("%s", (_name, result, mark, name) => {
    expect(bellView(result, own(0))).toMatchObject({ mark, name });
  });

  it.each<[string, Parameters<typeof bellView>, string | null, string]>([
    ["both", [count({ unseen: 3, critical: 1 }), own(2)], "5", "Notifications: 3 not seen, 1 critical; 2 about your sign-in"],
    ["the sign-in alone", [count({}), own(1)], "1", "Notifications: 1 about your sign-in"],
    ["together very many", [count({ unseen: 60 }), own(40)], "99+", "Notifications: 60 not seen; 40 about your sign-in"],
    ["no account, one notice", ["none", own(1)], "1", "Notifications: 1 about your sign-in"],
    ["no account, nothing", ["none", own(0)], null, "Notifications: none to see"],
    ["no account, the read failed", ["none", DOWN], "?", "Notifications: sign-in notices unavailable"],
    ["the notices failed", [count({}), DOWN], "?", "Notifications: sign-in notices unavailable"],
    ["the notices failed beside a count", [count({ unseen: 2 }), DOWN], "2", "Notifications: 2 not seen; sign-in notices unavailable"],
    ["the count failed beside a notice", [DOWN, own(1)], "1", "Notifications: 1 about your sign-in; count unavailable"],
    ["both failed", [DOWN, DOWN], "?", "Notifications: count unavailable"],
    ["the notices not read yet", [count({}), null], null, "Notifications: checking"],
  ])("with sign-in notices: %s", (_name, answers, mark, name) => {
    expect(bellView(...answers)).toMatchObject({ mark, name });
  });

  it("is a link with its meaning in words", () => {
    const html = renderToStaticMarkup(<Bell view={bellView(count({ unseen: 1, critical: 1 }), own(0))} />);
    expect(html).toContain('href="/notifications"');
    expect(html).toContain('aria-label="Notifications: 1 not seen, 1 critical"');
    expect(html).toContain('aria-hidden="true">1</span>');
  });
});

describe("your sign-in", () => {
  const show = (result: Parameters<typeof signInView>[0]) => {
    const html = renderToStaticMarkup(<SignInPart view={signInView(result)} busy={false} onSeen={() => undefined} />);
    return { html, text: words(html).replace(/ ([,.])/g, "$1") };
  };
  type Kind = SignInNotices["notices"][number]["kind"];

  it.each<[Kind, string]>([
    ["password_changed", "Your password was changed"],
    ["password_reset", "Your password was set again with a one-time link"],
    ["key_added", "A security key was added"],
    ["key_removed", "A security key was removed"],
    ["keys_reset", "Your security keys were removed by the recovery command"],
    ["key_copied", "A security key may have been copied"],
    ["code_reused", "The code had been used already, or a newer one had"],
    ["a_new_kind" as Kind, "a new kind"],
  ])("%s reads: %s", (kind, words) => {
    const { text } = show(own(1, [{ kind, occurred_at: AT, seen: false }]));
    expect(text).toContain(words);
    expect(text).toContain("2026-12-20 12:00:00 UTC");
    expect(text).toContain("Not seen yet");
    expect(text).toContain(
      "If this was not you, end your other sessions, change your password and tell the person who invited you.",
    );
  });

  it("offers the mark while something is unseen, and keeps what was seen in the list", () => {
    const notice = { kind: "key_added" as const, occurred_at: AT };
    expect(show(own(1, [{ ...notice, seen: false }])).html).toContain("<button");
    const { html, text } = show(own(0, [{ ...notice, seen: true }]));
    expect(html).not.toContain("<button");
    expect(text).toContain("A security key was added");
  });

  it("sends back the time of the newest notice on screen, exactly as it came", () => {
    const newest = "2026-12-20T12:00:00.123456Z";
    const rows = [newest, AT].map((occurred_at) => ({ kind: "key_added" as const, occurred_at, seen: false }));
    expect(signInView(own(2, rows))).toMatchObject({ newest, unseen: true });
  });

  it("an empty list says so, and a failed read never does", () => {
    expect(show(own(0)).text).toContain("Nothing about your sign-in changed in the last 90 days.");
    expect(show(own(0)).text).not.toContain("If this was not you");
    expect(show(DOWN).text).not.toContain("Nothing about your sign-in");
    expect(show(DOWN).text).toContain("Your sign-in notices could not be read.");
  });
});
