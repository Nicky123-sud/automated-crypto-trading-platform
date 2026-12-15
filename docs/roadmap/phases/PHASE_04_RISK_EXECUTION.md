# Phase 4: Risk and execution (Sprint 4)

Milestone: "Phase 4: Risk and execution". Status: **Development authorised (A37, 7 Dec 2026).** Ticket prerequisites still apply (ADR approvals; O1, O4, O10, O12), and every order-generating testnet run needs its own explicit owner authorisation (O18, constitution section 10). This is the most safety-critical phase and the most likely to need more than one sprint; plan for re-baselining.

## 1. Objective
Every entry order is independently approved by a separate, fail-closed risk service. Orders are idempotent, reconciled and traceable. Losses trigger the staged kill switch, and the halt persists until the Owner clears it. All of it runs on the exchange **testnet** only.

## 2. Scope
- Source-of-truth ADR.
- Risk service: equity and capital state, pre-trade checks, daily-loss L1, trade-permission gate, persistent halt with L1/L2, L3 exit ladder.
- Freqtrade integration.
- Order lifecycle with deterministic IDs; exchange-side stops; reconciler.
- Capital ledger and split instruction.
- Adversarial suite; kill-switch drill.

## 3. Features
- **Risk approval API:**
  - input: a signal with pair, side, entry, stop and strategy configuration version;
  - output: approve with a quantity and client order ID, or refuse with reasons;
  - 1-second client timeout, after which the answer is refuse;
  - exits are never blocked.
- **Sizing and caps:** 0.5% risk per trade via `tradecore.sizing`, exposure caps (FR-24) and stop validation.
- **Daily loss:** 2% of start-of-day equity triggers L1 until the reset (O12).
- **Floor:** C0 × 0.90 triggers L3 (ADR-007), applying option A or B per O4 (testnet default A).
- **Permission gate:** all ADR-008 conditions; a "not trading because" reason is exposed to the dashboard.
- **Order client:** deterministic IDs, lookup before retry, partial fills, cancels, rate limits and backoff.
- **Exchange stops:** a resting `stop_loss_limit` on every entry (ADR-010).
- **Reconciler:** runs on start, every minute and on every fill; an unexplained difference triggers L2.
- **Ledger:** realised P&L and fees; the split instruction uses realised free USDT only; the ratio has no default (O1).

## 4. Technical architecture
- `risk/` is a separate FastAPI service with its own database role `risk_app`. Details in [RISK_ENGINE_ARCHITECTURE.md](../../architecture/RISK_ENGINE_ARCHITECTURE.md).
- Freqtrade calls it from `confirm_trade_entry` in the strategy base (fail closed on any exception) and from `custom_stake_amount`.
- The exchange is authoritative; Freqtrade's database is a cache; our ledger reconciles to the exchange (S4-01).

## 5. Dependencies
- Phase 2: halt API, Owner step-up, audit log.
- Phase 3: strategy base and approved configurations.
- ADR-009 and ADR-010 (M19 testnet probe done by the owner).
- Owner decisions O1, O4, O10 and O12, and testnet keys held by the owner.

## 6. Required files and components
`risk/{app,contracts,equity,checks,gate,halt,killswitch,ledger,reconciler}/`, `engine/strategy_base.py` (risk client), `engine/execution/{order_ids,client}.py`, `db/migrations/versions/0005_risk.py`, `tests/adversarial/`, `docs/adr/ADR-011-source-of-truth.md`.

## 7. Database changes
0005 adds:
- `risk_approvals` (request, decision, reasons, client order ID, latency);
- `equity_snapshots` (start-of-day and periodic, NUMERIC);
- `orders` and `fills` (exchange IDs, client IDs, states);
- `reconciliation_runs` (diffs);
- `kill_events` (level, rounds, outcome);
- the `risk_app` role, with clearing the halt still reserved to Owner.

## 8. API requirements
- Risk service (internal network only):
  - `POST /v1/approvals`
  - `GET /v1/state` (equity, floor, daily P&L, gate status)
  - `POST /v1/halt` (set only)
  - `POST /v1/killswitch/flatten` (Owner via the API)
- Backend API: `GET /risk`, `GET /capital`, `GET /not-trading-because`, `POST /halt/clear` (Owner step-up plus incident report).

## 9. Security requirements
- The risk service has no exchange trade key (read-only balances key only).
- `confirm_trade_entry` fails closed.
- The watchdog approval-record check is specified here and built in Phase 6.
- Adversarial suite goals:
  - trade vault funds;
  - bypass the risk service;
  - replay an order;
  - clear a halt without Owner;
  - exceed a limit through configuration;
  - log a secret.

