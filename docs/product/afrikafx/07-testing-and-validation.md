# 7. Testing and validation strategy

**Status: PROPOSAL.** Extends [TESTING_STRATEGY.md](../../development/TESTING_STRATEGY.md); its coverage gates stay:
risk engine >= 80%, financial calculations >= 95% (current CI: `riskengine` 99.24%, `tradecore` 99.09%, `backtest`
98.76%, `tradeapi` 96.29%, from the progress register). Tests are never skipped to get green; testnet tests never
run in CI (A46).

| Layer | What | Where | When | New for AfrikaFX |
|---|---|---|---|---|
| Unit | Pure functions, Decimal, boundaries (1.99 / 2.00 / 2.01%, floor at, above, below) | each package `tests/` | every PR | Allocation T-01 to T-11 (doc 05) |
| Financial known answers | Sizing, P&L, fees (USDT, base, BNB), allocation rounding | `libs/tradecore/tests`, `risk/tests` | every PR | Average cost and realised P&L |
| Property-based | Allocation lines sum to `D_eff`; `E_elig <= E`; `H` never decreases | `risk/tests` | every PR | Yes (Hypothesis is a new dependency: needs owner approval and a tooling-inventory entry; otherwise table-driven) |
| Database | Migrations round trip, grants, RLS, append-only, frozen hashes | `db/tests` (TimescaleDB container) | every PR | Allocation tables, cross-account T-14 |
| Integration | API to DB, risk service to DB, Freqtrade to risk service | `api/tests`, `risk/tests`, container tests | every PR | S4-09 callback with a stub service |
| Architecture | Strategies never import exchange code; import boundary for `place`/`amend` (ADR-014) | `engine/tests` | every PR | Boundary test |
| End-to-end | Login, step-up, Overview, halt controls; virtual authenticator | Playwright (PR #181) | every PR once #181 merges | Allocation and "not trading because" screens |
| Security | gitleaks, Bandit (all packages after TD-27), Semgrep, pip-audit, CodeQL, Trivy, ZAP | CI | every PR | — |
| Failure injection | Timeouts, 5xx, 429/418, unknown outcomes, restart mid-order, DB down, stale marks | `engine/tests`, S4-14 | every PR | Restart during an allocation run |
| Adversarial | Every bypass path closed (force entry, position adjustment, replacement) | S4-14 #72 | Phase 4 | Alloc confirmation by non-owner |
| Backtesting | Doubled costs, baselines, 3 pairs, 2022+ | `backtest/` | per candidate | — |
| Walk-forward and Monte Carlo | 5+ windows, DSR reported, 95th-percentile MC drawdown | `backtest/` | G2 | — |
| Paper trading | 4+ weeks, zero unhandled errors, O11 tolerances | S6-09 #91, S7-01 #93 | G3 | Weekly allocation dry runs on paper P&L (accounting only) |
| Testnet | Order lifecycle, stops, kill-switch drill; owner's machine and key only, each probe authorised | CO-8 / #12, #219 testnet tests, S4-15 #73 | owner-authorised runs | Sweep-confirmation reconcile on testnet balances |
| Chaos and reliability | Long-run restarts, outages | S7-02 #94 | Phase 7 | — |
| External | Code review (O7), pen test (O8) | S7-06, S7-07 | before G3 | Allocation and ledger in review scope |

Evidence rule: every claim of "passing" quotes the actual output or CI run; skipped tests are reported as skipped.
