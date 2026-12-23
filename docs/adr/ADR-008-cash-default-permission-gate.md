# ADR-008 Cash is the default state

**Status:** Provisional, 2 Dec 2026. Register P11.

**Context.** You asked for a system that knows when not to trade. The SDLC document pauses on faults but otherwise treats trading as normal.

**Decision.** A trade-permission gate runs before position sizing. It requires all of these:
- a validated strategy that is not in its own drawdown pause;
- a regime the strategy was validated in;
- volatility, spread and depth within limits;
- fresh data and a healthy exchange;
- no ML drift;
- an expected edge of at least 1.5× the round-trip cost.

Every refusal is logged with its reason.

**Rationale.** Most losses in automated trading come from trading when the edge is gone or too small to cover costs. Making cash the default puts the burden of proof on each trade.

**Alternatives considered.**
- *Fault-only pauses (original):* trades whenever nothing is broken. Rejected.
- *ML-only regime filter:* less explainable, and fails silently when the model drifts. Rejected as the sole gate; ML may contribute one input.

**Consequences.** There will be fewer trades, by design. The dashboard shows a "Not trading because…" panel so that an idle bot is visibly deliberate. The thresholds are provisional and will be calibrated in backtests.

## Implementation notes (S4-06 Part A, #64; 15 Dec 2026)
- `risk/src/riskengine/gate/`: the eight checks, each independent, returning pass or fixed reasons; every failing reason is reported; an exception refuses with `<check>_error`. Numbers are `Decimal` parsed from strings; a float, bool, negative, unknown key or unknown regime label makes the configuration malformed (refused at load).
- Thresholds come only from `config/permission_gate.toml` and only with `approved = true`. **None is set**: the file lists the keys the owner must decide (P11 loss fraction and consecutive losses; validated regimes; ATR band; spread limit, depth band and depth multiple; maximum data age; minimum edge-to-cost multiple). Until then every such check refuses `<check>_not_configured`.
- Inputs not yet wired (G2 record and effective config, strategy results, regime labels, ATR, spread and depth, data age and exchange health, expected edge and cost) refuse with `<check>_input_unavailable`; nothing is assumed. The regime check names the proposed sideways rule in its reason (`regime_not_validated_rule_proposed`) while #223 is open. ML drift passes while no model ships.
- Refusals: `risk_events` (info) with the strategy, the pair and every reason; `GET /api/v1/not-trading-because` (active account only, through `not_trading_because()`, migration 0021) and the dashboard page "Not trading because".

