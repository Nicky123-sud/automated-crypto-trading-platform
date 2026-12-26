import { formatDecimal, formatPercent } from "@/lib/money";

const MISSING = <span className="muted">UNAVAILABLE</span>;

interface AmountProps {
  /** A Decimal string from the API. */
  value: string | null | undefined;
  unit: string;
  places?: number;
}

/** "12450.2" USDT -> "12,450.20 USDT". A missing or unreadable value is the word UNAVAILABLE. */
export function Amount({ value, unit, places = 2 }: AmountProps) {
  const shown = formatDecimal(value, { places });
  return shown === null ? MISSING : <span className="figure">{shown.replace("-", "−")} {unit}</span>;
}

/** A fraction as a percentage: "0.0523" -> "5.23%"; `signed` adds + or −. */
export function Percent({ fraction, signed = false }: { fraction: string | null | undefined; signed?: boolean }) {
  const shown = formatPercent(fraction);
  if (shown === null) return MISSING;
  const plus = signed && !shown.startsWith("-") && /[1-9]/.test(shown) ? "+" : "";
  return <span className="figure">{plus}{shown.replace("-", "−")}</span>;
}

export type PnlKind = "realised" | "unrealised" | "estimated";

/** Profit or loss: always a sign, an arrow and its kind, so colour is never the only signal. */
export function Pnl({ value, unit, kind, places = 2 }: AmountProps & { kind: PnlKind }) {
  const shown = formatDecimal(value, { places });
  if (shown === null) return MISSING;
  const loss = shown.startsWith("-");
  const zero = !/[1-9]/.test(shown);
  const tone = zero ? "flat" : loss ? "loss" : "gain";
  return (
    <span className={`figure pnl-${tone}`}>
      {zero ? null : <span aria-hidden="true">{loss ? "▼ " : "▲ "}</span>}
      {zero ? "" : loss ? "−" : "+"}
      {shown.replace("-", "")} {unit} <span className="pnl-kind">{kind}</span>
    </span>
  );
}
