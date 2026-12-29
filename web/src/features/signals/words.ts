/**
 * Why a signal was not approved, in plain words (S4-26 Part B). The codes are fixed words of the
 * bot (`engine/strategy`) and of the risk service (`riskengine`), never a value. The permission
 * gate's own codes have their sentences on the "Not trading because" page. A code that nobody
 * translated is shown as it is, never hidden.
 */
import { describe as describeGate } from "@/features/gate/view";

const BOT: Record<string, string> = {
  trade_open: "A trade in this pair was already open",
  no_free_slot: "The bot already had as many trades open as it may",
  pair_paused: "The pair was in its pause after an exit",
  exit_signal: "The same candle also gave an exit signal",
  no_answer: "The bot did not ask for this entry and recorded no reason",
  outcome_unknown: "The bot restarted before the outcome was recorded",
  fills_unreported: "An earlier fill had not been reported to the risk service yet",
  not_ordered: "The bot did not go on to place the order",
  stake_out_of_range: "The approved size was outside what the bot could place",
  entry_error: "The entry check failed (refused)",
  no_risk_service: "The bot has no risk service configured",
  no_signal_time: "The signal had no time",
  invalid_price: "The entry or stop price could not be used",
  risk_unreachable: "The risk service did not answer",
  risk_status_not_200: "The risk service answered with an error",
  risk_answer_malformed: "The risk service's answer could not be read",
  risk_answer_unverified: "The risk service's answer could not be verified",
  risk_refused: "The risk service refused",
  approval_incomplete: "The approval was incomplete",
  approval_missing: "There was no approval for this entry",
  approval_stale: "The approval was too old",
  above_approved_quantity: "The order was larger than the approved size",
  rate_above_approved_price: "The price had risen above the approved price",
  halted_before_send: "Trading was halted before the order was sent",
};

const RISK: Record<string, string> = {
  halt_unknown: "The halt state could not be read",
  environment_unverified: "The trading environment could not be verified",
  "environment:mode_unset": "No trading mode is set",
  "environment:mode_unknown": "The trading mode is not one the platform knows",
  "environment:production_host": "A production exchange address is configured",
  "environment:exchange_host_not_allowed": "An exchange address that is not approved is configured",
  "environment:market_data_host_unset": "No market data address is set",
  "environment:order_endpoint_configured": "Paper trading has an exchange order address configured",
  "environment:testnet_not_configured": "No testnet exchange address is configured",
  "environment:engine_config_unreadable": "The bot's configuration could not be read",
  "environment:engine_config_refused": "The bot's configuration did not pass its start check",
  "environment:deployment_not_development": "Development mode is set in a production deployment",
  "environment:check_failed": "The environment check itself failed",
  account_limits_unknown: "The account's own risk limits could not be read",
  capital_unknown: "The capital record could not be read",
  no_starting_capital: "No starting capital is recorded",
  equity_unknown: "The account's equity is not known",
  equity_older_than_fill: "A trade just finished and the account's equity is not updated yet",
  capital_floor_breached: "The account is at or below its capital floor",
  daily_loss_limit: "The daily loss limit was reached",
  daily_loss_unknown: "The day's loss is not known",
  start_of_day_unknown: "The equity at the start of the day is not known",
  reconciliation_pending: "The records have not been compared with the exchange yet",
  reconciliation_stale: "The last comparison with the exchange is too old",
  reconciliation_unexplained: "The records and the exchange do not agree",
  reconciliation_unknown: "The comparison with the exchange could not be read",
  stop_not_below_entry: "The stop was not below the entry price",
  stop_bounds_not_configured: "Stop distance: no approved limits yet",
  stop_too_close: "The stop was too close to the entry price",
  stop_too_far: "The stop was too far from the entry price",
  risk_config_unknown: "The risk limits could not be read",
  exchange_rules_changed: "Binance changed the order rules of this pair",
  exchange_rules_unknown: "The exchange's current order rules could not be read",
  exchange_filters_unknown: "The exchange's order rules are not known",
  size_zero_after_rounding: "The size rounded down to zero",
  below_exchange_minimum: "The size was below the exchange's minimum",
  exposure_caps_not_configured: "Exposure: no approved limits yet",
  exposure_unknown: "The account's current exposure is not known",
  exposure_cap_pair: "The limit for this pair would be passed",
  exposure_cap_total: "The limit for all pairs together would be passed",
  price_off_tick: "The price was not on the exchange's price step",
  quantity_off_step: "The size was not on the exchange's quantity step",
  request_id_reuse: "The request repeated an earlier one",
  invalid_request: "The risk service could not read the request",
  decision_not_recorded: "The decision could not be recorded (refused)",
  pipeline_error: "The risk check failed (refused)",
  internal_error: "The risk service failed (refused)",
};

const WORDS: Record<string, string> = { ...BOT, ...RISK };

/** `platform_halt:L2` and `account_halt:L1`: who halted trading, and the level as served. */
const HALT = /^(platform|account)_halt:(L[1-3]|unknown)$/;

export function why(code: string): string {
  const halt = HALT.exec(code);
  if (halt !== null) {
    const scope = halt[1] === "platform" ? "the whole platform" : "this account";
    return `Trading was halted for ${scope} (level ${halt[2]})`;
  }
  const words = Object.hasOwn(WORDS, code) ? WORDS[code] : undefined;
  return words ?? describeGate(code);
}