## 10. Unit tests
- Boundary tests at 1.99 / 2.00 / 2.01% daily loss and at the floor ±1 tick.
- Property tests: approved risk ≤ 0.5% of equity, and exposure ≤ cap.
- Gate: one refusal test per condition.
- ID determinism; ledger arithmetic; split computation refused while O1 is unset.

Coverage at least 80%, with a 95% target on financial calculations.

## 11. Integration tests
- Testnet: partial fill, duplicate request (one order only), restart mid-order (reconciles to one position), every entry has a resting stop.
- Risk service down: entries refused and exits still allowed.
- Latency: signal to order under 2 s (NFR-02).

## 12. End-to-end tests
A signal flows through gate, approval, order, stop, fill, ledger and dashboard. The trace query goes from order to signal, approval and configuration version (NFR-06).

## 13. Failure and recovery tests
- Kill-switch drill scenarios: crash feed, frozen exchange, partial fills, limit exits that never fill.
- Database restart, engine restart and redeploy while halted: the halt persists.
- Exchange rate-limit storms are handled by backoff.

## 14. Acceptance criteria
Phase exit criteria and the kill-switch drill criteria in [ACCEPTANCE_CRITERIA.md](../../project/ACCEPTANCE_CRITERIA.md).

## 15. Deliverables
Risk service, execution client, reconciler, ledger, ADR-011, adversarial suite, drill report, and the Phase 4 completion report.

## 16. Definition of done
All S4 issues closed; drill passed on testnet; coverage met; the owner has decided O4, or explicitly accepted the testnet default A as Provisional; owner approves the next phase.

## 17. Issues

| ID | Title |
|---|---|
| [S4-01](../issues/phase-04/S4-01-source-of-truth-adr.md) | ADR-011: exchange as source of truth; reconciliation model |
| [S4-02](../issues/phase-04/S4-02-risk-service-skeleton.md) | Risk service skeleton and approval contract (fail closed) |
| [S4-03](../issues/phase-04/S4-03-equity-capital-state.md) | Equity, start-of-day snapshot and capital floor |
| [S4-04](../issues/phase-04/S4-04-pre-trade-checks.md) | Pre-trade checks: sizing, exposure caps, stop validation |
| [S4-05](../issues/phase-04/S4-05-daily-loss-l1.md) | Daily loss limit and L1 pause |
| [S4-06](../issues/phase-04/S4-06-permission-gate.md) | Trade-permission gate and "not trading because" |
| [S4-07](../issues/phase-04/S4-07-persistent-halt-l2.md) | Persistent halt, L2, Owner-only clear |
| [S4-08](../issues/phase-04/S4-08-l3-exit-ladder.md) | L3 kill switch exit ladder (ADR-007, O4) |
| [S4-09](../issues/phase-04/S4-09-freqtrade-risk-client.md) | Freqtrade risk client: fail-closed callback, stake from approval |
| [S4-10](../issues/phase-04/S4-10-order-lifecycle.md) | Order lifecycle, deterministic IDs, retries, partial fills |
| [S4-11](../issues/phase-04/S4-11-exchange-stops.md) | Exchange-side stop on every entry |
| [S4-12](../issues/phase-04/S4-12-reconciler.md) | Reconciler and order trace |
| [S4-13](../issues/phase-04/S4-13-capital-ledger-split.md) | Capital ledger and profit-split instruction |
| [S4-14](../issues/phase-04/S4-14-adversarial-suite.md) | Adversarial test suite |
| [S4-15](../issues/phase-04/S4-15-kill-switch-drill.md) | Kill-switch drill on testnet |
| [S4-17](../issues/phase-04/S4-17-risk-status-read.md) | Risk status and stop-verification reads, and the Risk Management page |
| [S4-18](../issues/phase-04/S4-18-positions-page.md) | Positions page from the reconciled positions read |
| [S4-19](../issues/phase-04/S4-19-phase-4-completion-report.md) | Phase 4 completion report with the kill-switch drill assessment |

## 18. Risks and unresolved decisions
- Fast markets can make losses exceed the floor (ADR-007); the expectation statement must say so.
- Strategy code shares a process with the trade key (ADR-003); compensated by the watchdog in Phase 6.
- O1, O4, O10 and O12 are Open.
- Scope is large: S4-08, S4-12 and S4-15 may slip into a second sprint.
