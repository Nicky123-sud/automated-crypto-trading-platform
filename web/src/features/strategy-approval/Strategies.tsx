import type { FormEvent } from "react";

import type { StrategyConfig } from "@/api/security";
import { GATES } from "@/features/security-keys/account";
import { when } from "@/features/security-keys/keys";
import styles from "@/features/security-keys/security.module.css";

import {
  botNote,
  contentOf,
  type Draft,
  nameOf,
  PAIRS,
  paramsText,
  stateText,
  testsOf,
  type StrategiesView,
  TIMEFRAMES,
  timingText,
} from "./view";

/** The Strategies page, presentational only: every value comes from the API's answer. */

interface Actions {
  onApprove?: (config: StrategyConfig) => void;
  onCancel?: (config: StrategyConfig) => void;
  onWithdraw?: (config: StrategyConfig) => void;
  onCopy?: (config: StrategyConfig) => void;
}

/** A configuration that ended needs no word on its tests. */
const ENDED: StrategyConfig["state"][] = ["superseded", "cancelled", "withdrawn", "inactive"];

function Config({ config, owner, onApprove, onCancel, onWithdraw, onCopy }: { config: StrategyConfig; owner: boolean } & Actions) {
  const name = nameOf(config);
  const live = config.state === "effective" || config.state === "invalid";
  return (
    <li className={styles.key}>
      <h3>{name}</h3>
      <p>{stateText(config)}</p>
      <dl className={styles.facts}>
        {[...contentOf(config), ...(ENDED.includes(config.state) ? [] : testsOf(config))].map((item) => (
          <div key={item.name}>
            <dt>{item.name}</dt>
            <dd>{item.value}</dd>
          </div>
        ))}
        {config.state === "proposed" ? (
          <div>
            <dt>Timing</dt>
            <dd>{timingText(config.risk_increasing)}</dd>
          </div>
        ) : null}
        <div>
          <dt>Proposed</dt>
          <dd>{when(config.created_at)}</dd>
        </div>
      </dl>
      {owner ? (
        <div className={styles.buttons}>
          {config.state === "proposed" ? (
            <button type="button" onClick={() => onApprove?.(config)} aria-label={`Approve ${name}`}>
              Approve
            </button>
          ) : null}
          {config.state === "pending" ? (
            <button type="button" onClick={() => onCancel?.(config)} aria-label={`Cancel this change: ${name}`}>
              Cancel this change
            </button>
          ) : null}
          {live ? (
            <button type="button" onClick={() => onWithdraw?.(config)} aria-label={`Withdraw ${name}`}>
              Withdraw
            </button>
          ) : null}
          <button type="button" onClick={() => onCopy?.(config)} aria-label={`Propose a change: ${name}`}>
            Propose a change
          </button>
        </div>
      ) : null}
    </li>
  );
}

export function StrategyLists({ view, ...actions }: { view: StrategiesView } & Actions) {
  if (view.kind === "unavailable") {
    return (
      <section className="panel" role="alert" aria-label="Unavailable">
        <h2>Service unavailable</h2>
        <p>The strategy configurations could not be read. Nothing is shown instead of them.</p>
      </section>
    );
  }
  if (view.kind !== "ready") return <p className="muted">{GATES[view.kind]}</p>;
  const { account, current, past } = view;
  const note = botNote(current, account.name);
  const list = (configs: StrategyConfig[]) => (
    <ul className={styles.keys}>
      {configs.map((config) => (
        <Config key={config.config_id} config={config} owner={account.owner} {...actions} />
      ))}
    </ul>
  );
  return (
    <>
      {note ? (
        <p className={styles.warning} role="note">
          {note}
        </p>
      ) : null}
      {current.length > 0 ? (
        <section className="panel" aria-label="Current configurations">
          <h2>Configurations of {account.name}</h2>
          {list(current)}
        </section>
      ) : null}
      {past.length > 0 ? (
        <details className="panel">
          <summary>Earlier configurations ({past.length})</summary>
          {list(past)}
        </details>
      ) : null}
    </>
  );
}

interface FormProps {
  draft: Draft | null;
  busy: boolean;
  error: string | null;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
}

export function ProposeForm({ draft, busy, error, onSubmit }: FormProps) {
  return (
    <section className="panel" aria-label="Propose a configuration">
      <h2>Propose a configuration</h2>
      <p>
        A proposal has no effect until you approve it with your security key. The risk limits are not
        set here.
      </p>
      {error ? <p role="alert">{error}</p> : null}
      <form className={styles.form} onSubmit={onSubmit}>
        <label htmlFor="config-strategy">Strategy</label>
        <input
          id="config-strategy"
          name="strategy"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          pattern="[a-z][a-z0-9_]{0,63}"
          title="Small letters, numbers and underscores, for example trend_example"
          defaultValue={draft?.strategy}
          required
        />
        <fieldset className={styles.pairs}>
          <legend>Pairs</legend>
          {PAIRS.map((pair) => (
            <label key={pair}>
              <input
                type="checkbox"
                name="pairs"
                value={pair}
                defaultChecked={draft?.proposal.pairs.includes(pair) ?? false}
              />{" "}
              {pair}
            </label>
          ))}
        </fieldset>
        <label htmlFor="config-timeframe">Candle size</label>
        <select id="config-timeframe" name="timeframe" defaultValue={draft?.proposal.timeframe ?? ""} required>
          <option value="" disabled>
            Choose a size
          </option>
          {TIMEFRAMES.map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </select>
        <label htmlFor="config-allocation">Largest share of equity (0.25 means 25%)</label>
        <input
          id="config-allocation"
          name="allocation"
          inputMode="decimal"
          autoComplete="off"
          pattern="[0-9]+(\.[0-9]+)?"
          title="A fraction above 0 and at most 1, for example 0.25"
          defaultValue={draft?.proposal.allocation}
          required
        />
        <label htmlFor="config-params">Parameters, one per line: name = value</label>
        <textarea
          id="config-params"
          name="params"
          rows={5}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          defaultValue={draft ? paramsText(draft.proposal.params) : undefined}
        />
        <button type="submit" disabled={busy}>
          {busy ? "Sending…" : "Propose"}
        </button>
      </form>
    </section>
  );
}
