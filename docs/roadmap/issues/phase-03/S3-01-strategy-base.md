# [S3-01] Strategy base class: signals only, ADR-009 guards

| Field | Value |
|---|---|
| ID | S3-01 |
| Phase | 3: Trading research and backtesting (research track, A29) |
| State | **IN REVIEW** in the research track (5 Dec 2026, draft PR from `feat/47-strategy-base`). Was READY from 5 Dec 2026. Refined to the full standard against `main` at `c641966` and the Freqtrade 2026.11 source |
| GitHub | #47 (published 3 Dec 2026, A25) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | A29 (research track approved), A31 (O15 decided), A32 (O16 decided: framework public, strategies private). No other ticket. No new dependency |
| Requirements | FR-10, ADR-001, ADR-003, ADR-009, NEW-6 (no floats in financial code) |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

| Item | Value |
|---|---|
| Branch | `feat/47-strategy-base` |
| Owner approvals | Before starting: none beyond the merge of the PR that marks this ticket READY. Before merging: a **detailed review** (trading engine and risk boundary) and the owner's merge. No testnet or order action of any kind |
| Files (hypotheses, checked against `main` at `c641966`) | New package `engine/strategy/`: `__init__.py`, `risk_client.py`, `guards.py`, `base.py`. Move `engine/user_data/strategies/no_signal_strategy.py` onto the base. New `engine/tests/test_strategy_risk_client.py`, `engine/tests/test_strategy_guards.py`, `engine/tests/test_strategy_imports.py`. New `engine/strategy/container_tests/test_base_in_freqtrade.py` (standard-library `unittest`, runs inside the pinned image). Edit `infra/compose/compose.yaml` (two read-only mounts and `PYTHONPATH`), `.github/workflows/ci.yml` (`stack` job: one new step), `.pre-commit-config.yaml` (no-float scan adds the two pure modules), `pyproject.toml` (mypy file list and coverage source if needed) |
| Facts from the code that shape this ticket | (1) Freqtrade is **not** a uv dependency; it exists only in the pinned image `freqtradeorg/freqtrade:2026.11@sha256:a12ed0f7…`. So anything that imports `freqtrade` is tested inside that image. (2) `tradecore` refuses floats (`to_decimal`); Freqtrade passes floats to every callback. (3) In 2026.11, `execute_entry` and backtesting call `custom_stake_amount` (default = proposed stake on error) **before** `confirm_trade_entry` (default = **True** on error), and only in mode `initial` (ADR-009). (4) `IStrategy` has `use_custom_stoploss`, `custom_stoploss`, `order_filled`, `Trade.set_custom_data` / `get_custom_data`, and `stoploss_from_absolute` in `freqtrade.strategy`. (5) The guard already forces `dry_run`, no force entry and no position adjustment |

### Design decisions taken in this refinement (technical; no owner decision needed)
1. **Split pure logic from the Freqtrade adapter.** `risk_client.py` and `guards.py` import neither `freqtrade` nor `pandas` and use `Decimal` only; they are tested by the normal `uv run pytest` with a 95% coverage gate and scanned by the no-float check. `base.py` is a thin adapter: it converts Freqtrade floats once, at the boundary, with `Decimal(str(x))`, and delegates every decision to the pure modules. It is tested inside the pinned image with standard-library `unittest`, so no new tool is added.
2. **Fail closed in both callbacks.** `confirm_trade_entry` and `custom_stake_amount` are final, catch every exception themselves, and return `False` and `0` respectively. Freqtrade treats a stake of `0` as "no trade" (`if not stake_amount: return False`), so a sizing error can never fall back to Freqtrade's proposed stake.
3. **Every entry carries a stop.** A strategy writes a `stop_price` column on each row where `enter_long == 1`. The base reads it from the analysed dataframe for the signal candle. A missing, non-positive or not-below-entry stop refuses the entry. On fill, `order_filled` stores the stop on the trade (`set_custom_data("stop_price", ...)`), and a final `custom_stoploss` returns `stoploss_from_absolute(stop, current_rate)`, so the stop the risk check approved is the stop Freqtrade enforces. The class attribute `stoploss` is a backstop at `-0.10`, wider than any approved stop and never the primary one.
4. **Risk client contract (Phase 3 shape; S4-09 replaces the implementation, not the contract).**
   - `EntryRequest(pair, entry_price, stop_price, quantity, fee_rate, equity)`, all `Decimal`, `pair` in the guard's `APPROVED_PAIRS`.
   - `RiskDecision(approved: bool, quantity: Decimal, reason: str)`.
   - `RiskClient` protocol with `size(request) -> RiskDecision` and `approve(request) -> RiskDecision`.
   - `RefuseAllRiskClient`: refuses everything with reason `no_risk_service`. **The default** for `dry_run` and any mode other than backtest.
   - `BacktestRiskClient`: sizes with `tradecore.sizing.size_long_position` at the ceiling from `config/risk.toml` (0.5%), and approves only if the requested quantity is not above what it sized. It never relaxes a limit.
   - The base accepts a decision only if it is exactly a `RiskDecision` with `approved is True`; anything else (`None`, a truthy object, a wrong type) is a refusal.
