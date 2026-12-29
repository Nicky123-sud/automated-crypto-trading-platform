/** S6-05 Part A (#87): what the page sends, and that it never claims a stop it cannot prove. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ApiFailure, ApiResult, CurrentSession, EveryHalt, Fetcher, Halt } from "@/api/client";
import { type Cleared, createSecurityClient, type SecurityKey, type Stopped } from "@/api/security";
import { Shell, type ShellView } from "@/features/shell/Shell";
import { pageTitle } from "@/features/shell/nav";

import { EmergencyStop, OutcomeText } from "./EmergencyStop";
import {
  cancelled,
  clearFailure,
  clearOutcome,
  clearRequest,
  type Scope,
  stopFailure,
  stopOutcome,
  stopRequest,
  type StopView,
  stopView,
} from "./view";

const ACCOUNT: Scope = { kind: "account", account: { id: "a-1", name: "Main" } };
const PLATFORM: Scope = { kind: "platform" };
const REPORT = "Price feed failed; compared by hand.\nNothing is open.";
const PROOF = { challenge_id: "c", credential: {}, confirmation: "STOP ACCOUNT" };

function session(change: Partial<CurrentSession> = {}): ApiResult<CurrentSession> {
  return {
    ok: true,
    data: {
      context: "viewer",
      active_account_id: "a-1",
      accounts: [
        { account_id: "a-1", display_name: "Main", role: "account_owner" },
        { account_id: "a-2", display_name: "Second", role: "account_viewer" },
      ],
      ...change,
    } as CurrentSession,
  };
}
function halt(account: boolean, platform = false): ApiResult<Halt> {
  const row = (halted: boolean) => ({ source: "live", halted, level: halted ? "L2" : null, reason: halted ? "test" : null, set_at: null });
  return { ok: true, data: { as_of: "x", account: row(account), platform: row(platform) } as Halt };
}
const KEY = { id: "k", label: "Key", revoked_at: null } as SecurityKey;
const KEYS: ApiResult<SecurityKey[]> = { ok: true, data: [KEY] };
const fail = (status: number, code: string): ApiFailure => ({ ok: false, status, code });
const DOWN = fail(0, "unavailable");
const words = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const page = (view: StopView) => renderToStaticMarkup(<EmergencyStop view={view} />);
const running = stopView(session(), halt(false), KEYS);
const halted = stopView(session(), halt(true), KEYS);
const inAdmin = (every: ApiResult<EveryHalt> | null) =>
  stopView(session({ context: "admin", active_account_id: null }), null, KEYS, every);
const OTHER = "0a1b2c3d-0000-4000-8000-000000000000";
/** The platform and another person's account; null: the row is missing. */
function every(platform: boolean | null, other: boolean | null, reason = "test"): ApiResult<EveryHalt> {
  const row = (halted: boolean | null) => ({ halted, level: halted ? "L2" : null, reason: halted ? reason : null, set_at: halted ? "2026-12-28T10:05:00+00:00" : null });
  return {
    ok: true,
    data: {
      as_of: "x",
      halts: [
        { scope: "platform", account_id: null, account_name: null, ...row(platform) },
        { scope: "account", account_id: OTHER, account_name: "Theirs", ...row(other) },
      ],
    },
  };
}
const unread = inAdmin(DOWN);
const THEIRS: Scope = { kind: "account", account: { id: OTHER, name: "Theirs" } };

