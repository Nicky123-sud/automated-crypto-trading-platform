import type { FormEvent } from "react";

import { Button } from "@/components/Button";
import styles from "@/features/security-keys/security.module.css";

import { PRACTICE_WALLET, type PracticeView, usdt } from "./view";

/** The practice balance page (TD-57), presentational only. */

const GATES: Record<Exclude<PracticeView["kind"], "ready">, string> = {
  checking: "Reading your accounts…",
  signin: "Your session has ended.",
  account_view: "Open the admin view first, from your account menu at the top of the page.",
  unavailable: "Service unavailable. Your accounts could not be read.",
};

export function BalanceForm({
  view,
  onSubmit,
}: {
  view: PracticeView;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
}) {
  if (view.kind !== "ready") return <p role={view.kind === "unavailable" ? "alert" : undefined}>{GATES[view.kind]}</p>;
  if (view.accounts.length === 0) return <p>You own no account, so there is no balance to set.</p>;
  return (
    <section className="panel" aria-label="Set the starting balance">
      <h2>Set the starting balance</h2>
      <p>
        The practice bot has {usdt(PRACTICE_WALLET)} of pretend money, so the account starts with the same amount. No
        other amount works.
      </p>
      <p className={styles.warning} role="note">
        This can be done once for each account and cannot be changed here afterwards. Check the account&apos;s name.
      </p>
      <form className={styles.form} onSubmit={onSubmit}>
        <label htmlFor="practice-account">Practice account</label>
        <select id="practice-account" name="account" required>
          {view.accounts.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
        <Button type="submit" variant="primary">
          Set {usdt(PRACTICE_WALLET)} (SIMULATED)
        </Button>
      </form>
    </section>
  );
}

export function NextSteps() {
  return (
    <section className="panel" aria-label="What comes next">
      <h2>What comes next</h2>
      <p>
        On the computer that runs AfrikaFX, run the start command again. It then also starts the practice account&apos;s
        own service. The account stays halted, and no trade is placed: that still needs an approved strategy and the risk
        service&apos;s approval.
      </p>
    </section>
  );
}