5. **Client selection.** Backtest mode (`self.dp.runmode` is `backtest` or `hyperopt`) uses `BacktestRiskClient`; every other mode uses `RefuseAllRiskClient`. So the dry-run bot still never enters a trade until S4-09, even with a signalling strategy.
6. **Forbidden overrides.** `guards.check_strategy_class(cls)` raises `StrategyContractError` if a subclass defines any of: `confirm_trade_entry`, `custom_stake_amount`, `custom_stoploss`, `order_filled`, `adjust_entry_price`, `adjust_order_price`, `adjust_trade_position`, `custom_entry_price`; or sets `can_short = True`, `position_adjustment_enable = True` or `use_custom_stoploss = False`. The base calls it from `__init_subclass__`, so a bad strategy fails at import, before Freqtrade starts.
7. **Import guard.** A test parses (AST, never imports) every module under `engine/user_data/strategies/` and `engine/strategy/` and fails on imports of `ccxt`, `requests`, `httpx`, `aiohttp`, `socket`, `urllib`, `http`, `websockets`, `subprocess` or anything under `freqtrade.exchange`, `freqtrade.rpc`, `freqtrade.persistence` (except `Trade` used in type hints in `base.py`).
8. **Time-out.** ADR-003's one-second limit belongs to the network client in S4-09. The Phase 3 clients make no call that can block, so S3-01 adds no thread or timer (a timer inside a Freqtrade callback adds more risk than it removes here).

### Contracts

| Callback in `TradeSignalStrategy` | Behaviour |
|---|---|
| `custom_stake_amount` (final) | Build an `EntryRequest` from the signal candle's `stop_price`, the wallet's total stake-currency equity, the fee rate and the current rate; `client.size(...)`. Return `quantity × rate` as float only if approved and not above `max_stake`; else `0`. Any exception: `0` and a WARNING with the reason code only |
| `confirm_trade_entry` (final) | Rebuild the request with Freqtrade's final `amount` and `rate`; `client.approve(...)`. Return `True` only for an approved `RiskDecision`. Any exception or malformed result: `False` |
| `order_filled` (final) | On an entry fill, store `stop_price` from the signal candle on the trade |
| `custom_stoploss` (final) | Return `stoploss_from_absolute(stop, current_rate)` from the stored stop; if no stop is stored, return the backstop (`self.stoploss`) |
| Class attributes | `can_short = False`, `position_adjustment_enable = False`, `use_custom_stoploss = True`, `stoploss = -0.10`, `order_types["stoploss_on_exchange"] = True` |

### Failure modes

| Failure | Required behaviour |
|---|---|
| Risk client raises, returns `None`, a dict or `RiskDecision(approved=False)` | No entry (`False` / `0`), reason logged without prices of other accounts or any key |
| `stop_price` missing, NaN, ≤ 0 or ≥ entry | No entry |
| Pair outside `APPROVED_PAIRS` | No entry |
| Strategy overrides a forbidden callback or sets a forbidden flag | Import fails with `StrategyContractError` naming the item |
| Strategy imports a network or exchange module | CI fails (import guard) |
| Dry-run mode with a strategy that signals | No entry (`RefuseAllRiskClient`) |
| Freqtrade upgrade renames a callback | The M18 trace and the container test fail in CI |

