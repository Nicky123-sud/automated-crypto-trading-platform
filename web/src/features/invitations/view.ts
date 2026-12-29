/** Invitations and users (S2-13b): what the screens show, from the API's answers only. */

import type { ApiFailure, ApiResult, CurrentSession } from "@/api/client";
import type { Erased, Invitation, OpenInvitation, PlatformUser, ResetLink, WithdrawnInvitation } from "@/api/security";
import { when } from "@/features/security-keys/keys";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { LEAKED } from "@/features/settings/password";

// The users list --------------------------------------------------------------------------------

export interface UserRow {
  id: string;
  /** Null once erased: the API no longer has it. */
  email: string | null;
  /** The email, or "Erased user" with the start of the id, so that two are never confused. */
  name: string;
  role: string;
  state: "Active" | "Disabled" | "Erased";
  joined: string;
  /** False for a platform owner (the API refuses it) and for an erased user. */
  changeable: boolean;
}
export type UsersView =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "account_view" }
  | { kind: "not_owner" }
  | { kind: "unavailable" }
  | { kind: "ready"; rows: UserRow[] };

const ROLES: Record<string, string> = {
  none: "User",
  admin: "Platform administrator",
  owner: "Platform owner",
};

function row(user: PlatformUser): UserRow {
  return {
    id: user.id,
    email: user.email,
    name: user.email ?? (user.erased ? `Erased user ${user.id.slice(0, 8)}` : `Email unavailable ${user.id.slice(0, 8)}`),
    role: ROLES[user.platform_role] ?? "Unknown role",
    state: user.erased ? "Erased" : user.disabled ? "Disabled" : "Active",
    joined: when(user.created_at),
    changeable: !user.erased && user.platform_role !== "owner",
  };
}

/** The gate before the list is asked for; null means "go on". */
export function gate(session: ApiResult<CurrentSession>): UsersView | null {
  if (!session.ok) return { kind: session.status === 401 ? "signin" : "unavailable" };
  return session.data.context === "admin" ? null : { kind: "account_view" };
}

export function usersView(result: ApiResult<PlatformUser[]>): UsersView {
  if (!result.ok) {
    if (result.status === 401) return { kind: "signin" };
    return { kind: result.status === 403 ? "not_owner" : "unavailable" };
  }
  return Array.isArray(result.data) ? { kind: "ready", rows: result.data.map(row) } : { kind: "unavailable" };
}

// Open invitations (S2-25) -----------------------------------------------------------------------

export interface InvitationRow {
  id: string;
  /** The account's name with the start of the id: two invitations may name the same account. */
  label: string;
  made: string;
  expires: string;
}
/** Null: they could not be read. Never an empty list instead. */
export type InvitationsView = InvitationRow[] | null;

export function invitationsView(result: ApiResult<OpenInvitation[]>): InvitationsView {
  if (!result.ok || !Array.isArray(result.data)) return null;
  return result.data.map((open) => ({
    id: open.id,
    label: `${open.account_name ?? "Name not available"} (${open.id.slice(0, 8)})`,
    made: when(open.created_at),
    expires: when(open.expires_at),
  }));
}

export function withdrawRequest(row: InvitationRow): StepUpRequest {
  return {
    action: "platform.invitation.withdraw",
    payload: { invitation_id: row.id },
    summary: [
      { name: "Invitation for the account", value: row.label },
      { name: "Made", value: row.made },
      { name: "What happens", value: "Its link stops working at once. This cannot be undone, but you can invite the person again." },
    ],
  };
}

export function withdrawnText(row: InvitationRow, answer: WithdrawnInvitation | null): { notice?: string; error?: string } {
  if (answer?.invitation_id !== row.id) {
    return { error: "NOT CONFIRMED. The answer was about something else. Check the list of open invitations." };
  }
  return {
    notice:
      answer.result === "withdrawn"
        ? `The invitation for ${row.label} is withdrawn. Its link no longer works.`
        : `The invitation for ${row.label} could not be used any more already.`,
  };
}

/** Refusals of a withdrawal that close the dialog. */
export function withdrawRefusal(failure: ApiFailure): string | null {
  if (failure.code === "invitation_used") {
    return "This invitation was already used, so it cannot be withdrawn. If that person should not be here, disable them in the list of users.";
  }
  if (failure.code === "not_found") return "This invitation no longer exists. The list was read again.";
  return null;
}

// What each action binds, in words ----------------------------------------------------------------

export function inviteRequest(email: string, accountName: string): StepUpRequest {
  return {
    action: "platform.invite",
    payload: { email, account_display_name: accountName },
    summary: [
      { name: "Email", value: email },
      { name: "Name of their account", value: accountName },
    ],
  };
}

export function statusRequest(user: UserRow, disable: boolean): StepUpRequest {
  return {
    action: disable ? "platform.user.disable" : "platform.user.enable",
    payload: { user_id: user.id, disabled: disable },
    summary: [
      { name: "User", value: user.name },
      { name: "User ID", value: user.id },
      {
        name: "What happens",
        value: disable
          ? "They are signed out everywhere at once and cannot sign in. Their account's bot is not stopped by this."
          : "They can sign in again.",
      },
    ],
  };
}

export function resetRequest(user: UserRow): StepUpRequest {
  return {
    action: "platform.user.password_reset",
    payload: { user_id: user.id },
    summary: [
      { name: "User", value: user.name },
      { name: "User ID", value: user.id },
      {
        name: "What happens",
        value:
          "You get a link that works once and for 24 hours. Their password changes only when they use it, with " +
          "their own authenticator code. An earlier link, also one for a new authenticator, stops working.",
      },
    ],
  };
}