describe("the page", () => {
  it("offers the owner a stop with a reason already written, and shows the halt state", () => {
    const html = page(running);
    expect(words(html)).toContain("Account: not halted");
    expect(html).toContain("Stop Main</button>");
    expect(html).toContain('value="Emergency stop from the dashboard"');
    expect(html).not.toContain("Clear this halt");
  });
  it("still offers the stop when the halt state cannot be read, and never calls that running", () => {
    const html = page(stopView(session(), DOWN, KEYS));
    expect(words(html)).toContain("Account: halt state unavailable");
    expect(words(html)).not.toContain("not halted");
    expect(html).toContain("Stop Main</button>");
  });
  it("offers nothing to a person who may only look", () => {
    const html = page(stopView(session({ active_account_id: "a-2" }), halt(false), KEYS));
    expect(words(html)).toContain("Only the owner of Second can stop it.");
    expect(html).not.toContain("<button");
  });
  it("shows every halt in the admin view, the halted ones first, and offers Clear for each", () => {
    const html = page(inAdmin(every(false, true)));
    const text = words(html);
    expect(text).toContain("Theirs (0a1b2c3d)");
    expect(text).toContain("HALTED level L2");
    expect(text).toContain("2026-12-28 10:05");
    expect(text.indexOf("Theirs (0a1b2c3d)")).toBeLessThan(text.indexOf("The platform"));
    expect(html).toContain('aria-label="Clear the halt of Theirs (0a1b2c3d)"');
    expect(html).not.toContain('aria-label="Clear the halt of The platform"'); // it is not halted
    expect(html).toContain(`<option value="${OTHER}">`);
    expect(html).not.toContain('<option value="platform">');
    expect(html).toContain("Stop every account</button>");
    expect(html).toContain('minLength="20"');
    expect(html).toContain('maxLength="4000"');
  });
  it("says so when nothing is halted, and never for a halt that is not known", () => {
    expect(words(page(inAdmin(every(false, false))))).toContain("Nothing is halted, so there is nothing to clear.");
    for (const view of [inAdmin(every(false, null)), inAdmin(every(null, false)), unread]) {
      expect(words(page(view))).not.toContain("Nothing is halted");
    }
    const html = page(inAdmin(every(false, null)));
    expect(words(html)).toContain("UNVERIFIED");
    expect(html).toContain('aria-label="Clear the halt of Theirs (0a1b2c3d)"');
  });
  it.each<[string, ApiResult<EveryHalt> | null]>([
    ["a failed read", DOWN],
    ["an empty list", { ok: true, data: { as_of: "x", halts: [] } }],
    ["an answer without a list", { ok: true, data: {} as EveryHalt }],
  ])("keeps the stop, and the clear of what it knows, when the halts are not known: %s", (_name, answer) => {
    const html = page(inAdmin(answer));
    expect(words(html)).toContain("The halt state could not be read");
    expect(words(html)).not.toContain("Not halted");
    expect(html).toContain("Stop every account</button>");
    expect(html).toContain('<option value="platform">');
    expect(html).toContain('<option value="a-1">');
  });
  it("shows a reason as text only", () => {
    const html = page(inAdmin(every(false, true, "<img src=x onerror=alert(1)>")));
    expect(html).toContain("&lt;img src=x");
    expect(html).not.toContain("<img");
  });
  it("warns before the emergency when there is no active key, and not when that is unknown", () => {
    const revoked = { ...KEY, revoked_at: "2026-12-25T10:05:00+00:00" } as SecurityKey;
    for (const keys of [[], [revoked]]) {
      expect(words(page(stopView(session(), halt(false), { ok: true, data: keys })))).toContain("no active security key");
    }
    expect(words(page(running))).not.toContain("no active security key");
    expect(words(page(stopView(session(), halt(false), DOWN)))).not.toContain("no active security key");
  });
  it.each<[string, ApiResult<CurrentSession>, string]>([
    ["signed out", fail(401, "not_authenticated"), "Your session has ended."],
    ["no answer", DOWN, "nothing can be stopped from this page now"],
    ["no account", session({ active_account_id: null }), "Select an account"],
  ])("offers no button: %s", (_name, result, text) => {
    const html = page(stopView(result, null, DOWN));
    expect(words(html)).toContain(text);
    expect(html).not.toContain("<button");
  });
});