### Implementation increments
1. `risk_client.py` with property tests (Hypothesis is already in the dev group): the size never exceeds 0.5% risk or equity; approval refuses any quantity above the sized one; Decimal only.
2. `guards.py`: forbidden-override and flag checks; import-guard test.
3. `base.py` and the `NoSignalStrategy` migration; compose mounts (`../../engine/strategy:/engine/strategy:ro`, `../../libs/tradecore/src/tradecore:/opt/tradecore/tradecore:ro`, `PYTHONPATH=/opt:/opt/tradecore`) and `config/risk.toml` mounted read-only for the ceiling.
4. Container tests (`unittest`) in the CI `stack` job: a test strategy that signals with a valid stop is entered in a two-day backtest on the CI's synthetic or downloaded public candles only if `BacktestRiskClient` approves; one with no stop is never entered; one that overrides `confirm_trade_entry` fails at import; a raising client yields zero trades.
5. Docs.

### Migration and backward compatibility
No database change. `NoSignalStrategy` behaves as before (no signal). The compose service gains read-only mounts only.

### Test commands
```sh
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q engine/tests --cov=engine.strategy --cov-fail-under=95
uv run python -m tradecore.nofloat libs/tradecore/src engine/strategy/risk_client.py engine/strategy/guards.py
docker compose -f infra/compose/compose.yaml run --rm --no-deps -T --entrypoint python freqtrade -m unittest discover -s /engine/strategy/container_tests -v
python .github/scripts/governance_check.py && pre-commit run --all-files
```

### Evidence artefacts
CI run link (all checks); coverage line for `engine.strategy`; the container `unittest` output; the list of forbidden overrides and import names, each with its test name.

## Objective
Provide the base class every strategy must inherit. It enforces "strategies only emit signals", gives every entry a stop, and closes the two ADR-009 bypasses that belong to the strategy (callback fails open; entry order replacement).

## Business justification
The product is an autonomous bot whose risk engine cannot be bypassed. ADR-009 showed Freqtrade fails *open* when the risk callback raises. Every strategy researched in Phase 3 is built on this class, so the guarantee is in place before the first strategy exists.

## Technical requirements
As in "Design decisions" and "Contracts" above.

## Multi-user requirements (ADR-012)
None in this ticket: backtests run on shared public market data and hold no account. The risk client contract takes `equity` as an input, so S4-09 can pass per-account equity without changing the base.

## Implementation scope
**In:** `engine/strategy/` (risk client protocol and two clients, guards, base), `NoSignalStrategy` migration, tests, compose mounts, one CI step, docs.
**Out:** the real risk-service client and its time-out (S4-09); any strategy logic (S3-06, S3-08); the realism layer and cost model (S3-02, S3-03); backtest reports (S3-04).

## Files or components
See "Ticket control".

## Dependencies
A29, A31, A32 (all recorded 5 Dec 2026).

## Security considerations
This is the boundary between strategy code and the exchange key in the same process (ADR-003). The final callbacks, the forbidden-override check and the import guard are compensating controls; the watchdog's approval-record check (S6-06) is the independent one. No key exists in Phase 3: the guard refuses credentials.

## Testing requirements
- Every row of "Failure modes" has a test.
- Property tests on sizing and approval (Decimal only).
- Container test inside the pinned image.
- The M18 trace in CI still passes.

## Acceptance criteria
1. A subclass that overrides any forbidden callback or sets a forbidden flag fails at import (tested for each item).
2. `confirm_trade_entry` returns `False` and `custom_stake_amount` returns `0` when the client raises or returns anything but an approved `RiskDecision` (tested).
3. An entry without a valid stop is never placed (tested in the container backtest).
4. In a container backtest, an approved entry's position risks at most 0.5% of equity at its stop, including fees (tested).
5. With `dry_run` (not backtest), a signalling strategy places no entry (tested).
6. The import guard fails on each banned module (tested).
7. `engine.strategy` coverage ≥ 95%; the pure modules pass the no-float scan.
8. ADR-009's mitigation table shows "Done" for "Callback error allows the trade" and "Entry order replacement", with the test names.

