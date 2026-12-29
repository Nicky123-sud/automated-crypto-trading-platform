# Phase 4 completion report: risk and execution (S4-19, #299)

**DRAFT, 29 December 2026. Verdict today: AWAITING. The phase is not complete and nobody has signed it.**

| Item | Value |
|---|---|
| State read | GitHub and `main` at `e514ee53`, 29 Dec 2026, about 19:25 UTC. Section 3 has the numbers of `main` at `5122226b`, that morning |
| Written by | Claude Code (cloud session). It is not an independent review |
| Basis | [PHASE_04_RISK_EXECUTION.md](../roadmap/phases/PHASE_04_RISK_EXECUTION.md), [ACCEPTANCE_CRITERIA.md](../project/ACCEPTANCE_CRITERIA.md) sections 2 and 4, and the GitHub milestone |
| Replaces | Nothing. [phase-04-status.md](phase-04-status.md) stays as the status of 24 Dec 2026 |

Labels: **VERIFIED** means looked up for this report in the code, in a CI log or on GitHub. **NOT VERIFIED** means that no record was found. Approving this phase would never allow live trading, real money or testnet orders.

## 1. Verdict and reasons

Of 58 issues in the milestone, 38 are closed and 20 are open. One of the 20 is this report. In **practice mode**, with simulated money, the risk checks work end to end with the real bot. The verdict is **awaiting**, because the exit criteria are about the exchange testnet, and nothing has run there:

