# [S4-03] Equity, start-of-day snapshot and capital floor

| Field | Value |
|---|---|
| ID | S4-03 |
| Phase | 4: Risk and execution |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt |
| GitHub | #61 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk` |
| Depends on | S4-02 (stack on it while unmerged); **TD-17 (#191, caller authentication) must be merged first: S4-03 is the first ticket that lets the service approve**; O12 decided (A44: 00:00 UTC); O10 decided with conditions (A45) |
| Requirements | FR-22, FR-23, A4, A5 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/61-equity-capital`, stacked on S4-02 while it is unmerged |
| Owner approvals | Before merging: **critical** (capital, risk engine, migration with RLS): the owner's "merge N" |
| New dependencies | None |
| Migration | Yes, the next free revision (the spec's "0005" is taken). `equity_snapshots` (account_id, kind, equity NUMERIC, taken_at timestamptz, source label) and `capital_floor_state` (account_id, starting_capital, floor, high_water_equity, ratchet_enabled, ratchet_fraction, updated_at), each with RLS and a cross-account test, and in the RBAC probes. A trigger refuses any UPDATE that lowers `floor` |
| Files (hypotheses) | `risk/src/riskengine/{equity,capital,snapshots,floor}.py`, `db/migrations/versions/00NN_equity_capital.py`, `api/src/tradeapi/capital/` (owner settings), tests |

### Decisions (refinement)
1. **O12 (A44):** start-of-day snapshot at 00:00 UTC. Every stored timestamp is `timestamptz` in UTC; code uses aware UTC datetimes and refuses naive ones.
2. **C0 per account** (multi-user): set once by the platform owner through `step_up("capital.starting.set")`, audited. Absent means the risk service refuses every entry for that account. Changing it after it is set is refused here (S9-01). Testnet values carry the `testnet` label. The spec's `config/capital.toml` is replaced by this table; real values are never committed.
3. **O10 ratchet (A45), upward-only:** off by default. When the owner enables it (`step_up("capital.ratchet.set")`, audited), `ratchet_floor = high_water_equity x (1 - ratchet_fraction)` with `0 < ratchet_fraction <= 0.10`. The effective floor is `max(C0 x 0.90, stored floor, ratchet_floor)` and the stored floor never decreases (code and database trigger). Disabling the ratchet or changing the fraction never lowers a floor already reached; lowering a floor is only possible through the capital-change procedure (S9-01, owner). The ratchet adds protection only: it never changes the 0.5%, 2% or 10% limits.
4. Equity uses the best bid as the mark; a stale mark (S2-07's threshold) makes equity unknown, which refuses entries.
5. Balances come from a read-only testnet key on the owner's machine (keycheck first), never in CI; tests use fixtures.
6. Acting on a breach is S4-05 and S4-08; this ticket computes and records.

### Failure modes
| Failure | Behaviour |
|---|---|
| Stale or missing mark, balance call fails | Equity unknown; entries refused |
| No C0 for the account | Every entry refused |
| Attempt to lower the floor | Refused by code and by the trigger; audited attempt |

### Test commands
```sh
uv run pytest -q risk/tests --cov=riskengine --cov-fail-under=80   # 95% target on equity and floor
DATABASE_URL=... REQUIRE_DB=1 uv run pytest -q db/tests risk/tests
```

### Acceptance criteria
As below, plus: the ratchet property test (floor never decreases over random equity paths and config changes, and is never below C0 x 0.90); limits unchanged (test reads the ceilings).

### Rollback
Revert; the downgrade drops both tables.

## Objective
Compute equity from exchange balances and marks in Decimal; snapshot start-of-day equity at the reset time; derive the capital floor from C0.

## Business justification
Daily loss (2%) and the floor (C0 × 0.90) are only as correct as the equity behind them.

## Technical requirements
- `equity = free + locked quote + Σ(base qty × mark)`. Marks are the best bid (conservative for long positions) from fresh data; stale marks make equity "unknown", which means refuse entries.
- Balances come from the exchange via a **read-only** testnet key held by the owner's environment (never in CI). In tests, from fixtures.
- `equity_snapshots` table (in 0005): `kind in ('start_of_day','periodic')`, NUMERIC.
- (Superseded by Ticket control decision 2: C0 per account in the database.) `C0` is read from `config/capital.toml` (`starting_capital`, a quoted string). There is no default: if the file is absent the service refuses everything. Testnet values are labelled as test values.
- `floor = C0 × (1 − max_drawdown)` with `max_drawdown` from `tradecore.config` (ceiling-guarded at 0.10).
- Ratchet: O10 decided 8 Dec 2026 (A45), see Ticket control decision 3 (upward-only, off by default, owner-configured, audited).

## Implementation scope
**In:** equity computation, snapshot job, floor, capital config loader.
**Out:** acting on the numbers (S4-05, S4-08).

## Files or components
`risk/src/riskengine/{equity,capital_config,snapshots}.py`, `config/capital.example.toml`, tests.

## Dependencies
S4-02; O10, O12.

## Security considerations
The read-only key is checked with `tradecore.keycheck` before use. The capital config is not secret, but real values must never be committed (public repo); only the example file is.

## Testing requirements
- Known-answer equity cases.
- A stale mark makes equity unknown, so entries are refused.
- Snapshot exactly at the reset boundary (frozen clock).
- Floor arithmetic.
- A missing C0 refuses everything.
- Property test: equity is never negative for non-negative balances.

## Acceptance criteria
Equity, snapshot and floor are correct to the smallest unit in every test. The missing-config and stale-data paths refuse.

## Definition of done
Global definition of done.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`; decision register notes the defaults used for O10 and O12 as Provisional.

## Pull request expectations
Branch `feat/<issue>-equity`.

## Risks and rollback
Mark choice affects floor timing; best bid is conservative. Rollback: revert.
