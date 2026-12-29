/**
 * An account's own, stricter limits (TD-67, #447): what the form sends, what is said before the key
 * is asked for, and what may be claimed afterwards. The API and the database decide; this page only
 * reads the numbers it was given and compares them as strings.
 */
import type { ApiFailure } from "@/api/client";
import type { RiskAnswer } from "@/api/reads";
import type { LimitsChanged } from "@/api/security";
import type { Outcome } from "@/features/emergency-stop/view";
import { type StepUpRequest, stepUpMessage } from "@/features/security-keys/stepup";
import { compareDecimals, formatDecimal, formatPercentExact } from "@/lib/money";
import { utcSecond } from "@/lib/time";

export interface Choice {
  field: "risk_per_trade" | "daily_loss_limit" | "max_drawdown";
  name: string;
  /** The platform's value, which no account may pass. */
  maximum: string;
  /** What the account chose; the platform's value if it chose none. */
  own: string;
}

/** The account's own limits can be read and changed even when the platform's file cannot. */
export const readable = ({ reason }: RiskAnswer["limits"]): boolean => reason !== "account_limits_unknown";

export function choices(limits: RiskAnswer["limits"]): Choice[] {
  const choice = (field: Choice["field"], name: string, { account_value, platform_maximum }: typeof limits.daily_loss) => ({
    field,
    name,
    maximum: platform_maximum,
    own: account_value ?? platform_maximum,
  });
  return [
    choice("risk_per_trade", "Risk per trade", limits.risk_per_trade),
    choice("daily_loss_limit", "Loss in one day", limits.daily_loss),
    choice("max_drawdown", "Maximum drawdown", limits.max_drawdown),
  ];
}

const percent = (fraction: string): string => formatPercentExact(fraction) ?? "UNAVAILABLE";
/** For a text field: "0.005" -> "0.5". */
export const percentInput = (fraction: string): string => formatPercentExact(fraction)?.replace("%", "") ?? "";

/** "0.25" (percent, at most four decimals) -> "0.0025"; anything else is null. */
export function fractionOf(typed: string): string | null {
  const value = typed.trim().replace(/\s*%$/, "");
  if (!/^\d{1,2}(\.\d{1,4})?$/.test(value)) return null;
  const fraction = formatDecimal(`${value}E-2`)?.replace(/0+$/, "") ?? "";
  return /^0\.\d+$/.test(fraction) ? fraction : null; // "0" becomes "0." and is refused
}

/** What one passed limit means, in the words the owner decided on (A76). */
const STOPS = "no new trade opens from then on";
const STAYS = "Open positions and their stop-losses stay.";

function warnings(risk: RiskAnswer, chosen: Record<Choice["field"], string>, now: Choice[]): string[] {
  const found: string[] = [];
  const unknown: string[] = [];
  const check = (field: Choice["field"], used: string | null, passed: (used: string) => string, name: string) => {
    if (used === null) {
      // A limit that does not get stricter cannot be newly passed.
      const own = now.find((c) => c.field === field)?.own;
      if (compareDecimals(chosen[field], own) === -1) unknown.push(name);
    } else if (compareDecimals(used, chosen[field]) !== -1) {
      found.push(passed(used));
    }
  };
  const daily = risk.daily_loss.status === "known" ? risk.daily_loss.loss_fraction : null;
  check(
    "daily_loss_limit",
    daily,
    (used) =>
      `This account has already lost ${percent(used)} today, and you chose ${percent(chosen.daily_loss_limit)}. Once this counts, ${STOPS}, until the next day begins at 00:00 UTC. ${STAYS}`,
    "today's loss",
  );
  check(
    "max_drawdown",
    risk.capital.status === "known" ? risk.capital.drawdown_fraction : null,
    (used) =>
      `This account is already ${percent(used)} below its starting capital, and you chose ${percent(chosen.max_drawdown)}. Once this counts, ${STOPS}, for as long as the account is that far down. ${STAYS}`,
    "how far the account is below its starting capital",
  );
  if (unknown.length > 0) {
    found.push(
      `This page does not know ${unknown.join(" or ")} now. If the account has already passed a limit you chose, ${STOPS}. ${STAYS}`,
    );
  }
  return found;
}

/** The request for the dialog, or what is wrong with the form. `risk` is read again just before. */
export function limitsRequest(
  accountId: string,
  risk: RiskAnswer,
  typed: (field: Choice["field"]) => string,
): StepUpRequest | { problem: string } {
  const now = choices(risk.limits);
  const chosen = {} as Record<Choice["field"], string>;
  for (const { field, name, maximum } of now) {
    const value = fractionOf(typed(field));
    if (value === null || compareDecimals(value, maximum) === 1) {
      return { problem: `${name}: write a percentage above 0 and at most ${percent(maximum)}, with at most four decimals.` };
    }
    chosen[field] = value;
  }
  const order = now.map(({ field, own }) => compareDecimals(chosen[field], own));
  if (order.every((o) => o === 0)) {
    return { problem: "These are already this account's limits, so there is nothing to change." };
  }
  const looser = order.includes(1);
  return {
    action: "risk.limits.change",
    payload: { account_id: accountId, ...chosen },
    summary: [
      ...now.map(({ field, name, own }) => ({ name, value: `${percent(chosen[field])} (now ${percent(own)})` })),
      {
        name: "When it counts",
        value: looser
          ? "24 hours after you confirm, because a limit gets looser. Until then the present limits stay."
          : "At once. Going back to a looser limit later takes 24 hours.",
      },
      ...(risk.limits.waiting ? [{ name: "Change that waits now", value: "It is replaced by this one." }] : []),
    ],
    warnings: warnings(risk, chosen, now),
  };
}

export function changedText(answer: LimitsChanged | null): Outcome {
  if (answer?.result === "set") return { tone: "done", text: "The new limits are in force." };
  if (answer?.result === "waiting") {
    const from = utcSecond(answer.effective_at) ?? "24 hours from now";
    return { tone: "done", text: `The change waits. It counts from ${from}; until then the present limits stay.` };
  }
  return { tone: "failed", text: "NOT CONFIRMED. The answer could not be read. Check the limits below." };
}

const unclear = ({ status, code }: ApiFailure): boolean =>
  (status === 0 || status >= 500) && code !== "audit_busy" && code !== "webauthn_unavailable";
const UNCLEAR: Outcome = {
  tone: "failed",
  text: "NOT CONFIRMED. No clear answer came back, so the limits may or may not have changed. Check them below.",
};

/** Null: the dialog itself says that nothing was changed, and offers another try. */
export function changeFailure(failure: ApiFailure): Outcome | null {
  if (unclear(failure)) return UNCLEAR;
  if (failure.code === "halted") {
    return {
      tone: "failed",
      text: "Nothing was changed. A limit cannot be made looser while trading is halted. A stricter one can still be set.",
    };
  }
  return null;
}

export function cancelText(failure: ApiFailure | null): Outcome {
  if (failure === null) return { tone: "done", text: "The waiting change is cancelled. The limits in force stay." };
  if (unclear(failure)) return UNCLEAR;
  const why = failure.code === "not_waiting" ? "That change is not waiting any more. Check the limits below." : stepUpMessage(failure);
  return { tone: "failed", text: `Nothing was cancelled. ${why}` };
}