1. the kill-switch drill (#73) has not been run, and the ladder it tests (#66) is not built;
2. no record shows an order placed on the testnet: every such run needs the owner's testnet key and their word for that run;
3. the permission gate has no approved thresholds (#64) and the stop distance no approved limits (#425). So the real risk service refuses every entry today, also in practice mode. The end-to-end runs use a version for tests only, which passes the gate's thresholds and carries made-up stop limits;
4. nineteen issues besides this report are open (section 4), and the owner has not formally deferred any of them past the end of this phase.

It is not a fail: no exit criterion was tested and missed.

## 2. Exit criteria

| Criterion | State | Evidence, or what is missing |
|---|---|---|
| Risk tests pass with coverage met (risk 80%, financial 95%) | **Met (VERIFIED)** | Section 3: risk 98.86%, `tradecore` 99.41%, ledger 98.54% |
| Boundary tests at 1.99 / 2.00 / 2.01% daily loss | **Met (VERIFIED)** | `risk/tests/test_daily_loss.py` |
| Boundary tests at the floor | **Met (VERIFIED)** | `risk/tests/test_adversarial_db.py::test_the_floor_holds_at_full_precision`: at 9,000 and just below it, for a start of 10,000 |
| Testnet: duplicate request gives one order | **Not run** | The test exists (`engine/tests/test_testnet_orders.py`) and is skipped without the owner's key. With a simulated exchange it passes |
| Testnet: restart in the middle of an order | **Not run** | As above |
| Testnet: partial fill | **Not run** | The test exists since #474: it buys a little more than the best offer. It is skipped without the owner's key, and when that offer is too large for its limit of 36 USDT of testnet money. Partial fills are tested with a simulated exchange, and in practice mode |
| Every entry has a resting stop on the exchange | **Not met** | #69 waits for the owner's M19 probe (#12). In practice mode the bot's simulated stops are checked and a missing one raises an alert |
| Risk service down: entries refused, exits still possible | **Met in practice mode (VERIFIED)** | `practice recovery` job: the risk service is killed at 5 steps of a trade |
| Signal to order under 2 seconds (NFR-02) | **NOT VERIFIED** | No measurement was found. S4-09's entry in the progress register says the same |
| A trade can be traced back to its signal, approval and configuration (NFR-06) | Partly met | The query exists (`v_order_trace`, PR #309). No application role may read it yet. The Trading signals page shows a signal with its order |
| Kill-switch drill | **Not run** | #73. Section 4 of the acceptance criteria, as changed by decision A53 |
| All S4 issues closed | **Not met** | Section 4 |
| O4 decided | **Met** | Option B, decision A53 |
| The owner approves the next phase | Given early | A37 allows development of later phases. It does not close this phase |

### The kill-switch drill, criterion by criterion

| Criterion (ACCEPTANCE_CRITERIA section 4, A53) | On the testnet | What CI shows today, with a simulated exchange or practice mode |
|---|---|---|
| Halt written within 5 s | Not run | Halts are written and persist; the time is not measured |
| Every open entry cancelled and its end verified within 10 s | Not run | A halt cancels a waiting practice entry (1 s in this run) |
| Confirmed stops stay in place; no automatic sale | Not run | Cancel on halt touches buy orders only (`db/tests/test_halt_cancel.py`). The rest is #66, not built |
| First alert within 60 s | Not run | A killed bot raised its first alert after 47 s in this run, in the platform's own list. Telegram stays off until the owner configures it |
| Crash feed, frozen exchange, partial fills | Not run | Killed services and partial fills run in practice mode; a frozen exchange does not |
| The halt survives a restart; only the owner clears it, with their key | Not run | `db/tests/test_halt.py`, `api/tests/halt/test_halt_routes.py` |

## 3. Results from one complete CI run

[Run 52479688226](https://github.com/Nicky123-sud/automated-crypto-trading-platform/actions/runs/52479688226) of PR #474, 29 Dec 2026. The files of its head (`bf5a6606`) and of `main` at `5122226b` are identical (`git diff` is empty). Every job succeeded. The numbers below are copied from its logs.

| Check | Result |
|---|---|
| Risk service tests | 1,097 passed; coverage 98.86% (gate 80%) |
| Shared, engine and governance tests | 5,120 passed, 79 skipped; `tradecore` coverage 99.41% (gate 95%). Five of the skipped tests place testnet orders and run only on the owner's machine |
| Ledger tests | 63 passed; coverage 98.54% (gate 95%) |
| Database tests | 1,134 passed |
| Practice end to end | 81 checks passed: real dry-run bot, risk service, price feed and dashboard. Among them the 2% daily loss, the 60% cap, cancel on halt, and a killed bot |
| Practice refusals | 29 of 29 cases passed. 14 check a limit or a rule; 15 switch one control off and prove that the test then fails |
| Practice recovery | 20 of 20 cases passed: risk service, price feed, bot and database, each killed at 5 steps of a trade |
| Container health and dry-run guard | Passed |
| Trivy | 0 fixable critical or high findings in each of our 7 images; 13 in the third-party Freqtrade image |

All of this is simulated money. The prices in these runs are made up, so they show that the controls work, not that a strategy earns anything.

## 4. What is open, and who can close it

"Defer" here means past the end of this phase. Nothing in this table may be skipped before real capital: A7 asks for kill-switch and watchdog tests, and G3 asks for the drill.

### Waiting for a testnet run by the owner

| Issue | What exactly is missing | Who | Can the owner defer it? |
|---|---|---|---|
| #73 kill-switch drill | #66 and #69 first, then the drill and its written result | The owner runs it and records it | Not without changing the exit criterion |
| #69 stop on the exchange | The M19 probe (#12) with a testnet key, then the code | The owner starts the probe; then Claude builds | Not without changing the exit criterion |
| #66 L3 ladder | The code. It needs #69's result. Today equity at the floor refuses entries; it does not raise L3, and the owner's button raises L2 | Claude, after #69 | No: the drill tests it |
| #68 order lifecycle | The run of the five testnet tests, one of which forces a partial fill | The owner runs them | Not without changing the exit criterion |
| #67 and #217 risk client and halt check | An entry refused while halted, on the testnet. The testnet path of the bot (#329) does not exist yet | Claude builds #329 after its ADR is approved; the owner runs it | Yes. Practice mode covers the same code |
| #235 cancel on halt | A testnet test (not written) and its run. In practice mode the cancel is wired and tested | Claude writes it; the owner runs it | Yes, into the drill #73 |
| #70 reconciler | Part B: is a stop there for each position, the schedule for testnet accounts, and a run with a planted difference | Claude after #69; the owner runs it | No: the drill reconciles |
| #326 and #327 balances and worker | The testnet parts. The practice parts are merged and tested | Claude, once the owner authorises them | Yes, together with #329 |
| #329 testnet mode of the bot | An ADR approved in writing, then the code | Claude writes the ADR; the owner approves | Yes, but then the bot itself is not tested on the testnet in this phase |
| #330 one bot per account | #329 first | Claude | Yes, until a second person trades |

### Waiting for the owner's choice

| Issue | What exactly is missing | Who | Can the owner defer it? |
|---|---|---|---|
| #64 permission gate, Part B | The threshold values. The owner wants the calibration and the backtests first (A70) | The laptop's runs, then the owner | Yes, but until then every real entry is refused |
| #426 inputs of the gate | The market inputs are merged. The owner chose the rules for the strategy test, the pause, the edge, the market types, the settings a passed test stands for and when a pair has passed on 29 Dec 2026 (A78, A83, A84). Their code is merged (PRs #482, #484, #486, #489, #497, #501), and nothing fills the market types yet. Still open: the trading cost ([ADR-019](../adr/ADR-019-permission-gate-inputs.md) question 2) and the sideways rule (#223) | The owner, then Claude | As #64 |
| #425 stop distance | A smallest and a largest value, after the strategy runs of #424 | The owner | Yes, but until then every real entry is refused |
| #71 capital ledger, Part B | The split ratio (O1), and before it: no instruction while halted, sweeps known to the loss checks, a way to record deposits | Claude for the three rules; the owner for the ratio | Yes. A70 keeps the ratio unset, and no instruction is made meanwhile |

### Work without a choice

| Issue | What exactly is missing | Who | Can the owner defer it? |
|---|---|---|---|
| #480 losses for each strategy | With two strategies on one account, neither one's losses can be told apart, so the gate refuses. A bot runs only one strategy today (ADR-018) | Claude, once it is needed | Yes |
| #72 adversarial suite | Three parts are merged. Missing: tests for #66, #69 and #70 Part B once they exist, and the separate required CI job the ticket asks for (the tests run inside other required jobs). The nine goals were not compared one by one for this report: NOT VERIFIED | Claude | The part for #66 and #69 follows them |
| #452 next Freqtrade release | A release after 2026.11. PyPI showed none on 29 Dec 2026 | Claude, when it exists | Yes. The owner accepted the 13 findings only until that release |

## 5. Decisions still marked provisional

ADR-003 (separate risk service), ADR-007 (kill switch), ADR-008 (permission gate), ADR-009 (entry paths), ADR-010 (stop orders) and ADR-011 (exchange as the source of truth) say "Provisional" in their files, although the code follows them. ADR-010 cannot be settled before the M19 probe. The owner can approve the others in writing with this report, or keep them provisional.

## 6. Security and limits of this report

- The Freqtrade image has 13 fixable findings; the owner accepted them until its next release (#378).
- This is a public report. It describes no weakness that is not yet fixed: those go through the private way in [SECURITY.md](../../SECURITY.md). So it does not claim that the phase has no open defect.
- The code was written and reviewed by the same kind of AI. The external review (A7, O7) has not happened.
- Known gaps of the practice tests are listed in [ADR-017](../adr/ADR-017-practice-account-books.md), "Not tested yet".
- Not every closed ticket was compared again with every one of its criteria. Section 7 shows where each one's evidence is.

## 7. Every ticket

The commit is the one on `main`. The last column names the test files that changed most in that work and exist on `main`; the tests ran in section 3's run.

| Ticket | Issue | Title | State | PR and commit | Evidence |
|---|---|---|---|---|---|
| S4-01 | [#59](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/59) | ADR-011: exchange as source of truth; reconciliation model | Closed 2026-12-07 | [#151](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/151) `399e6ef` | Document only: [ADR-011](../adr/ADR-011-source-of-truth.md) |
| S4-02 | [#60](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/60) | Risk service skeleton and approval contract (fail closed) | Closed 2026-12-10 | [#190](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/190) `86096c5` | `risk/tests/test_risk_service_db.py`, `risk/tests/test_risk_contract.py`, `db/tests/test_risk_service.py` |
| S4-03 | [#61](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/61) | Equity, start-of-day snapshot and capital floor | Closed 2026-12-10 | [#200](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/200) `14058f8` | `risk/tests/test_equity_capital.py`, `db/tests/test_equity_capital.py`, `risk/tests/test_risk_service_db.py` |
| S4-04 | [#62](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/62) | Pre-trade checks: sizing, exposure caps, stop validation | Closed 2026-12-24 | [#237](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/237) `1eddd46`, [#338](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/338) `96b2566` | `risk/tests/test_pre_trade.py`, `risk/tests/test_exposure_caps.py`, `libs/tradecore/tests/test_config.py` |
| S4-05 | [#63](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/63) | Daily loss limit and L1 pause | Closed 2026-12-10 | [#203](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/203) `c9a1e39` | `db/tests/test_daily_loss.py`, `risk/tests/test_daily_loss.py`, `risk/tests/test_risk_service_db.py` |
| S4-06 | [#64](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/64) | Trade-permission gate and "not trading because" | **Open** | [#311](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/311) `0945660` | `risk/tests/test_permission_gate.py`, `db/tests/test_not_trading_because.py`, `web/src/features/gate/NotTrading.test.tsx` |
| S4-07 | [#65](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/65) | Persistent halt, L2, Owner-only clear | Closed 2026-12-10 | [#193](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/193) `732f5f0` | `db/tests/test_halt.py`, `api/tests/halt/test_halt_routes.py`, `risk/tests/test_risk_service_db.py` |
| S4-08 | [#66](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/66) | L3 kill switch exit ladder (ADR-007, O4) | **Open** | None | None yet |
| S4-09 | [#67](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/67) | Freqtrade risk client: fail-closed approval, stake from approval, halt re-check before send | **Open** | [#264](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/264) `94d8baf` | `engine/tests/test_risk_http.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py`, `risk/tests/test_halt_check.py` |
| S4-10 | [#68](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/68) | Order lifecycle, deterministic IDs, retries, partial fills | **Open** | [#219](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/219) `1303026` | `engine/tests/test_execution.py`, `db/tests/test_order_lifecycle.py`, `db/tests/test_orders.py` |
| S4-11 | [#69](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/69) | Exchange-side stop on every entry | **Open** | None | None yet |
| S4-12 | [#70](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/70) | Reconciler and order trace | **Open** | [#309](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/309) `fcce185` | `db/tests/test_reconciliation.py`, `engine/tests/test_reconcile.py`, `risk/tests/test_reconciliation_gate.py` |
| S4-13 | [#71](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/71) | Capital ledger and profit-split instruction | **Open** | [#317](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/317) `c2bd319`, [#455](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/455) `e8158d3` | `db/tests/test_capital_ledger.py`, `engine/tests/test_ledger.py`, `api/tests/risk_read/test_capital_routes.py` |
| S4-14 | [#72](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/72) | Adversarial test suite | **Open** | [#244](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/244) `7633d66`, [#272](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/272) `6e295ac`, [#312](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/312) `6c544cf`, [#374](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/374) `78d6f48` | `risk/tests/test_adversarial_db.py`, `risk/tests/test_adversarial_auth.py`, `engine/tests/test_adversarial_part_b.py` |
| S4-15 | [#73](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/73) | Kill-switch drill on testnet | **Open** | None | None yet |
| TD-17 | [#191](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/191) | Authenticate callers of the risk service before it can approve anything | Closed 2026-12-09 | [#194](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/194) `e20f186` | `risk/tests/test_risk_auth.py`, `risk/tests/test_risk_service_db.py`, `risk/tests/test_risk_contract.py` |
| TD-18 | [#214](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/214) | Refuse an oversized request body before reading it | Closed 2026-12-24 | [#225](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/225) `8a66874` | `risk/tests/test_risk_hardening.py`, `risk/tests/test_risk_service_db.py`, `risk/tests/test_risk_contract.py` |
| TD-19 | [#215](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/215) | A `request_id_reuse` refusal carries no approval id | Closed 2026-12-10 | [#225](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/225) `8a66874` | `risk/tests/test_risk_hardening.py`, `risk/tests/test_risk_service_db.py`, `risk/tests/test_risk_contract.py` |
| TD-20 | [#216](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/216) | Rotation procedure for `RISK_SERVICE_KEY` (before S4-09) | Closed 2026-12-10 | [#225](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/225) `8a66874` | `risk/tests/test_risk_hardening.py`, `risk/tests/test_risk_service_db.py`, `risk/tests/test_risk_contract.py` |
| TD-21 | [#217](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/217) | S4-09 re-checks the halt immediately before sending any entry order | **Open** | [#264](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/264) `94d8baf` | `engine/tests/test_risk_http.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py`, `risk/tests/test_halt_check.py` |
| S4-16 | [#234](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/234) | Orders and fills view (read-only) | Closed 2026-12-27 | [#265](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/265) `d51f879`, [#271](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/271) `8d8043a`, [#274](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/274) `b0ef7e9` | `api/tests/orders/test_orders_routes.py`, `web/src/features/orders/Orders.test.tsx`, `db/tests/test_orders.py` |
| S4-07b | [#235](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/235) | Cancel open entry orders on halt | **Open** | [#316](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/316) `5f3eab6` | `db/tests/test_halt_cancel.py` |
| TD-30 | [#245](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/245) | Approval contract: accept only the documented input notations | Closed 2026-12-14 | [#246](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/246) `cfd4221` | `risk/tests/test_contract_notations.py`, `risk/tests/test_contract_notations_db.py` |
| TD-33 | [#261](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/261) | Per-account risk-service caller keys (before a second account trades) | Closed 2026-12-24 | [#315](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/315) `2633add` | `risk/tests/test_caller_keys.py`, `risk/tests/test_caller_keys_db.py`, `db/tests/test_migrations.py` |
| TD-34 | [#262](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/262) | A parser recursion error in the risk service is a malformed body, not an internal error | Closed 2026-12-14 | [#263](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/263) `08bf31a` | `risk/tests/test_contract_notations.py` |
| TD-35 | [#266](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/266) | Orders read API: column-level grant and cursor range check | Closed 2026-12-20 | [#310](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/310) `d9b9709` | `db/tests/test_orders.py`, `db/tests/test_migrations.py` |
| TD-36 | [#267](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/267) | Halt check: per-request nonce so an answer cannot be replayed | Closed 2026-12-24 | [#314](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/314) `619fba9` | `engine/tests/test_risk_http.py`, `risk/tests/test_halt_check.py`, `risk/tests/test_halt_check_db.py` |
| TD-37 | [#268](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/268) | Refuse an entry whose confirm rate is above the approved entry price | Closed 2026-12-26 | [#389](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/389) `eaf6421` | `engine/tests/test_risk_http.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py`, `risk/tests/test_risk_contract.py` |
| S4-17 | [#297](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/297) | Risk status and stop-verification reads, and the Risk Management page | Closed 2026-12-27 | [#419](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/419) `969e72f` | `api/tests/risk_read/test_risk_routes.py`, `web/src/features/risk/Risk.test.tsx`, `risk/tests/test_risk_read_db.py` |
| S4-18 | [#298](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/298) | Positions page from the reconciled positions read | Closed 2026-12-27 | [#419](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/419) `969e72f` | `api/tests/risk_read/test_risk_routes.py`, `web/src/features/risk/Risk.test.tsx`, `risk/tests/test_risk_read_db.py` |
| S4-19 | [#299](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/299) | Phase 4 completion report with the kill-switch drill assessment | **Open** | None | This report |
| TD-38 | [#318](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/318) | Risk-service caller keys: compose wiring, account status in single-key mode, refusal counters | Closed 2026-12-26 | [#356](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/356) `c3a6334` | `risk/tests/test_compose_caller_keys.py`, `risk/tests/test_caller_keys.py`, `risk/tests/test_risk_service_db.py` |
| TD-39 | [#319](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/319) | Cancel on halt: unreadable numbers, a filled order with no trades, orders never sent | Closed 2026-12-25 | [#354](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/354) `7df6703` | `db/tests/test_halt_cancel.py`, `engine/tests/test_execution.py` |
| S4-20 | [#325](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/325) | ADR: how equity, reconciliation and order records work for a dry-run account | Closed 2026-12-27 | [#341](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/341) `2e81675`, [#430](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/430) `02fab14` | `risk/tests/test_practice_db.py`, `risk/e2e/practice_run.py`, `engine/tests/test_practicefeed.py` |
| S4-21 | [#326](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/326) | Balance and equity feed: write the snapshots the risk service needs | **Open** | [#341](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/341) `2e81675` | `risk/tests/test_practice_db.py`, `risk/e2e/practice_run.py`, `engine/tests/test_practicefeed.py` |
| S4-22 | [#327](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/327) | Trading worker: run the reconciler, order recording, halt cancel and weekly ledger | **Open** | [#346](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/346) `a85b0fa` | `risk/tests/test_practice_orders_db.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py`, `api/tests/orders/test_orders_routes.py` |
| S4-23 | [#328](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/328) | The bot runs only the approved strategy configuration, and starts deliberately | Closed 2026-12-25 | [#358](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/358) `12d4fdf` | `risk/tests/test_configuration_db.py`, `engine/tests/test_launcher.py`, `risk/e2e/practice_run.py` |
| S4-24 | [#329](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/329) | Testnet execution mode for Freqtrade, behind the guard | **Open** | None | None yet |
| S4-25 | [#330](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/330) | One isolated bot, worker and key per account | **Open** | None | None yet |
| S4-26 | [#331](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/331) | Record every trading signal and show it | Closed 2026-12-27 | [#413](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/413) `4f8a524`, [#404](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/404) `ac593c0` | `risk/tests/test_practice_signals_db.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py`, `web/src/features/signals/Signals.test.tsx` |
| TD-42 | [#344](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/344) | Practice account books: recovery after a lost approval, price checks and a separate role | Closed 2026-12-25 | [#379](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/379) `ce64b74` | `risk/tests/test_practice_db.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py`, `risk/tests/test_practice_orders_db.py` |
| TD-44 | [#349](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/349) | Close a trade at once when the price has already passed its approved stop | Closed 2026-12-25 | [#350](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/350) `03deed0` | `engine/strategy/container_tests/test_base_in_freqtrade.py`, `risk/e2e/practice_run.py` |
| TD-45 | [#351](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/351) | Send the practice bot's order list again when the books ignored it | Closed 2026-12-25 | [#379](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/379) `ce64b74` | `risk/tests/test_practice_db.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py`, `risk/tests/test_practice_orders_db.py` |
| TD-47 | [#359](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/359) | An accepted order whose answer cannot be read is unknown, not rejected | Closed 2026-12-25 | [#362](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/362) `a6dabc3` | `engine/tests/test_execution.py`, `db/tests/test_order_lifecycle.py` |
| TD-48 | [#360](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/360) | Withdraw an approved strategy configuration | Closed 2026-12-25 | [#376](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/376) `4b1097b` | `db/tests/test_strategy_config.py`, `api/tests/strategies/test_strategy_routes.py`, `risk/e2e/practice_run.py` |
| TD-49 | [#361](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/361) | Name the candle size in a strategy approval | Closed 2026-12-25 | [#376](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/376) `4b1097b` | `db/tests/test_strategy_config.py`, `api/tests/strategies/test_strategy_routes.py`, `risk/e2e/practice_run.py` |
| TD-50 | [#364](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/364) | Never send an order twice after a timeout | Closed 2026-12-25 | [#377](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/377) `cf91c44` | `db/tests/test_order_lifecycle.py`, `engine/tests/test_execution.py` |
| TD-51 | [#366](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/366) | Record an exit order that the bot places and cancels within one loop | Closed 2026-12-25 | [#367](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/367) `63f78eb` | `risk/tests/test_practice_orders_db.py`, `risk/e2e/practice_run.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py` |
| TD-53 | [#378](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/378) | Judge and reduce the known vulnerabilities in the Freqtrade image | Closed 2026-12-27 | [#433](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/433) `420ee05` | `risk/tests/test_compose_caller_keys.py`, `risk/e2e/practice_run.py` |
| TD-60 | [#400](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/400) | An approval that waited behind a withdrawal is never answered "approved" | Closed 2026-12-27 | [#416](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/416) `507f674` | `db/tests/test_strategy_config.py`, `db/tests/test_migrations.py` |
| TD-62 | [#420](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/420) | An entry right after a losing sale is judged on the equity from before it | Closed 2026-12-27 | [#421](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/421) `9616d0a` | `risk/tests/test_practice_db.py`, `risk/e2e/practice_run.py`, `risk/e2e/practice_screens.py` |
| S4-27 | [#425](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/425) | Smallest and largest allowed stop distance: approved values and where they are read | **Open** | None | None yet |
| S4-28 | [#426](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/426) | Give the permission gate its real inputs: the G2 pass, losses, regime, volatility, spread, depth, data age and edge | **Open** | [#438](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/438) `e53a2e1`, [#443](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/443) `b0052b8` | `risk/tests/test_market.py`, `risk/tests/test_market_inputs_db.py` |
| TD-67 | [#447](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/447) | An account can choose stricter risk limits than the platform | Closed 2026-12-29 | [#477](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/477) `7767438`, [#479](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/479) `7e7955f` | `db/tests/test_account_limits.py`, `risk/tests/test_account_limits_db.py`, `risk/e2e/practice_refusals.py` |
| TD-69 | [#449](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/449) | Notice when Binance changes the order rules of a pair | Closed 2026-12-29 | [#468](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/468) `4c1cf75` | `risk/tests/test_market_inputs_db.py`, `risk/tests/test_practice_db.py`, `risk/tests/test_exchange_rules.py` |
| TD-72 | [#452](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/452) | Move to the next Freqtrade release and look at the 13 accepted findings again | **Open** | None | None yet |
| TD-75 | [#462](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/462) | An approval the bot never used stops blocking its pair | Closed 2026-12-29 | [#483](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/483) `e613324` | `risk/tests/test_unused_approvals_db.py`, `engine/tests/test_risk_http.py` |
| TD-78 | [#480](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/480) | Two strategies on one account each count their own losses | **Open** | None | None yet |

## 8. What would turn this into a pass

1. The owner's testnet key on their own machine, and the M19 probe (#12).
2. #69, then #66, #70 Part B and the missing test of #235, built; then these and the five tests of #68 run on the testnet.
3. The kill-switch drill (#73) run by the owner, with every criterion of section 2 met.
4. The gate's thresholds (#64) approved, or deferred in writing.
5. Every other open issue closed, or deferred by the owner in writing, each by number.
6. NFR-02 measured.
7. This report brought up to date with a new complete CI run.

## 9. Owner sign-off

| | |
|---|---|
| Kill-switch drill: date, result, evidence | |
| Decision (pass, fail, or pass with these deferrals) | |
| Deferred issues, by number | |
| Name and date | |
