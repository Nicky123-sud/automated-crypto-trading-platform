/** S2-13b (#110): invitations, acceptance and the users list. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ApiFailure, CurrentSession } from "@/api/client";
import { createSecurityClient, type Invitation, type PlatformUser } from "@/api/security";

import { type AcceptStep, AcceptView } from "./Accept";
import { InvitationList, InviteForm, PrivateLink, UserList } from "./Users";
import {
  acceptMessage,
  actionRefusal,
  erasedText,
  eraseRequest,
  gate,
  invitationsView,
  inviteRequest,
  oneTimeLink,
  authenticatorLink,
  authenticatorRequest,
  resetLink,
  resetRequest,
  setupKey,
  statusRequest,
  tokenFrom,
  type UserRow,
  type UsersView,
  usersView,
  withdrawnText,
  withdrawRefusal,
  withdrawRequest,
} from "./view";

const TOKEN = "t".repeat(43);
const user = (change: Partial<PlatformUser> = {}): PlatformUser => ({
  id: "11111111-2222-3333-4444-555555555555",
  email: "person@example.invalid",
  platform_role: "none",
  disabled: false,
  erased: false,
  created_at: "2026-12-25T10:05:00Z",
  ...change,
});
const rowOf = (change: Partial<PlatformUser> = {}): UserRow => {
  const view = usersView({ ok: true, data: [user(change)] });
  if (view.kind !== "ready" || !view.rows[0]) throw new Error("no row");
  return view.rows[0];
};
const failure = (status: number, code = "http_error"): ApiFailure => ({ ok: false, status, code });
const text = (node: React.ReactElement): string =>
  renderToStaticMarkup(node).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
const buttons = (view: UsersView): string[] =>
  [...renderToStaticMarkup(<UserList view={view} />).matchAll(/<button[^>]*aria-label="([^"]+)"/g)].map((m) => m[1] ?? "");

describe("the users list", () => {
  it("offers disable and erase for a user, enable for a disabled one", () => {
    expect(buttons({ kind: "ready", rows: [rowOf()] })).toEqual([
      "Disable person@example.invalid",
      "Reset password of person@example.invalid",
      "New authenticator for person@example.invalid",
      "Erase person@example.invalid",
    ]);
    expect(buttons({ kind: "ready", rows: [rowOf({ disabled: true })] })).toEqual([
      "Enable person@example.invalid", // no reset link: the API refuses it for a disabled user
      "Erase person@example.invalid",
    ]);
  });

  it("offers nothing for a platform owner or an erased user", () => {
    expect(buttons({ kind: "ready", rows: [rowOf({ platform_role: "owner" }), rowOf({ email: null, erased: true })] })).toEqual([]);
    expect(rowOf({ email: null, erased: true })).toMatchObject({ name: "Erased user 11111111", state: "Erased" });
  });

  it("asks only in the admin view, and shows no action to anyone the API refuses", () => {
    const session = (context: "viewer" | "admin") =>
      gate({ ok: true, data: { context, accounts: [], active_account_id: null } as unknown as CurrentSession });
    expect(session("viewer")).toEqual({ kind: "account_view" });
    expect(session("admin")).toBeNull();
    expect(gate(failure(401))).toEqual({ kind: "signin" });
    expect(usersView(failure(403))).toEqual({ kind: "not_owner" });
    expect(usersView(failure(503))).toEqual({ kind: "unavailable" });
    for (const kind of ["checking", "signin", "account_view", "not_owner", "unavailable"] as const) {
      expect(renderToStaticMarkup(<UserList view={{ kind }} />)).not.toContain("<button");
    }
  });

  it("shows no number when the API answers nothing", () => {
    for (const view of [usersView(failure(0)), usersView({ ok: true, data: [] }), usersView(failure(403))]) {
      expect(text(<UserList view={view} />)).not.toMatch(/\d/);
    }
  });
});

describe("what each action binds", () => {
  it("binds exactly the payload the API expects", () => {
    expect(inviteRequest("a@example.invalid", "Mine").payload).toEqual({
      email: "a@example.invalid",
      account_display_name: "Mine",
    });
    expect(statusRequest(rowOf(), true)).toMatchObject({
      action: "platform.user.disable",
      payload: { user_id: rowOf().id, disabled: true },
    });
    expect(statusRequest(rowOf({ disabled: true }), false)).toMatchObject({
      action: "platform.user.enable",
      payload: { disabled: false },
    });
    expect(eraseRequest(rowOf())).toMatchObject({ action: "user.erase", payload: { user_id: rowOf().id } });
  });

  it("says what to check before a new-authenticator link is made, and shows it with its own words (TD-70)", () => {
    const request = authenticatorRequest(rowOf());
    expect(request).toMatchObject({ action: "platform.user.totp_reset", payload: { user_id: rowOf().id } });
    const steps = request.summary.map(({ name }) => name);
    expect(steps.indexOf("Check first")).toBeLessThan(steps.indexOf("What happens"));
    const made = (reset_path: string) => ({ user_id: "u", token: TOKEN, reset_path, expires_at: "2026-12-26T10:05:00Z" });
    const link = authenticatorLink("https://site.invalid", "a@example.invalid", made(`/reset#authenticator=${TOKEN}`));
    expect(link?.url).toBe(`https://site.invalid/reset#authenticator=${TOKEN}`);
    if (!link) return;
    expect(renderToStaticMarkup(<PrivateLink link={link} />)).toContain("their password and, if they have one, their security key");
    expect(authenticatorLink("https://site.invalid", "a", made(`/reset#token=${TOKEN}`))).toBeNull();
    expect(resetLink("https://site.invalid", "a", made(`/reset#authenticator=${TOKEN}`))).toBeNull();
  });

  it("binds a password-reset link to one user, and shows it with its own words (TD-54)", () => {
    expect(resetRequest(rowOf())).toMatchObject({
      action: "platform.user.password_reset",
      payload: { user_id: rowOf().id },
    });
    const made = (reset_path: string) => ({ user_id: "u", token: TOKEN, reset_path, expires_at: "2026-12-26T10:05:00Z" });
    const link = resetLink("https://site.invalid", "a@example.invalid", made(`/reset#token=${TOKEN}`));
    expect(link?.url).toBe(`https://site.invalid/reset#token=${TOKEN}`);
    if (link) expect(text(<PrivateLink link={link} />)).toContain("They also need their authenticator code.");
    for (const path of [`/invite#token=${TOKEN}`, "//evil.invalid/#token=x", "/reset#token=short"]) {
      expect(resetLink("https://site.invalid", "a", made(path)), path).toBeNull();
    }
  });

  it("says before an erasure what is destroyed, what is kept, and that the periods are not decided (A48)", () => {
    const words = eraseRequest(rowOf()).summary.map((s) => s.value).join(" ");
    expect(words).toContain("cannot be undone");
    expect(words).toContain("not stopped by this");
    expect(words).toContain("Financial records and records the law requires are kept");
    expect(words).toContain("pending legal review");
  });

  it("shows the reference of an erasure, because nothing else leads back to it", () => {
    expect(erasedText({ status: "erased", erasure_ref: "ref-1", erased_at: "" })).toContain("ref-1");
    expect(erasedText(null)).toBe("The user's personal data is erased.");
  });

  it("explains the refusals of the action itself, and leaves the rest to the dialog", () => {
    for (const code of ["cannot_change_self", "cannot_change_owner", "cannot_reset_owner", "other_link_just_used", "user_not_active", "last_owner", "not_found", "invalid_payload"]) {
      expect(actionRefusal(failure(409, code)), code).not.toBeNull();
    }
    for (const code of ["step_up_failed", "step_up_required", "confirmation_required"]) {
      expect(actionRefusal(failure(403, code)), code).toBeNull();
    }
  });

  it("sends an erasure with its own idempotency key and the proof", async () => {
    const fetcher = vi.fn((url: string, init: RequestInit) => {
      void init;
      return Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "c" } : { status: "erased" }));
    });
    const proof = { challenge_id: "c", credential: {}, confirmation: "ERASE USER" };
    await createSecurityClient(fetcher).eraseUser("u/1", { user_id: "u/1" }, "key-1", proof);
    const [url, init] = fetcher.mock.calls[1] ?? [];
    expect(url).toBe("/api/v1/admin/users/u%2F1/erase");
    expect(init?.headers).toMatchObject({ "Idempotency-Key": "key-1", "X-CSRF-Token": "c" });
    expect(JSON.parse(String(init?.body))).toEqual({ payload: { user_id: "u/1" }, step_up: proof });
  });
});

describe("the invitation link", () => {
  const invitation = (accept_path: string): Invitation => ({
    invitation_id: "i",
    token: TOKEN,
    accept_path,
    expires_at: "2026-12-28T10:05:00Z",
  });

  it("is built for this site only, and says when it ends", () => {
    const link = oneTimeLink("https://site.invalid", "a@example.invalid", invitation(`/invite#token=${TOKEN}`));
    expect(link).toEqual({
      kind: "invitation",
      email: "a@example.invalid",
      url: `https://site.invalid/invite#token=${TOKEN}`,
      expires: "28 Dec 2026, 10:05 UTC",
    });
    if (link) expect(text(<PrivateLink link={link} />)).toContain("shown only now");
    for (const path of ["//evil.invalid/#token=x", "/invite?token=abc", "/invite#token=short", ""]) {
      expect(oneTimeLink("https://site.invalid", "a", invitation(path)), path).toBeNull();
    }
  });

  it("has a form that asks for the email and the account's name only", () => {
    const names = [...renderToStaticMarkup(<InviteForm error={null} />).matchAll(/ name="([^"]+)"/g)].map((m) => m[1]);
    expect(names).toEqual(["email", "account"]);
  });
});

describe("accepting an invitation", () => {
  const show = (step: AcceptStep, error: string | null = null) => text(<AcceptView step={step} error={error} />);

  it("reads the token from the part of the address that no server sees", () => {
    expect(tokenFrom(`#token=${TOKEN}`)).toBe(TOKEN);
    for (const hash of ["", "#", "#token=", "#token=short", `#token=${TOKEN}&x=1`, `#other=${TOKEN}`]) {
      expect(tokenFrom(hash), hash).toBeNull();
    }
    expect(show({ kind: "no_token" })).toContain("ask for a new one");
  });

  it("shows the authenticator key once, in groups to type, and says so", () => {
    const secret = "ABCD".repeat(8);
    const uri = `otpauth://totp/Site:a?secret=${secret}&issuer=Site`;
    expect(setupKey(uri)).toBe(Array(8).fill("ABCD").join(" "));
    const html = show({ kind: "done", setupKey: setupKey(uri), uri });
    expect(html).toContain("ABCD ABCD");
    expect(html).toContain("shown only now");
  });

  it("never makes a link or a key out of anything that is not an authenticator address", () => {
    for (const uri of ["https://evil.invalid/?secret=ABCDABCDABCDABCD", "otpauth://totp/x", "otpauth://totp/x?secret=1"]) {
      expect(setupKey(uri), uri).toBeNull();
      const html = renderToStaticMarkup(<AcceptView step={{ kind: "done", setupKey: setupKey(uri), uri }} error={null} />);
      expect(html).not.toContain("href");
    }
  });

  it("gives one answer for every refused invitation, and never says why (A50)", () => {
    const refused = acceptMessage(failure(400, "invalid_invitation"));
    expect(refused).toContain("cannot be used");
    expect(refused).not.toMatch(/expired|already|exists|registered/i);
    expect(acceptMessage(failure(0, "unavailable"))).toContain("No clear answer");
    expect(acceptMessage(failure(422, "password_leaked"))).toContain("public list of leaked passwords");
    expect(acceptMessage(failure(429, "rate_limited"))).toContain("Wait a minute");
  });
});

describe("open invitations (S2-25)", () => {
  const ID = "f1111111-2222-3333-4444-555555555555";
  const open = { id: ID, account_name: "Third", created_at: "2026-12-25T10:05:00Z", expires_at: "2026-12-28T10:05:00Z" };
  const rows = invitationsView({ ok: true, data: [open] });
  const row = rows?.[0];
  if (!row) throw new Error("no row");

  it("lists each with its end time and one button, and says that the address is not stored", () => {
    const html = renderToStaticMarkup(<InvitationList rows={rows} />);
    expect(html).toContain("28 Dec 2026");
    expect(html).toContain('aria-label="Withdraw the invitation for Third (f1111111)"');
    expect(html).toContain("address is not stored");
  });

  it("never shows a failed read as an empty list", () => {
    expect(invitationsView(failure(503))).toBeNull();
    const failed = text(<InvitationList rows={null} />);
    expect(failed).toContain("could not be read");
    expect(failed).not.toContain("No open invitations.");
    expect(text(<InvitationList rows={[]} />)).toContain("No open invitations.");
  });

  it("binds the invitation, and claims only what the answer says about it", () => {
    expect(withdrawRequest(row)).toMatchObject({ action: "platform.invitation.withdraw", payload: { invitation_id: ID } });
    expect(withdrawnText(row, { invitation_id: ID, result: "withdrawn" }).notice).toContain("no longer works");
    expect(withdrawnText(row, { invitation_id: ID, result: "unchanged" }).notice).toContain("already");
    for (const wrong of [null, { invitation_id: "other", result: "withdrawn" as const }]) {
      expect(withdrawnText(row, wrong).error).toContain("NOT CONFIRMED");
    }
  });

  it("explains a used invitation, and leaves a failed confirmation to the dialog", () => {
    expect(withdrawRefusal(failure(409, "invitation_used"))).toContain("already used");
    expect(withdrawRefusal(failure(403, "step_up_failed"))).toBeNull();
  });
});
