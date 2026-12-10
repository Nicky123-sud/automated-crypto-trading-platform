# Testing strategy

**Principle: a test result is only claimed if it ran and is quoted from its output.** Generated code is not evidence (CLAUDE.md).

## 1. Test layers

| Layer | Purpose | Tools | Where | Runs |
|---|---|---|---|---|
| Unit | Pure logic, every refusal path | pytest | `*/tests/` | Every commit (pre-commit runs lint and types; CI runs everything) |
| Property | Invariants over many inputs: risk ≤ budget, quantity is a step multiple, notional plus fees ≤ equity | Hypothesis | `libs/tradecore/tests` | CI |
| Known-answer | Financial formulas and metrics against worked examples | pytest | `test_sizing.py`, `test_metrics.py` | CI |
| Exhaustive | Every permission-flag combination (1,024) | pytest | `test_keycheck.py` | CI |
| Database | Migrations up and down, grants, halt guard, NUMERIC exactness | pytest + TimescaleDB service | `db/tests` (`REQUIRE_DB=1` in CI) | CI `database` |
| Stack | Compose health, halt persistence, guard refuses live, M18 trace | docker compose | `ci.yml` `stack` | CI |
| Contract | API schemas, the risk approval contract | pytest, OpenAPI snapshot | `api/`, `risk/` | CI (Phase 2+) |
| End-to-end | Owner flows in the browser | Playwright | `web/` | CI `e2e` (Phase 2+) |
| Testnet integration | Partial fills, duplicates, restart mid-order, stops | pytest plus harness | Owner's machine (HTTP 451 to CI) | Per issue, evidence recorded |
| Adversarial | Attacker goals fail | pytest | `tests/adversarial` | CI (Phase 4+) |
| Chaos | Failure injection, recovery | scripts | `tests/chaos` | Phase 7 |
| Drills | Kill switch, watchdog, restore | harness | reports in `docs/reports/` | Phases 4, 6, 7, then monthly |
| Strategy validation | G1/G2 gates with realism costs | `backtest/` | private store plus a redacted summary | Phase 3+ |

## 2. Coverage gates
- `libs/tradecore`: **95%** (`fail_under = 95`, branch coverage). Active.
- Risk service: at least **80%**, with a 95% target on financial calculations (Phase 4; added to the CI gate when `risk/` exists).
- `engine/strategy/base.py`: **95%**, statement plus branch, measured inside the pinned Freqtrade image by the CI `stack` job (`coverage report --include='*/engine/strategy/base.py' --fail-under=95`; TD-05). The host `quality` job keeps omitting it, because `freqtrade` is importable only in the image.
- `engine/downloader`: reported by the host `pytest --cov` run under the 95% gate (TD-01).
- Every new package declares its gate when it is created.

## 3. Mandatory test types by area
- **Risk and sizing:** boundaries at limit −ε, limit, limit +ε (1.99 / 2.00 / 2.01%); property tests; fail-closed paths; exits never blocked.
- **Execution:** duplicate request leaves one order; restart mid-order reconciles to one; partial fill; rate limit; production host refused.
- **Halt:** survives restarts and redeploys; only the Owner clears it.
- **Auth:** permission matrix for every route × role; lockout; replay.
- **ML:** lookahead, scaler leakage, filter monotonicity, deliberately worse model refused.

## 4. Strategy validation (SDLC document section 7.2, amended)
- At least 3 years of data, including the 2022 bear market and a sideways period.
- Realism layer at 1× and 2× costs.
- At least 5 walk-forward windows; parameter stability; deflated Sharpe ratio; Monte Carlo drawdown.
- Baselines: hold cash and buy-and-hold BTC. The full metric set; win rate is never shown alone.
- Gates G1 and G2 in [ACCEPTANCE_CRITERIA.md](../project/ACCEPTANCE_CRITERIA.md).

**The runner (S3-04).** One command, `python -m backtest.run`, does a full backtest:
- It reads gapless candles from the local `candles` table; any gap refuses the run.
- It runs Freqtrade inside the pinned image with `--network none`. The dry-run guard runs first. Market metadata comes from the committed public `exchangeInfo` snapshot in `backtest/markets/`, the same one the re-fill takes its exchange rules from.
- It re-fills every intent with the pessimistic rules at 1× and 2× costs. `NoCost` is refused.
- It computes the full metric set at each cost level, with both baselines and splits by pair and by regime label.
- It writes the JSON and Markdown report to the research store, and the JSON gets a `research_runs` row.
- Its standard output is a redacted summary only: strategy, verdict, inputs hash and report address.

The inputs hash covers the candles, the strategy source, the config, the cost files, the market snapshot, the period and the code commit. The same inputs give the same hash and a byte-identical report. The runner's verdict is taken at 2× costs and is not a gate assessment.

Tests: `backtest/tests/test_runner.py` (synthetic, no Docker) and `test_runner_db.py` (catalog, CI database). The run against the pinned image is local evidence for each PR.

## 5. Rules
- Never skip, delete or weaken a failing test to get green. Fix the code, or record the failure and keep the issue open.
- A skipped test must say why (as the database tests do locally) and be forced on in CI.
- Tests use synthetic or public data only; never real balances or keys.
- Each security control gets a test that fails when the control is removed.