describe("what is confirmed and sent", () => {
  it("binds the account and the reason, the platform's reason, and the whole report", () => {
    expect(stopRequest(ACCOUNT, "why")).toMatchObject({ action: "halt.stop.account", payload: { account_id: "a-1", reason: "why" } });
    expect(stopRequest(PLATFORM, "why")).toMatchObject({ action: "halt.stop.platform", payload: { reason: "why" } });
    const clear = clearRequest(ACCOUNT, REPORT);
    expect(clear).toMatchObject({ action: "halt.clear", payload: { account_id: "a-1", incident_report: REPORT } });
    expect(clear.summary.map((item) => item.value)).toEqual(["Main", "a-1", REPORT]);
    expect(clearRequest(PLATFORM, REPORT).payload).toEqual({ account_id: null, incident_report: REPORT });
  });
  it("uses the merged routes, always with the proof", async () => {
    const fetcher = vi.fn<Fetcher>(async (input) =>
      Response.json(input.endsWith("/csrf") ? { csrf: "t" } : { scope: "account" }),
    );
    const security = createSecurityClient(fetcher);
    await security.stopAccount({ account_id: "a-1", reason: "why" }, PROOF);
    await security.stopPlatform({ reason: "why" }, PROOF);
    await security.clearHalt({ account_id: null, incident_report: REPORT }, PROOF);
    const sent = fetcher.mock.calls.filter(([, init]) => init.method === "POST");
    expect(sent.map(([path]) => path)).toEqual(["/api/v1/halt/stop", "/api/v1/halt/platform/stop", "/api/v1/halt/clear"]);
    for (const [, init] of sent) expect(JSON.parse(String(init.body))).toMatchObject({ step_up: PROOF });
  });
});

describe("after a stop", () => {
  const answer: Stopped = { scope: "account", account_id: "a-1", level: "L2", result: "set" };
  const platform: Stopped = { scope: "platform", account_id: null, level: "L2", result: "set" };

  it("says stopped only from the API's answer", () => {
    expect(stopOutcome(ACCOUNT, answer, halted)).toMatchObject({ tone: "done", text: expect.stringContaining("Main is stopped.") });
    expect(stopOutcome(ACCOUNT, { ...answer, result: "unchanged" }, halted).text).toContain("was already stopped");
    expect(stopOutcome(PLATFORM, platform, unread)).toMatchObject({ tone: "done", text: expect.stringContaining("The platform is stopped.") });
  });
  it("does not say stopped when the state read afterwards disagrees, or the answer is for something else", () => {
    for (const [scope, got, after] of [
      [ACCOUNT, answer, running],
      [ACCOUNT, null, halted],
      [ACCOUNT, platform, halted],
      [ACCOUNT, { ...answer, account_id: "a-2" }, halted],
      [PLATFORM, answer, unread],
      [PLATFORM, platform, inAdmin(every(false, true))],
    ] as const) {
      expect(stopOutcome(scope, got, after)).toMatchObject({ tone: "failed", text: expect.stringContaining("NOT CONFIRMED") });
    }
  });
  it.each<[ApiFailure, string]>([
    [DOWN, "NOT CONFIRMED."],
    [fail(500, "internal_error"), "NOT CONFIRMED."],
    [fail(504, "unavailable"), "NOT CONFIRMED."],
    [fail(503, "audit_busy"), "NOT STOPPED."],
    [fail(503, "webauthn_unavailable"), "NOT STOPPED."],
    [fail(403, "forbidden"), "NOT STOPPED."],
    [fail(401, "not_authenticated"), "NOT STOPPED."],
    [fail(429, "rate_limited"), "NOT STOPPED."],
    [fail(422, "invalid_payload"), "NOT STOPPED."],
  ])("a stop that failed says so in capitals, as an alert: %o", (failure, start) => {
    for (const scope of [ACCOUNT, PLATFORM]) {
      const outcome = stopFailure(scope, failure);
      expect(outcome?.text.startsWith(start)).toBe(true);
      expect(renderToStaticMarkup(<OutcomeText outcome={outcome} />)).toContain('role="alert"');
    }
  });
  it("leaves a refused confirmation to the dialog, which asks again", () => {
    expect(stopFailure(ACCOUNT, fail(403, "step_up_failed"))).toBeNull();
    expect(clearFailure(fail(403, "step_up_failed"))).toBeNull();
  });
  it("says that a closed confirmation stopped nothing", () => {
    expect(cancelled("stop", ACCOUNT)).toMatchObject({ tone: "failed", text: expect.stringContaining("NOT STOPPED.") });
    expect(cancelled("clear", ACCOUNT).text).toContain("Nothing was cleared.");
  });
});

