import { describe, type NotTradingView } from "./view";

/** S4-06 Part A: the permission gate's latest reasons, per strategy and pair. */
export function NotTrading({ view }: { view: NotTradingView }) {
  switch (view.kind) {
    case "checking":
      return <p className="muted">Checking your session…</p>;
    case "signin":
      return <p className="muted">Please sign in.</p>;
    case "forbidden":
      return (
        <section className="panel" role="alert" aria-label="Not permitted">
          <h2>Not available in this view</h2>
          <p>The reasons are shown in the account view, for the account you have selected.</p>
        </section>
      );
    case "no_account":
      return (
        <section className="panel" role="alert" aria-label="No account">
          <h2>No account selected</h2>
          <p>Select one of your accounts to see why it is not trading.</p>
        </section>
      );
    case "unavailable":
      return (
        <section className="panel" role="alert" aria-label="Unavailable">
          <h2>Not trading because</h2>
          <p className="muted">UNAVAILABLE: the reasons could not be read.</p>
        </section>
      );
    case "empty":
      return (
        <section className="panel" aria-label="Not trading because">
          <h2>Not trading because</h2>
          <p className="muted">No decision recorded yet. Every entry is refused until it passes.</p>
        </section>
      );
    case "ready":
      return (
        <section className="panel" aria-label="Not trading because">
          <h2>Not trading because</h2>
          {view.rows.map((r) => (
            <article key={r.key} aria-label={`${r.strategy} ${r.pair}`}>
              <h3>
                {r.strategy} · {r.pair}
              </h3>
              <ul>
                {r.reasons.map((code) => (
                  <li key={code} title={code}>
                    {describe(code)}
                  </li>
                ))}
              </ul>
              <p className="muted">Last refused {r.asOf}</p>
            </article>
          ))}
        </section>
      );
  }
}
