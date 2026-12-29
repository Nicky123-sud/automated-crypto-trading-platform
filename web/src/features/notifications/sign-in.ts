/** The person's own sign-in notices (TD-31 Part C, A82), in plain words. */
import type { ApiResult } from "@/api/client";
import type { SignInNotices } from "@/api/reads";
import { type Gate, gate, text } from "@/features/orders/view";
import { utcSecond } from "@/lib/time";

export interface NoticeRow {
  key: string;
  what: string;
  more: string | null;
  at: string;
  seen: boolean;
}

export type SignInView =
  | Gate
  /** `newest` goes back with "Mark as seen", so what came after this answer stays unseen. */
  | { kind: "ready"; rows: NoticeRow[]; unseen: boolean; newest: string | null; asOf: string };

const KINDS: Record<string, readonly [what: string, more: string | null]> = {
  password_changed: ["Your password was changed", null],
  password_reset: ["Your password was set again with a one-time link", null],
  key_added: ["A security key was added", null],
  key_removed: ["A security key was removed", null],
  keys_reset: ["Your security keys were removed by the recovery command", null],
  key_copied: ["A security key may have been copied", "It answered with an old count, so it was refused."],
  code_reused: [
    "An authenticator code was used again",
    "The code had been used already, or a newer one had, so it was refused. This can be you: a form sent twice, or two" +
      " windows. If it was at sign-in, the password was right, so somebody else may know it.",
  ],
};

export function signInView(result: ApiResult<SignInNotices> | null): SignInView {
  if (result === null) return { kind: "checking" };
  if (!result.ok) return gate(result);
  const { notices, unseen, as_of } = result.data;
  return {
    kind: "ready",
    rows: notices.map((n, i) => {
      const known = Object.hasOwn(KINDS, n.kind) ? KINDS[n.kind] : undefined;
      return {
        key: `${n.occurred_at}-${n.kind}-${notices.length - i}`,
        what: known?.[0] ?? text(n.kind).replaceAll("_", " "),
        more: known?.[1] ?? null,
        at: text(utcSecond(n.occurred_at)),
        seen: n.seen,
      };
    }),
    unseen: unseen > 0,
    newest: notices[0]?.occurred_at ?? null,
    asOf: text(utcSecond(as_of)),
  };
}
