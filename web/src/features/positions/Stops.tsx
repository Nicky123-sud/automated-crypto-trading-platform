import { AlertBanner } from "@/components/Messages";
import { StatusBadge } from "@/components/StatusBadge";

import type { PositionView, StopView } from "./view";

/** One stop: a badge, plain words and when the bot last listed its stops; with `order`, its price and quantity. */
export function StopStatus({ stop, order = false }: { stop: StopView; order?: boolean }) {
  const listed = stop.checked === null ? "No list of stops is known." : `Stops last listed ${stop.checked}.`;
  const at = order && stop.price !== null ? <div>At {stop.price} USDT, for {stop.quantity ?? "an unknown quantity"}.</div> : null;
  if (stop.state === "confirmed") {
    return (
      <>
        <StatusBadge status="STOPS CONFIRMED" />
        {at}
        <div className="muted">{listed} Not a guarantee against loss.</div>
      </>
    );
  }
  return (
    <>
      <StatusBadge status={stop.state === "missing" ? "WARNING" : "UNVERIFIED"} />{" "}
      <strong>{stop.state === "missing" ? "Stop missing" : "Stop unknown"}</strong>
      <div>{stop.reason}.</div>
      {at}
      <div className="muted">{listed}</div>
    </>
  );
}

const pairs = (rows: readonly PositionView[], state: StopView["state"]): string =>
  rows.filter((r) => r.stop.state === state).map((r) => r.pair).join(", ");

/** Above everything else on the page, for as long as a position is not known to be protected. */
export function StopAlerts({ rows }: { rows: readonly PositionView[] }) {
  const missing = pairs(rows, "missing");
  const unknown = pairs(rows, "unknown");
  return (
    <>
      {missing ? (
        <AlertBanner tone="danger">{missing}: open without a stop for the whole position.</AlertBanner>
      ) : null}
      {unknown ? (
        <AlertBanner tone="warning">{unknown}: it is not known whether a stop protects the position.</AlertBanner>
      ) : null}
    </>
  );
}
