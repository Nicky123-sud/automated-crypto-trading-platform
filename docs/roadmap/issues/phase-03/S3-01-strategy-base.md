# [S3-01] Strategy base class: signals only, ADR-009 guards

| Field | Value |
|---|---|
| ID | S3-01 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #47 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | Phase 2 complete; owner approval of Phase 3; O16 licence decided before strategy code is committed |
| Requirements | FR-10, ADR-001, ADR-003, ADR-009 |

## Objective
Provide `engine/strategy_base.py`, a Freqtrade `IStrategy` subclass that every strategy must inherit. It enforces "strategies only emit signals" and closes the ADR-009 bypasses that are the strategy's responsibility.

## Business justification
ADR-009 found three entry paths that skip the risk callback, and that Freqtrade fails *open* when the callback raises. The base class is where two of those mitigations live.

## Technical requirements
- `TradeSignalStrategy(IStrategy)` with these rules:
  - `confirm_trade_entry` is final. It calls a pluggable `RiskClient`, catches **every** exception and returns `False` on error. In Phase 3 the default client refuses every live or dry-run entry (`RefuseAllRiskClient`); the backtest uses `BacktestRiskClient`, which applies `tradecore.sizing` and the 0.5% ceiling.
  - `adjust_entry_price`, `adjust_order_price` and `adjust_trade_position` must not be overridden. `__init_subclass__` raises if a subclass defines them.
  - `stoploss_on_exchange` is true; every signal must provide a stop price.
- An import guard test: no strategy module imports `ccxt`, `requests`, `httpx`, `socket`, `urllib` or `freqtrade.exchange`.
- `NoSignalStrategy` migrates to the new base.

## Implementation scope
**In:** base class, the two risk-client stubs, guards, tests.
**Out:** the real risk service client (S4-09).

## Files or components
`engine/strategy_base.py`, `engine/risk_client.py` (protocol and stubs), `engine/user_data/strategies/no_signal_strategy.py`, `engine/tests/test_strategy_base.py`.

## Dependencies
Phase 2; O16.

## Security considerations
This is the boundary between strategy code and the exchange key, in the same process (ADR-003). The import guard and the final callback are compensating controls; the watchdog's approval-record check (S6-06) is the independent one.

## Testing requirements
- The callback returns `False` when the client raises, times out or returns malformed data.
- A subclass that overrides a forbidden method fails at class creation.
- The import-guard test scans `engine/user_data/strategies/`.
- The M18 trace in CI still passes.

## Acceptance criteria
- Each of the three ADR-009 strategy-side mitigations is implemented and tested.
- ADR-009's table is updated from "To build" to "Done" for these items.

## Definition of done
Global definition of done.

## Documentation updates
ADR-009 status table, [RISK_ENGINE_ARCHITECTURE.md](../../../architecture/RISK_ENGINE_ARCHITECTURE.md), progress register.

## Pull request expectations
Branch `feat/<issue>-strategy-base`; security-critical (O7 pending).

## Risks and rollback
A Freqtrade upgrade may rename callbacks; the M18 CI trace catches it. Rollback: revert.
