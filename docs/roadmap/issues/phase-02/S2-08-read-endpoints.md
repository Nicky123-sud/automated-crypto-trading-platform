# [S2-08] Read-only market, portfolio and halt endpoints

| Field | Value |
|---|---|
| ID | S2-08 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (marked by the owner, 7 Dec 2026, A38 second batch). **Stopped at the ticket stage (A38):** S2-07 (#41) is not implemented: no PR exists to merge or stack on; it starts when its prerequisite is READY and has a PR. Refined 7 Dec 2026 (PR #146) |
| GitHub | #42 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:feature`, `area:backend` |
| Depends on | S2-04, S2-07 |
| Requirements | FR-07, FR-08 (data), FR-09 (read only), NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `17b0320`. Not READY until the owner or Claude Web names it READY.

| Item | Value |
|---|---|
| Branch | `feat/42-read-endpoints` |
| Prerequisites | S2-04 (DONE, #137); S2-07 (#41) for `GET /api/v1/prices`. If S2-07's PR is not merged when this starts, stack on it and say so in the PR (A38) |
| Owner approvals | Before starting: none (no new package; the Freqtrade REST call uses the standard library, see decision 3). Before merging: non-critical (read-only, no migration, no CI workflow change): self-merge only when CI is green, the branch is current and **Claude Web's review recommends the merge** (A34 gate 1). If the work ends up changing a workflow file, an RLS policy, grant or a financial calculation, it becomes critical and waits for the owner's "merge N" |
| Migration | None. If one turns out to be needed, stop and report; do not take a number |
| Files (hypotheses, checked against `main` at `17b0320`) | New `api/src/tradeapi/{market,portfolio,halt,metrics}/routes.py` (or `market/` extended from S2-07), new `api/src/tradeapi/freqtrade_client.py`, `api/src/tradeapi/app.py`, `api/src/tradeapi/settings.py`; new `api/scripts/export_openapi.py`; new committed `api/openapi.json`; `api/tests/rbac/test_matrix.py` (new routes join the matrix automatically through `check_declarations`; extend the probes); new `api/tests/{market,portfolio,halt,metrics}/`; `docs/architecture/SYSTEM_ARCHITECTURE.md` |
| Facts from the code | `halt_state` is one row per account plus the platform row (`account_id IS NULL`), migration 0002. `candles.timeframe` is checked to `1m, 5m, 1h, 1d` (0001). Approved pairs `BTC/USDT, ETH/USDT, BNB/USDT` exist as `APPROVED_PAIRS` in `engine/downloader/__main__.py` and `engine/recorder/session.py` (S2-07 adds a shared constant: use it). `tradecore.metrics.compute_metrics` takes a Decimal equity series. The single local Freqtrade bot (compose service `freqtrade`, dry-run, `NoSignalStrategy`) exposes its REST API on port 8080 with empty credentials in `engine/config/config.dry-run.json`. `httpx` is not a runtime dependency of `api` |

### Decisions
1. **Source labels are exactly `live`, `testnet`, `simulated`, `unavailable`** (owner rule A40). The spec's `source:"dry-run"` is replaced by `simulated`. Every response object carries `source` and `as_of` (UTC, ISO 8601). Halt rows and prices read now from the platform are `live`.
2. **The one dry-run bot is bound to at most one account.** New setting `FREQTRADE_DRYRUN_ACCOUNT_ID` (UUID, default unset). `portfolio` and `metrics` for that account read the bot and are labelled `simulated`. For every other account, when the setting is unset, or when the bot is unreachable or answers an error, the response is `source: "unavailable"` with a `reason` and **every numeric field `null`**: never zero, never a cached value. Balances from different sources are never summed into one total.
3. Freqtrade client: stdlib `urllib.request` run through `asyncio.to_thread`, 2 s timeout, base URL and credentials from settings (`FREQTRADE_API_URL`, `FREQTRADE_API_USERNAME`, `FREQTRADE_API_PASSWORD` as `SecretStr`), never logged. JSON is parsed with `json.loads(..., parse_float=Decimal)` so no float ever exists; amounts leave as Decimal strings.
4. `GET /api/v1/candles?symbol&timeframe&from&to`: shared market data, declaration `SESSION`. `symbol` in the approved pairs, `timeframe` in `1m, 5m, 1h, 1d`, `from < to`, otherwise 422. At most 5,000 rows per response; when more exist the response has `next_from`. Empty range returns `rows: []` and `source: "unavailable"`, never invented candles.
5. `GET /api/v1/prices`: the latest `prices:last:<symbol>` values from Redis (S2-07) with the same `stale` rule (> 30 s). Redis down: `unavailable`.
6. `GET /api/v1/halt`: `{account: {...}, platform: {...}}`, each with `halted, level, reason, set_at`; the account row through RLS for the session's active account only.
7. `GET /api/v1/metrics?scope=simulated`: `compute_metrics` over the bound bot's closed trades; any other `scope` value is 422 for now (testnet and live come later).
8. OpenAPI: `api/scripts/export_openapi.py` writes `api/openapi.json` deterministically (sorted keys, trailing newline). A **pytest test** regenerates it and fails when the committed file differs. This keeps the check in the existing CI test step with no workflow change.

### Failure modes
| Failure | Behaviour |
|---|---|
| Freqtrade down, slow (> 2 s) or 401 | `unavailable` with reason, numbers `null`, one warning log without credentials |
| Account not bound to the dry-run bot | `unavailable`, reason `no simulated account bound` |
| Redis down | prices `unavailable` |
| Database error | 503 with the standard error envelope; never partial data presented as complete |
| Another account's id in a query parameter | Ignored: account comes only from the session; test proves user B never sees A's values |

### Implementation increments
1. Response models with `source`/`as_of`, candles and halt routes, matrix and cross-account tests.
2. Freqtrade client (mocked with a local fake server or patched opener), portfolio and metrics, the "backend returns nothing, no number" tests.
3. Prices route (on S2-07), OpenAPI export and staleness test, docs.

### Tests
- Unit: validation (422 cases), source labelling, Decimal parsing from Freqtrade JSON with floats in it, `null` not zero when unavailable.
- Database (`REQUIRE_DB=1`): candles range and `next_from`; halt account versus platform rows; cross-account isolation (user A and user B, two accounts).
- RBAC: every new route in the permission matrix with the expected status; probes extended.
- Contract: committed `openapi.json` matches the app.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
REQUIRE_DB=1 uv run pytest -q api/tests db/tests
python .github/scripts/governance_check.py
```

### Acceptance criteria (in addition to those below)
- No response contains a number when its source is `unavailable` (test for each endpoint).
- No float anywhere in the new modules (no-float check extended to them).
- `tradeapi` coverage stays at or above the current gate.

### Evidence artefacts
CI run link; the matrix table diff; sample responses from tests (no account ids or hostnames, public-repo rule).

### Rollback
Revert the PR. No schema change.

## Objective
Provide typed read endpoints for candles, prices, portfolio, metrics and halt state. Each value carries its source, so simulated data is never shown as live.

## Business justification
The dashboard's honesty depends on the API declaring where every number comes from.

## Technical requirements
- `GET /api/v1/candles?symbol&timeframe&from&to`: from TimescaleDB; max 5,000 rows; Decimal strings.
- `GET /api/v1/portfolio`: balances from the local Freqtrade dry-run REST API with `source:"simulated"` (see Ticket control, decision 2). Testnet balances come later with `source:"testnet"`. Sources are never mixed in one total.
- `GET /api/v1/halt`: the `halt_state` row (Viewer+).
- `GET /api/v1/metrics?scope=dry-run`: `tradecore.metrics` over dry-run trades.
- Pydantic response models. CI exports the OpenAPI schema to `api/openapi.json` for the web client (S2-09) and fails if the committed copy is stale.


## Multi-user requirements (ADR-012, A27)
- `portfolio`, `halt` and `metrics` are account-scoped: they return only the session's active account. `candles` is shared market data.
- `GET /api/v1/halt` returns the account's halt and the platform-wide halt separately.
- Cross-account tests: user A's session never receives user B's values, including through query parameters.

## Implementation scope
**In:** read endpoints and contracts.
**Out:** any write, control or order endpoint.

## Files or components
`api/src/tradeapi/{market,portfolio,halt,metrics}/routes.py`, `api/openapi.json`, tests.

## Dependencies
S2-04, S2-07.

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
Viewer may read everything here. Input validation on symbols, timeframes and ranges. The Freqtrade API credentials come from the environment.

## Testing requirements
- Contract tests: schema snapshot.
- Database integration for candles.
- Mocked Freqtrade API for the portfolio.
- Matrix tests (S2-04) extended to the new routes.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
- Each response has `source` (`live`, `testnet`, `simulated` or `unavailable`) and `as_of`. When a value cannot be obtained, the response says `unavailable`; it never substitutes zero or a cached value without saying so.
- Invalid symbols return 422.
- A stale `openapi.json` fails CI.

## Definition of done
Global definition of done.

## Documentation updates
`docs/architecture/SYSTEM_ARCHITECTURE.md` (API contracts).

## Pull request expectations
Branch `feat/<issue>-read-endpoints`.

## Risks and rollback
Low. Rollback: revert.
