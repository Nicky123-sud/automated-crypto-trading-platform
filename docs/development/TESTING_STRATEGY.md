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
| Look and accessibility | Every page, with made-up answers: screenshots of login, Overview, Orders and backtests (both themes, four widths, four states; at most 0.1% of the pixels may differ), axe, the keyboard alone, no sideways scrolling from 320 to 1440 px | Playwright, `@axe-core/playwright` | `web/e2e/matrix/`; people check the rest with [ACCESSIBILITY_CHECKLIST.md](ACCESSIBILITY_CHECKLIST.md) | CI `e2e` |
| Practice trade, signal to screen | The real dry-run bot, risk service, feed, API and dashboard on a made-up market; books, bot and screens must agree (#335 Part A) | `risk/e2e/practice_run.py --screens`, Playwright | `risk/e2e/`, `web/e2e-practice/` | CI `practice-e2e` |
| Practice trade, failures | The risk service, price feed, bot and database each killed at five steps of a trade; no order twice or lost (#335) | `risk/e2e/practice_recovery.py` | `risk/e2e/` | CI `practice-failures`, by `afrikafx practice-test` |
| Practice trade, refusals | Orders filled in parts and every limit, each case once more with its check switched off, which must be noticed (#335) | `risk/e2e/practice_refusals.py` | `risk/e2e/` | CI `practice-failures`, by `afrikafx practice-test` |
| Testnet integration | Partial fills, duplicates, restart mid-order, stops | pytest plus harness | Owner's machine (HTTP 451 to CI) | Per issue, evidence recorded |
| Adversarial | Attacker goals fail | pytest | Part A (S4-14): `risk/tests/test_adversarial_*.py`; Part B: `tests/adversarial` | CI (Phase 4+; Part A in the risk-service step) |
| Chaos | Failure injection, recovery: C1 (database restart during a halt) and C2 (Redis gone for a minute) passed a trial and wait for the run on the owner's computer | scripts on a throwaway stack | `tests/chaos`; its safeguards, and that each scenario can fail: `engine/tests/test_chaos_safeguards.py` | The scenarios only on the owner's computer, never in CI (A69); the safeguard tests in CI. The rest: Phase 7 |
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
- It reads gapless candles from the local `candles` table; any gap refuses the run, except one that equals an entry of `backtest.halts` exactly (TD-76).
- It runs Freqtrade inside the pinned image with `--network none`. The dry-run guard runs first. Market metadata comes from the committed public `exchangeInfo` snapshot in `backtest/markets/`, the same one the re-fill takes its exchange rules from. The default is the newest snapshot (28 Dec 2026); the report names the file and each pair's price step. One snapshot is used for the whole period: on 28 Dec 2026 BNB/USDT's step was 0.1 and no longer 0.01, so runs over older months round BNB prices more coarsely than the exchange did then, which weighs more where BNB was cheap. The snapshot of 9 Dec 2026 stays for older reports (`--markets`).
- It re-fills every intent with the pessimistic rules at 1× and 2× costs. `NoCost` is refused.
- It computes the full metric set at each cost level, with both baselines and splits by pair and by regime label.
- It writes the JSON and Markdown report to the research store, and the JSON gets a `research_runs` row.
- Its standard output is a redacted summary only: strategy, verdict, inputs hash and report address.

The inputs hash covers the candles, the strategy source, the config, the cost files, the market snapshot, the period and the code commit. The same inputs give the same hash and a byte-identical report. The runner's verdict is taken at 2× costs and is not a gate assessment.

Tests: `backtest/tests/test_runner.py` (synthetic, no Docker) and `test_runner_db.py` (catalog, CI database). The run against the pinned image is local evidence for each PR.

**The hour Binance never traded (TD-76).** `backtest/tests/test_halts.py` proves that the named candles of 24 March 2023 pass, and that one candle more or less, another hour, another pair or another candle size refuses the run. It also checks the entries around the hour, a stop passed in it, the slippage after it, the equity, the daily pause and both reports. In the pinned Freqtrade, `engine/strategy/container_tests/test_missing_candle.py` proves that neither candidate asks for an entry on the flat candle Freqtrade adds by itself.

**The daily pause (TD-71).** `backtest.daily_pause` refuses entries for the rest of the UTC day after a 2% loss, in the runner and in the walk-forward. The rule is `tradecore.dayloss`, which the risk service uses too. `backtest/tests/test_daily_pause.py` gives the same made-up accounts to `riskengine.pipeline` and expects the same answer: at, under and over 2%, across midnight, and for 150 generated accounts.

**Walk-forward and G2 (S3-05).** `backtest.walkforward.run` evaluates a strategy, seen as an intent source, over at least 5 rolling windows. In each window it tries every variant of a grid of at most 3 tuned parameters in sample. It picks the variant with the highest in-sample equity change at 1× costs, then tests that variant on the next period at 1× and 2× costs through the same realism layer. The standard library and `Decimal` only, with no NumPy or pandas (owner, 10 Dec 2026).
- **No leakage.** In-sample and out-of-sample periods never overlap. A source is handed only its period's candles, plus a warm-up before it, and never a candle at or after the period's end. An intent at or after the end is refused.
- **Look-ahead check.** Each out-of-sample run is repeated on the period cut short. If the entries before a cut change, the source looked ahead. Its window is void: it counts as unprofitable and is left out of the statistics. The comparison leaves out the last candle before the cut, because an honest entry there fills on the next candle, which the shortened run does not have.
- **Statistics.** Parameter stability flags any jump of more than one grid step. The deflated Sharpe ratio (`backtest.dsr`) is taken on the combined out-of-sample returns against every variant tried, counted automatically. The Monte Carlo (`backtest.montecarlo`) gives the 95th-percentile drawdown over 10,000 bootstrap resamples of trade order, with a recorded seed.
- **Verdict.** `backtest.verdict.g2` applies the G2 criteria unchanged, at both cost levels: at least 5 windows, profitable in more than half, stable parameters, the deflated Sharpe ratio reported, the Monte Carlo drawdown below the approved 10%, and no look-ahead. A fail is a valid result.
- **Per pair (ADR-013).** `backtest.verdict.g2_by_pair` and `backtest.g1.g1_by_pair` apply the gate's own criteria, unchanged, to each pair's own trades of the run, on the whole starting balance. Both reports show two verdicts per pair (`backtest.pairs`): on its own trades, and with the whole run, which passes only if the whole run passes too. They name each criterion that was not met. Which of the two decides is proposed (with the whole run) and OWNER DECISION REQUIRED. The settings are still chosen on all pairs together, and the verdict of the whole run is as before.
- **The edge before costs (ADR-019 question 6).** The report holds every out-of-sample trade and the plain average of their results before fee, spread and slippage, as a fraction of the amount bought, for the run and for each pair. A trade still open at the end of a window is not in the average; the report counts it per window (`open_at_end`).
- **What was tested (ADR-019).** The report names the candle size, the pairs, the commit and `tradecore.strategycode`'s hash of the strategy file, all of `engine/strategy`, all of `tradecore` and the pinned Freqtrade image. A change to any of these files is a different hash.
- **Privacy.** The full report holds the best parameters per window and goes to the private research store only (A32). `walkforward.summary` keeps the verdict and reasons; those name criteria and window counts, never a value.

Tests: `test_dsr.py` checks the paper's example (SR₀ 0.1132 a day, DSR 0.9004) and the normal CDF and its inverse. `test_montecarlo.py` covers fixed-seed determinism and the nearest-rank percentile. `test_walkforward.py` covers windows, sources never handed later candles, the future-peeking dummy (it looks perfect until it is caught and voided) and an end-to-end pass. `test_verdict.py` covers each criterion at its boundaries: 3 of 5 and 3 of 6 windows, a drawdown of 9.99% and of exactly 10%.

**The G1 verdict (S3-12).** `backtest.g1.g1(report, daily_closes)` applies the G1 criteria unchanged, at the cost level each one names:
- **data:** at least 3 years, the whole of 2022, at least one sideways period, and no missing day;
- **at ADR-005 costs (`x1`):** a profit factor above 1.2, a maximum drawdown below 10%, and 100 or more trades;
- **at doubled costs (`x2`):** a net PnL above 0;
- **both levels:** the full metric set.

A value that cannot be read fails its criterion; it never passes by default. The reasons name criteria and counts only. The sideways rule (at least 60 days within a 20% band of daily closes) is a proposal and OWNER DECISION REQUIRED. Tests (`test_g1.py`) sit at, just under and just over every threshold: 1.2, 10%, 100 trades, three years less one day, the whole of 2022, one missing day, the band and length boundaries, and 29 February.

**A Freqtrade strategy through the walk-forward (S3-06).** `python -m backtest.walkforward_run` runs one Freqtrade backtest per window and variant in the pinned image, with `--network none` and the guard first (`backtest.freqtrade_source`). Each variant reaches Freqtrade as its parameter file, written next to the strategy in a temporary work directory that is deleted after the call. The command writes the full report to the research store with a `walk_forward` catalog row, and prints only the redacted summary. A strategy's own tests run inside the pinned image (`engine/strategy/container_tests/`), because pandas and Freqtrade exist only there. For `TrendEmaRsi` they cover: entries only on closed candles after the cross; a stop on every signal and nowhere else; adding later candles never changes an earlier signal; at most 3 tuned parameters; and a parameter file that sets them.

## 5. Rules
- Never skip, delete or weaken a failing test to get green. Fix the code, or record the failure and keep the issue open.
- A skipped test must say why (as the database tests do locally) and be forced on in CI.
- Tests use synthetic or public data only; never real balances or keys.
- Each security control gets a test that fails when the control is removed.

**Time and shared state in auth tests (TD-28, #232).** A test that writes `login_attempts` rows uses the database's `now()`, the clock the throttle reads, and its own client addresses (`fresh_address()`). Fixed addresses shared between tests let one test's failures count against another under the per-address rule, and let tests share Redis request windows, because every client's fake clock starts at the same instant. Never widen a bound to make such a test pass.

**Research regime classifier (S5-09 Part A, #82).** `backtest.regime.classify` labels each day `trend`, `range`, `sideways` or `unknown` from daily closes up to that day only. Its sideways test is `g1.within_sideways_band`, the same function the G1 evaluator uses, so the two can never disagree. Tests: a prefix test (the label at t is the same on the data up to t as on the full series, 300 generated series), exact boundaries at the 20% band and at the net-move threshold, and `unknown` for a short, gapped, repeated or out-of-order window. It feeds no strategy, gate or order.