## Definition of done
Global definition of done, with the CI `stack` container-test output as evidence.

## Documentation updates
ADR-009 status table; [RISK_ENGINE_ARCHITECTURE.md](../../../architecture/RISK_ENGINE_ARCHITECTURE.md) section 1 (what exists); SYSTEM_ARCHITECTURE.md (engine component row); TRACEABILITY (FR-10); BACKLOG (IN REVIEW); progress register.

## Pull request expectations
Branch `feat/47-strategy-base`. Detailed review (trading engine and risk boundary). The PR states that the external review (O7) is still pending for this code before any real capital.

## Risks and rollback
A Freqtrade upgrade may rename callbacks or change call order; the M18 trace and the container test catch it. A too-strict guard only refuses entries (fails closed). Rollback: revert the PR; `NoSignalStrategy` returns to `IStrategy`.

## Implementation evidence (Claude Code, 5 Dec 2026)

| Acceptance criterion | Test(s) | Local |
|---|---|---|
| 1. Each forbidden override or flag fails at import | `engine/tests/test_strategy_guards.py::test_each_forbidden_override_fails_at_class_creation` (16 names), `test_an_override_in_a_mixin_is_caught`, `test_each_forbidden_flag_fails_at_class_creation`; inside the image `ContractTests.test_every_forbidden_override_fails_at_import`, `test_every_forbidden_flag_fails_at_import`, `test_the_forbidden_names_exist_on_the_base` | VERIFIED |
| 2. `confirm_trade_entry` False and `custom_stake_amount` 0 when the client raises or returns anything but an approved `RiskDecision` | `RiskClientFailureTests.test_a_raising_client_means_no_entry`, `test_anything_but_an_approved_decision_means_no_entry`, `test_broken_wallets_mean_no_entry`; `test_strategy_risk_client.py::test_only_an_exact_approved_decision_counts` | VERIFIED |
| 3. An entry without a valid stop is never placed (container backtest) | `BacktestTests.test_entries_without_a_valid_stop_are_never_placed` (no stop, stop above entry, NaN stop: 0 trades each); `SizingAndApprovalTests.test_bad_stops_are_refused` (8 cases) | VERIFIED |
| 4. An approved entry risks at most 0.5% of equity at its stop, fees included (container backtest) | `BacktestTests.test_approved_entries_risk_at_most_the_ceiling_at_their_stop`: 11 trades, worst 0.495%; 8 stop exits at the approved 2% stop; property test `test_size_never_exceeds_the_risk_ceiling_or_equity` | VERIFIED |
| 5. In dry-run (not backtest) a signalling strategy places no entry | `ClientSelectionTests.test_dry_run_with_a_signal_places_no_entry`, `test_every_other_mode_refuses_all` | VERIFIED |
| 6. The import guard fails on each banned module | `test_strategy_imports.py::test_each_banned_module_is_caught` (9 modules x 3 forms), `test_each_banned_freqtrade_area_is_caught` (3 areas), `test_indirect_and_runtime_forms_are_caught`; every strategy module scanned clean | VERIFIED |
| 7. `engine.strategy` coverage >= 95%; the pure modules pass the no-float scan | 99.47%; `tradecore.nofloat` exit 0 (pre-commit and the CI `quality` step now scan both files) | VERIFIED |
| 8. ADR-009 shows "Done" for both mitigations, with test names | `docs/adr/ADR-009-freqtrade-entry-paths.md` | VERIFIED |

**Test command note:** the "Test commands" section's container line uses `/engine/strategy/container_tests`. With this ticket's `PYTHONPATH=/opt:/opt/tradecore` the package is mounted at `/opt/engine/strategy`, so the working command (also used by CI) is `... freqtrade -m unittest discover -s /opt/engine/strategy/container_tests -t /opt -v`. The verbatim command was run and fails with "Start directory is not importable".

**Image-only code:** `base.py` and `container_tests/` import Freqtrade, which exists only in the pinned image, so they are excluded from the host mypy run and from the `engine.strategy` coverage measure (`pyproject.toml`), and are exercised by the 28 container tests in the CI `stack` job instead.