/** What to check comes first: the link is as good as the platform owner's check of the person. */
export function authenticatorRequest(user: UserRow): StepUpRequest {
  return {
    action: "platform.user.totp_reset",
    payload: { user_id: user.id },
    summary: [
      { name: "User", value: user.name },
      { name: "User ID", value: user.id },
      {
        name: "Check first",
        value:
          "Speak to them, by a way you already know and not one given in the request. Never act on an email or a " +
          "message alone.",
      },
      {
        name: "What happens",
        value:
          "You get a link that works once and for 1 hour. Their authenticator changes only when they use it, with their " +
          "password and, if they have one, their own security key. An open password link stops working.",
      },
    ],
  };
}

export const ERASE_TEXT =
  "Their email, name and sign-in details are destroyed. This cannot be undone. An account they own is not stopped by this. Financial records and " +
  "records the law requires are kept, without the email or name. How long they are kept is pending legal review.";

export function eraseRequest(user: UserRow): StepUpRequest {
  return {
    action: "user.erase",
    payload: { user_id: user.id },
    summary: [
      { name: "User", value: user.name },
      { name: "User ID", value: user.id },
      { name: "What happens", value: ERASE_TEXT },
    ],
  };
}

/** The reference is the only link left to the request, so the owner is asked to keep it (RUNBOOK 8.3). */
export function erasedText(erased: Erased | null): string {
  const reference = erased?.erasure_ref;
  return `The user's personal data is erased.${reference ? ` Write down this reference: ${reference}` : ""}`;
}

/** Refusals that are not about the confirmation itself: they close the dialog. Null: not one. */
export function actionRefusal(failure: ApiFailure): string | null {
  const known: Record<string, string> = {
    cannot_change_self: "You cannot do this to yourself. Nothing was changed.",
    cannot_change_owner: "A platform owner cannot be disabled here. Nothing was changed.",
    cannot_reset_owner: "A platform owner's sign-in is not reset here. No link was made.",
    other_link_just_used:
      "This user used the other kind of link in the last 24 hours. No link was made. Wait until 24 hours have passed.",
    user_not_active: "This user is disabled or erased. No link was made.",
    last_owner: "The last platform owner cannot be erased. Nothing was changed.",
    not_found: "This user no longer exists. The list was read again.",
    invalid_payload: "Check the email and the account name. Nobody was invited.",
  };
  return known[failure.code] ?? null;
}

// The link, shown once ----------------------------------------------------------------------------

export interface OneTimeLink {
  kind: "invitation" | "reset" | "authenticator";
  email: string;
  url: string;
  expires: string;
}

const TOKEN = /^#token=([A-Za-z0-9_-]{20,100})$/;
/** TD-70: the same page as a password link, told apart by this name. */
const AUTHENTICATOR = /^#authenticator=([A-Za-z0-9_-]{20,100})$/;

const LINK_PAGES = {
  invitation: { page: "/invite", token: TOKEN },
  reset: { page: "/reset", token: TOKEN },
  authenticator: { page: "/reset", token: AUTHENTICATOR },
} as const;

/** Null when the API's answer is not a link to this site's own page for it. */
function linkTo(kind: OneTimeLink["kind"], origin: string, email: string, path: string, expires: string): OneTimeLink | null {
  const { page, token } = LINK_PAGES[kind];
  if (!path.startsWith(page) || !token.test(path.slice(page.length))) return null;
  return { kind, email, url: `${origin}${path}`, expires: when(expires) };
}

export const oneTimeLink = (origin: string, email: string, invitation: Invitation): OneTimeLink | null =>
  linkTo("invitation", origin, email, invitation.accept_path, invitation.expires_at);

export const resetLink = (origin: string, email: string, made: ResetLink): OneTimeLink | null =>
  linkTo("reset", origin, email, made.reset_path, made.expires_at);

export const authenticatorLink = (origin: string, email: string, made: ResetLink): OneTimeLink | null =>
  linkTo("authenticator", origin, email, made.reset_path, made.expires_at);

// Acceptance ----------------------------------------------------------------------------------------

export function tokenFrom(hash: string): string | null {
  return TOKEN.exec(hash)?.[1] ?? null;
}

export function authenticatorTokenFrom(hash: string): string | null {
  return AUTHENTICATOR.exec(hash)?.[1] ?? null;
}

/** The authenticator secret in groups of 4, to type by hand. Null when the answer is not one. */
export function setupKey(uri: string): string | null {
  if (!uri.startsWith("otpauth://totp/")) return null;
  const secret = new URLSearchParams(uri.split("?")[1] ?? "").get("secret") ?? "";
  return /^[A-Z2-7]{16,}$/.test(secret) ? (secret.match(/.{1,4}/g) ?? []).join(" ") : null;
}

/** Every refused invitation reads the same: the API does not say why, and neither does the page. */
export function acceptMessage(failure: ApiFailure): string {
  if (failure.code === "invalid_invitation") {
    return "This invitation cannot be used. Check that the email is the one that was invited, or ask for a new link.";
  }
  if (failure.code === "password_leaked") return LEAKED;
  if (failure.code === "validation_error") return "Check the email and the password: at least 12 characters.";
  if (failure.code === "csrf_failed") return "Security check failed. Open the link again.";
  if (failure.status === 429) return "Too many attempts. Wait a minute and try again.";
  if (failure.status === 0 || failure.status >= 500 || failure.code === "invalid_response") {
    return "No clear answer arrived. Try again. If the invitation is then refused, ask for help from the person who invited you.";
  }
  return "That did not work. Try again later.";
}
