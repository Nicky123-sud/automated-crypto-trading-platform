# [S3-03] Realism layer: fee, spread and slippage cost model

| Field | Value |
|---|---|
| ID | S3-03 |
| Phase | 3: Trading research and backtesting |
| State | **READY** (marked by the owner, 7 Dec 2026, A38 second batch). **Stopped at the ticket stage (A38):** S3-02 (#48) is not implemented: no PR exists to merge or stack on; it starts when its prerequisite is READY and has a PR. Refined 7 Dec 2026 (PR #146) |
| GitHub | #49 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | S3-02; order-book data from S1-09 |
| Requirements | FR-16, NEW-2, ADR-005 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `17b0320`. Phase 3 development is authorised (A37), so the "NOT AUTHORISED" state above is superseded. Not READY until the owner or Claude Web names it READY.

| Item | Value |
|---|---|
| Branch | `feat/49-cost-model` |
| Prerequisites | S3-02 (#48): it creates `backtest/` and the `CostModel` protocol with `NoCost`. If its PR is not merged when this starts, **stack on it** and say so (A38) |
| Owner approvals | Before starting: none (no new package; `tomllib` is stdlib). Before merging: **critical** (financial calculation, #125): the owner's "merge N" |
| Open decision kept open | O2 (final exchange). Fees are Binance public spot base-tier rates, labelled **Provisional until O2**; no BNB fee discount and no VIP tier by default |
| Public-repository rule (A32) | The fee table (public published rates, with source URL and date checked) is committed. **Calibration output is not committed**: it goes to a git-ignored `backtest/.private/` (added to `.gitignore`) until S3-10 decides private storage. No placeholder `k`/`α` values are committed as if calibrated |
| Migration | None (reads `orderbook_snapshots`, `public_trades`, `candles` from 0001) |
| Files (hypotheses) | `backtest/src/backtest/costs.py` (replace the S3-02 stub with `CostModel` implementations, keep `NoCost`), new `backtest/src/backtest/calibrate.py`, new `backtest/fees/binance_spot_v1.toml`, `backtest/tests/test_costs.py`, `backtest/tests/test_calibrate.py`, `.gitignore`, `docs/adr/ADR-005-backtest-realism-layer.md`, `docs/architecture/EXCHANGE_INTEGRATION.md` (fees section) |

### Decisions
1. `CostModel` (frozen dataclass, Decimal only) built from three inputs: a `FeeTable` (from the TOML, parsed with `tomllib.load(..., parse_float=Decimal)`), a `SpreadTable` (per symbol, median half-spread by UTC hour of day) and `SlippageParams(k, alpha)`; plus `multiplier` in `{1, 2}`.
2. Per fill: `CostBreakdown(fee, half_spread, slippage, total)`, all Decimal in quote currency; `total` is their sum times the multiplier, and a multiplier of 2 doubles **each** component exactly. Maker fee for filled limit orders, taker fee for market and stop fills.
3. `slippage(size, volume, atr) = k * atr * (size / volume) ** alpha` computed in Decimal (`alpha` may be fractional: use `Decimal.ln`/`exp` with a fixed context precision of 28 and document it). Zero or missing volume or ATR: **refuse** the fill as `no_data` (S3-02 rule), never zero slippage.
4. Missing spread data for a symbol and hour: fall back to that symbol's all-hours median; if the symbol has no spread data at all, construction fails (fail closed). No default numbers.
5. `round_trip_cost(symbol, size, ts)` = entry plus exit cost at the same size, for the permission gate later (S4-06).
6. Calibration (`python -m backtest.calibrate --since ... --until ...`) reads the local database, fits `k`, `alpha` by least squares on log values, writes `backtest/.private/costs_<utc-date>.toml` with its data window, row counts and a version. CI never connects to Binance and runs calibration only on synthetic data.

### Failure modes
| Failure | Behaviour |
|---|---|
| Float in any input or file | Refused (`MoneyError`) |
| No spread data for a symbol | `CostModel` construction fails |
| Volume or ATR zero/missing | Fill refused as `no_data` |
| Fee table version unknown | Refused |
| Calibration window too small (fewer than 1,000 trades per symbol) | Script exits non-zero and writes nothing |

### Implementation increments
1. Fee table and fee tests (known answers); multiplier test.
2. Spread and slippage with known-answer and property tests (cost never negative; monotone in size; doubling is exact).
3. Calibration on synthetic data recovering known `k`, `alpha` within 5%; `.gitignore`; docs.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -q backtest/tests --cov=backtest --cov-branch --cov-fail-under=95
uv run pytest -q
python .github/scripts/governance_check.py
```

### Acceptance criteria (in addition to those below)
- Every fill from `fills.simulate` with this model carries a `CostBreakdown`; `cost_model` names the fee table version and calibration version.
- `git status` after a calibration run shows nothing new to commit.
- `backtest` coverage at or above 95% (branch).

### Evidence artefacts
CI run link; coverage line; known-answer table in the PR.

### Rollback
Revert the PR; S3-02's `NoCost` remains.

## Objective
Charge every simulated fill realistic costs: maker and taker fees, half-spread, and size-dependent slippage. Support a cost multiplier for the doubled-cost stress test.

## Business justification
Costs decide whether a small edge exists at all. The permission gate (ADR-008) later requires an edge of at least 1.5× the round-trip cost, computed from this same model.

## Technical requirements
- `costs.CostModel` (frozen dataclass, Decimal):
  - `fee_maker`, `fee_taker` from a versioned fee table (Binance public tiers, labelled Provisional until O2);
  - `half_spread(symbol, ts)` from recorded order-book snapshots (median by hour of day when no snapshot exists);
  - `slippage(size, volume, atr) = k × atr × (size / volume)^α` with `k` and `α` calibrated from recorded trades;
  - `multiplier` (1 or 2).
- `round_trip_cost(symbol, size, ts)` is exposed for the permission gate.
- A calibration script fits `k` and `α` from `public_trades` and writes a versioned parameter file. Fitted values on real balances never apply here, because this is public data; the file may be committed only if it holds no strategy edge information.

## Implementation scope
**In:** cost model, calibration script, tests.
**Out:** live calibration against paper fills (S7-01).

## Files or components
`backtest/src/backtest/{costs,calibrate}.py`, `backtest/fees/binance_spot_v1.toml`, tests.

## Dependencies
S3-02; at least a few days of recorder data (S1-09).

## Security considerations
None special. Decimal only.

## Testing requirements
- Known-answer tests for fees, spread and slippage.
- A multiplier of 2 exactly doubles every cost component.
- The calibration recovers parameters from synthetic data within tolerance.

## Acceptance criteria
- Every fill in a backtest carries a cost breakdown.
- Doubled-cost mode works.
- Calibration output is versioned.

## Definition of done
Global definition of done.

## Documentation updates
ADR-005, `docs/architecture/EXCHANGE_INTEGRATION.md` (fees section).

## Pull request expectations
Branch `feat/<issue>-cost-model`.

## Risks and rollback
Short recorder history at this point: the calibration is preliminary and must be re-run in S7-01. Rollback: revert.