describe("after a clear", () => {
  const answer: Cleared = { scope: "account", account_id: "a-1", result: "cleared", reconciliation_run: "not available" };

  it("says what was cleared, and that no trade starts", () => {
    expect(clearOutcome(ACCOUNT, answer, unread)).toMatchObject({ tone: "done", text: expect.stringContaining("The halt of Main is cleared. This starts no trade") });
    expect(clearOutcome(ACCOUNT, answer, unread).text).toContain("A halt of the whole platform, if there is one, still blocks every entry.");
    expect(clearOutcome(ACCOUNT, { ...answer, result: "not_halted" }, unread).text).toContain("Nothing was changed.");
    expect(clearOutcome(PLATFORM, answer, unread)).toMatchObject({ tone: "failed", text: expect.stringContaining("NOT CONFIRMED.") });
    expect(clearOutcome(ACCOUNT, null, unread).tone).toBe("failed");
  });
  it("compares with the halts read after it, and says whether the platform is still halted", () => {
    const theirs: Cleared = { ...answer, account_id: OTHER };
    const say = (after: StopView) => clearOutcome(THEIRS, theirs, after);
    expect(say(inAdmin(every(true, false)))).toMatchObject({ tone: "done", text: expect.stringContaining("The whole platform is still halted") });
    expect(say(inAdmin(every(false, false))).text).toContain("The platform itself is not halted.");
    expect(say(inAdmin(every(null, false))).text).toContain("if there is one");
    expect(say(inAdmin(every(false, true)))).toMatchObject({ tone: "failed", text: expect.stringContaining("Theirs is halted now") });
    expect(clearRequest(THEIRS, REPORT).payload).toEqual({ account_id: OTHER, incident_report: REPORT });
  });
  it.each<[ApiFailure, string]>([
    [DOWN, "NOT CONFIRMED."],
    [fail(422, "invalid_payload"), "Nothing was cleared. The incident report needs 20 to 4000 characters."],
    [fail(403, "forbidden"), "Nothing was cleared."],
    [fail(503, "audit_busy"), "Nothing was cleared. The service was busy."],
  ])("a clear that failed says so: %o", (failure, start) => {
    expect(clearFailure(failure)?.text.startsWith(start)).toBe(true);
  });
});

describe("the way to the page", () => {
  const shell = (view: Partial<Extract<ShellView, { kind: "ready" }>>) =>
    renderToStaticMarkup(
      <Shell
        view={{
          kind: "ready",
          context: "viewer",
          accounts: [
            { account_id: "a-1", display_name: "Main", role: "account_owner" },
            { account_id: "a-2", display_name: "Second", role: "account_viewer" },
          ],
          activeAccountId: "a-1",
          switchError: null,
          ...view,
        }}
        onSwitch={() => undefined}
      />,
    );
  it("is in the top bar of every other page for whoever may stop something", () => {
    expect(shell({})).toContain('href="/emergency-stop"');
    expect(shell({ context: "admin", activeAccountId: null })).toContain('href="/emergency-stop"');
    expect(shell({ activeAccountId: "a-2" })).not.toContain('href="/emergency-stop"');
    expect(pageTitle("/emergency-stop")).toBe("Emergency stop");
  });
});
