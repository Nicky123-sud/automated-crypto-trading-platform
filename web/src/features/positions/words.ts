/**
 * Why a risk figure, a position or a stop is not known, in plain words (S4-17, S4-18, S4-13). The words of
 * the risk service itself have their sentences beside the trading signals. A word that nobody
 * translated is shown as it is, never hidden.
 */
import { why } from "@/features/signals/words";

const WORDS: Record<string, string> = {
  limits_unreadable: "The limits in force could not be read",
  no_equity: "No equity has been recorded yet",
  equity_stale: "The last recorded equity is too old",
  price_stale: "The price of a held pair is too old",
  testnet_positions_not_built: "Testnet positions are not available yet",
  position_unknown: "The recorded fills do not add up to a position",
  cash_unknown: "The practice books hold no USDT figure",
  reserved_above_cash: "Approved entries may still take more USDT than the books hold",
  practice_postings_not_written: "Practice trades are not written to the ledger yet",
  ledger_not_running: "The ledger job does not run for testnet accounts yet",
  bot_not_heard: "The bot has not reported its stops recently",
  orders_not_listed: "The bot has not listed its open orders recently",
  no_stop: "No open stop order was reported for this position",
  part_uncovered: "The open stop orders do not cover the whole position",
};

export function reasonText(code: string | null | undefined): string {
  if (!code) return "No reason was given";
  return (Object.hasOwn(WORDS, code) ? WORDS[code] : undefined) ?? why(code);
}
