# [S3-02] Realism layer: pessimistic fill rules

| Field | Value |
|---|---|
| ID | S3-02 |
| Phase | 3: Trading research and backtesting |
| State | REFINED (7 Dec 2026; Phase 3 development authorised, A37). Not READY until Claude Web marks it READY |
| GitHub | #48 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | S3-01 |
| Requirements | FR-16, NEW-2, ADR-005 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `813c498`. Phase 3 development is authorised (A37; research track A29). Not READY until Claude Web marks it READY.

| Item | Value |
|---|---|
| Branch | `feat/48-fill-rules` |
| Owner approvals | Before starting: none (no new package: `backtest/` uses `tradecore` and the already-pinned Hypothesis). Before merging: **critical** (a financial calculation, #125): the owner's "merge N" |
| Migration | None |
| Public-repository rule (A32) | Only the framework is committed. Tests use hand-built synthetic candles and a synthetic Freqtrade result file; no real backtest output, tuned parameter or balance is committed |
| Files (hypotheses, checked against `main` at `813c498`) | New workspace member `backtest/` (`backtest/pyproject.toml`, `backtest/src/backtest/{__init__,fills,intents,costs}.py`, `backtest/tests/`); root `pyproject.toml` (`[tool.uv.workspace] members` adds `backtest`; coverage and no-float check paths); `libs/tradecore/src/tradecore/money.py` is **used, not changed** (`SymbolRules`, `floor_to_increment`, `ceil_to_increment`); docs `docs/adr/ADR-005-*.md`, `docs/architecture/EXCHANGE_INTEGRATION.md` |
| Facts from the code | `tradecore.money` provides `SymbolRules`, `floor_to_increment`, `ceil_to_increment`, `to_decimal` (rejects floats). `tradecore.nofloat` is the existing no-float check. No `backtest/` package exists. Workspace members today: `libs/tradecore`, `api` |

### Decisions
1. **Intents, not trades.** `intents.from_freqtrade(result_json) -> list[Intent]` reads the pinned Freqtrade 2026.11 export (entry time and side, requested price and type, stop, exit reason); prices go through `to_decimal` from strings. The JSON field names are verified against a result produced inside the pinned image in increment 1 (a container test on synthetic candles in the CI `stack` job); nothing from it is committed except the synthetic fixture.
2. **Rules** (each its own function and test): a limit buy fills only if `low <= limit - tick` (a sell: `high >= limit + tick`), at the limit price; entries fill no earlier than the **next** candle; a market order fills at the next candle's open; a stop fills at the stop price, or at the open if the candle gaps through it (never better); when stop and target are both inside one candle, the **stop** is taken; quantities round **down** to the step, prices to the tick against the trader (`ceil` for buys, `floor` for sells); below minimum notional the intent is rejected and reported.
3. **Costs hook.** `fills.simulate(intents, candles, rules, cost_model)` takes a `CostModel` protocol; S3-02 ships `NoCost`, clearly named, and every result carries `cost_model="none"`. S3-04 refuses `NoCost` in any report (recorded in S3-04's prerequisites).
4. **Determinism.** Pure functions, no clock or randomness; the same inputs give byte-identical serialised output (test).

### Failure modes
| Failure | Behaviour |
|---|---|
| Missing candle for the next period | Intent not filled; reported as `no_data`, never filled at a guessed price |
| Float in any input | `MoneyError` (refused) |
| Unknown field shape in the Freqtrade result | `IntentFormatError` naming the field; no partial result |
| Intent below minimum notional | Rejected and reported |

### Implementation increments
1. Package skeleton, intents parser with the synthetic fixture, container test that checks the field names against the pinned image.
2. Fill rules, one fixture test per rule.
3. Property tests (Hypothesis): a fill is never better than the limit or the stop; rounding never increases quantity; determinism.
4. No-float and coverage gates extended to `backtest/src`; docs.

### Test commands
```sh
uv sync --frozen
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -q backtest/tests --cov=backtest --cov-branch --cov-fail-under=95
uv run pytest -q
python .github/scripts/governance_check.py
```

### Evidence artefacts
CI run link (`quality` and `stack`); coverage line for `backtest`; list of rule tests.

### Rollback
Revert the PR; nothing else depends on `backtest/` yet.

## Objective
Re-simulate fills from a Freqtrade backtest's order intents using pessimistic rules, so results are not flattered by idealised execution.

## Business justification
Freqtrade fills a limit order at the exact touched price, with no spread, delay or partial fills. Strategies that only work under those fills lose money live.

## Technical requirements
- Package `backtest/` (uv workspace member, uses `tradecore` Decimal types).
- `fills.simulate(intents, candles, rules) -> list[Fill]`:
  - a limit order fills only if the price **trades through** it by at least one tick;
  - entries execute no earlier than the **next** candle;
  - when stop and target are both inside one candle, assume the **stop** hits first;
  - market orders fill at the next candle's open plus the cost model (S3-03).
- Exact exchange precision via `tradecore.money` (tick, step, minimum notional).
- Deterministic: the same inputs give byte-identical output.

## Implementation scope
**In:** fill engine, intent extraction from Freqtrade's backtest result, tests.
**Out:** costs (S3-03), order-book-level simulation (NautilusTrader upgrade path, ADR-005).

## Files or components
`backtest/pyproject.toml`, `backtest/src/backtest/{fills,intents}.py`, `backtest/tests/`.

## Dependencies
S3-01.

## Security considerations
None beyond Decimal-only arithmetic. The no-float check is extended to `backtest/src`.

## Testing requirements
Hand-built candle fixtures for each rule: touch with no fill; trade-through fills; next-candle entry; same-candle stop and target resolves to the stop; precision rounding down. Property test: fill price is never better than the limit.

## Acceptance criteria
- Every rule is covered by a fixture test.
- The no-float check passes on `backtest/src`.
- Coverage ≥ 95%.

## Definition of done
Global definition of done.

## Documentation updates
ADR-005 consequences (implemented), [EXCHANGE_INTEGRATION.md](../../../architecture/EXCHANGE_INTEGRATION.md) (precision).

## Pull request expectations
Branch `feat/<issue>-fill-rules`.

## Risks and rollback
Rules that are too pessimistic reject good strategies; calibration in S7-01 checks this. Rollback: revert.
