import type { FormEvent } from "react";

import { Button } from "@/components/Button";
import { OutcomeText } from "@/features/emergency-stop/EmergencyStop";
import type { Outcome } from "@/features/emergency-stop/view";
import styles from "@/features/security-keys/security.module.css";
import { formatPercentExact } from "@/lib/money";

import { type Choice, percentInput } from "./limits";

interface Props {
  owner: boolean;
  /** Null: the limits could not be read, so none can be changed here. */
  choices: Choice[] | null;
  waiting: boolean;
  busy: boolean;
  outcome: Outcome | null;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
  onCancelWaiting?: () => void;
}

/** The account's own, stricter limits (TD-67), presentational only. A viewer sees no form. */
export function LimitsForm({ owner, choices, waiting, busy, outcome, onSubmit, onCancelWaiting }: Props) {
  if (!owner) return <p className="muted">Only the owner of this account can change its own limits.</p>;
  return (
    <>
      {waiting ? (
        <Button disabled={busy} onClick={onCancelWaiting}>
          Cancel the waiting change
        </Button>
      ) : null}
      <OutcomeText outcome={outcome} />
      <h3>Choose stricter limits for this account</h3>
      {choices === null ? (
        <p>The limits could not be read, so they cannot be changed here now.</p>
      ) : (
        <form className={styles.form} onSubmit={onSubmit}>
          <p className="muted">
            A stricter limit counts at once. Anything looser waits 24 hours and is refused while trading is halted. You
            confirm with your security key.
          </p>
          {choices.map(({ field, name, maximum, own }) => (
            <div key={field} className={styles.form}>
              <label htmlFor={`limit-${field}`}>
                {name}, in percent (at most {formatPercentExact(maximum)})
              </label>
              <input
                id={`limit-${field}`}
                name={field}
                inputMode="decimal"
                autoComplete="off"
                maxLength={8}
                defaultValue={percentInput(own)}
                required
              />
            </div>
          ))}
          <Button type="submit" disabled={busy}>
            Change the limits
          </Button>
        </form>
      )}
    </>
  );
}
