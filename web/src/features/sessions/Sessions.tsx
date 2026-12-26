import styles from "@/features/security-keys/security.module.css";

import type { SessionLine, SessionsView } from "./sessions";

/** The "Your sessions" list, presentational only: every value comes from the API's answer. */
export function SessionList({
  view,
  ending = null,
  onEnd,
}: {
  view: SessionsView;
  /** The session being ended now: its button waits. */
  ending?: string | null;
  onEnd?: (line: SessionLine) => void;
}) {
  if (view.kind === "checking") return <p className="muted">Reading your sessions…</p>;
  if (view.kind === "signin") return <p className="muted">Please sign in.</p>;
  if (view.kind === "unavailable") {
    return (
      <section className="panel" role="alert" aria-label="Unavailable">
        <h2>Service unavailable</h2>
        <p>Your sessions could not be read. Nothing is shown instead of them.</p>
      </section>
    );
  }
  return (
    <section className="panel" aria-label="Signed in now">
      <h2>Signed in now</h2>
      <p className="muted">
        A session also ends by itself after {view.idleMinutes} minutes without use.
      </p>
      <ul className={styles.keys}>
        {view.lines.map((line) => (
          <li key={line.id} className={styles.key}>
            <h3>{line.current ? `${line.name} (this browser)` : line.name}</h3>
            <dl className={styles.facts}>
              <dt>View</dt>
              <dd>{line.view}</dd>
              <dt>Signed in</dt>
              <dd>{line.signedIn}</dd>
              <dt>Last used</dt>
              <dd>{line.lastUsed}</dd>
              <dt>Ends at the latest</dt>
              <dd>{line.ends}</dd>
            </dl>
            <button type="button" disabled={ending !== null} onClick={() => onEnd?.(line)}>
              {line.current ? "Sign out here" : `End ${line.name}`}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
