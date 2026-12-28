import Link from "next/link";
import type { FormEvent } from "react";

import { Button } from "@/components/Button";
import { HaltBanner } from "@/components/HaltBanner";
import { GATES } from "@/features/security-keys/account";
import styles from "@/features/security-keys/security.module.css";

import { DEFAULT_REASON, type Outcome, REPORT_MAX, REPORT_MIN, type StopView } from "./view";

/** The emergency stop page (S6-05 Part A), presentational only: every state comes from the API. */

type Submit = (event: FormEvent<HTMLFormElement>) => void;

export function OutcomeText({ outcome }: { outcome: Outcome | null }) {
  if (outcome === null) return null;
  return outcome.tone === "done" ? (
    <p role="status">{outcome.text}</p>
  ) : (
    <p role="alert" className={styles.warning}>
      {outcome.text}
    </p>
  );
}

function KeyWarning({ hasKey }: { hasKey: boolean | null }) {
  if (hasKey !== false) return null;
  return (
    <p role="note" className={styles.warning}>
      You have no active security key, so you cannot stop anything here yet. Add one on the{" "}
      <Link href="/security-keys">Security keys</Link> page before you need it.
    </p>
  );
}

function StopForm({ title, button, children, onStop }: { title: string; button: string; children: string; onStop?: Submit }) {
  return (
    <section className="panel" aria-label={title}>
      <h2>{title}</h2>
      <p>{children}</p>
      <form className={styles.form} onSubmit={onStop}>
        <label htmlFor="stop-reason">Reason</label>
        <input id="stop-reason" name="reason" maxLength={500} defaultValue={DEFAULT_REASON} autoComplete="off" required />
        <Button type="submit" variant="destructive">
          {button}
        </Button>
      </form>
    </section>
  );
}

const EFFECT =
  "No new trade can be opened from then on, also after a restart. Nothing is sold: open positions and their stop-losses stay. Only the platform owner can clear the halt.";

export function EmergencyStop({ view, onStop, onClear }: { view: StopView; onStop?: Submit; onClear?: Submit }) {
  if (view.kind === "unavailable") {
    return <p role="alert">Service unavailable. The halt state is unknown, and nothing can be stopped from this page now.</p>;
  }
  if (view.kind === "signin") {
    return (
      <p>
        Your session has ended. <Link href="/login">Sign in again</Link>.
      </p>
    );
  }
  if (view.kind === "account") {
    const { account, halt, hasKey } = view;
    return (
      <>
        <HaltBanner view={halt} />
        {account.owner ? (
          <>
            <KeyWarning hasKey={hasKey} />
            <StopForm title={`Stop ${account.name}`} button={`Stop ${account.name}`} onStop={onStop}>
              {EFFECT}
            </StopForm>
          </>
        ) : (
          <p>Only the owner of {account.name} can stop it.</p>
        )}
      </>
    );
  }
  if (view.kind !== "platform") return <p>{GATES[view.kind]}</p>;
  return (
    <>
      <p>This view does not show whether anything is halted. Return to the account view to read it.</p>
      <KeyWarning hasKey={view.hasKey} />
      <StopForm title="Stop the platform" button="Stop every account" onStop={onStop}>
        {`This stops every account at once. ${EFFECT}`}
      </StopForm>
      <section className="panel" aria-label="Clear a halt">
        <h2>Clear a halt</h2>
        <p>
          Find out what happened first, and compare the exchange with the dashboard by hand. The report is kept in the
          audit log. Clearing starts no trade.
        </p>
        <form className={styles.form} onSubmit={onClear}>
          <label htmlFor="clear-scope">Halt to clear</label>
          <select id="clear-scope" name="scope" required defaultValue="">
            <option value="" disabled>
              Choose one
            </option>
            <option value="platform">The platform</option>
            {view.accounts.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
          <label htmlFor="clear-report">
            Incident report: what happened, what you checked, and why it is safe to go on
          </label>
          <textarea id="clear-report" name="report" rows={6} minLength={REPORT_MIN} maxLength={REPORT_MAX} required />
          <Button type="submit">Clear this halt</Button>
        </form>
      </section>
    </>
  );
}
