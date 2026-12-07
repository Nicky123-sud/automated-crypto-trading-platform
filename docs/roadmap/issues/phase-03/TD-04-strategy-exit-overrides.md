> **Status: SPEC.** Phases 3 to 9 development authorised (A37). Found in the independent review of PR #133 (#122), 7 Dec 2026. Must be DONE before the first concrete strategy (S3-06, S3-08) merges. The repository file is the master.

# [TD-04] Guard the exit path: forbid strategy overrides of `confirm_trade_exit`, `custom_exit_price` and `order_types`

| Field | Value |
|---|---|
| ID | TD-04 |
| Phase | 3: Trading research and backtesting (technical debt from the #122 review) |
| State | REFINED (7 Dec 2026). Not READY until Claude Web marks it READY |
| GitHub | #134 |
| Labels | `priority:high`, `type:security`, `area:trading`, `area:risk` |
| Severity | MEDIUM (no concrete strategy exists yet, so not exploitable today) |
| Depends on | #122 (PR #133) merged |
| Blocks | S3-06 (#52), S3-08 (#54) and any other concrete strategy |
| Requirements | ADR-009, CLAUDE.md "never bypass the risk engine"; constitution: exits stay possible |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `813c498`. Not READY until Claude Web marks it READY.

| Item | Value |
|---|---|
| Branch | `fix/134-exit-path-guards` |
| Owner approvals | Before starting: none (A37). Before merging: **critical** (strategy code that feeds orders, #125): the owner's "merge N" |
| Migration | None |
| Files (hypotheses, checked against `main` at `813c498`) | `engine/strategy/guards.py` (`FORBIDDEN_OVERRIDES` at about line 33, `FORBIDDEN_FLAGS` at about line 56, `check_strategy_class`), `engine/strategy/base.py` (`order_types` at about line 91), `engine/guard/validate_config.py`, `engine/tests/test_strategy_guards.py`, `engine/tests/test_guard.py`, `engine/strategy/container_tests/`, `docs/adr/ADR-009-*.md` (bypass table) |
| Facts from the code | Base `order_types = {"entry": "limit", "exit": "limit", "stoploss": "market", "stoploss_on_exchange": True}`. `FORBIDDEN_OVERRIDES` lists 18 names and has neither `confirm_trade_exit` nor `custom_exit_price`. Nothing checks `order_types`, `order_time_in_force` or `unfilledtimeout` |

### Decisions (technical requirement 2, left to refinement)
1. **Refuse any definition** of `order_types`, `order_time_in_force` and `unfilledtimeout` in a subclass or mixin (stricter and simpler than an equality check, and it survives later base changes). The base's own values are the only ones.
2. `unfilledtimeout` is included because an unfilled-exit timeout governs when Freqtrade re-places an exit; a strategy must not stretch it.
3. The pre-start config guard refuses a config that sets any of the three keys (Freqtrade lets the config override them).
4. ADR-009 gets one bypass-table row: "veto or re-price an exit; replace order types", with the guard and tests that close it.

### Failure modes
| Failure | Behaviour |
|---|---|
| Strategy defines a forbidden callback or attribute (directly or by a mixin before the base) | `StrategyContractError` at class creation; the bot does not start |
| Config overrides order settings | Pre-start guard refuses; the bot does not start |
| Freqtrade default `confirm_trade_exit` | Accepts every exit (no change in behaviour for the base) |

### Implementation increments
1. Guard tests that fail on `main` (each name, mixin case), then the guard change.
2. Config-guard test and change.
3. Container test in the pinned image: a fixture strategy that vetoes exits cannot be imported; existing 40 container tests still pass.
4. ADR-009 row, progress register.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -q engine/tests/test_strategy_guards.py engine/tests/test_guard.py && uv run pytest -q
# container tests run in the CI `stack` job inside the pinned Freqtrade image
```

### Evidence artefacts
CI run link with `stack` green and the container test count.

### Rollback
Revert the PR.

## Objective
Make sure no strategy subclass can block, delay or re-price an exit, including the fail-closed `stop_missing` exit added by #122 and the stop-loss itself.

## Background (verified in the pinned Freqtrade 2026.11 source, `freqtradeorg/freqtrade:2026.11@sha256:a12ed0f7…`)
- `freqtradebot.py` (`execute_trade_exit`, about line 2328) and `optimize/backtesting.py` (about line 918) call `strategy.confirm_trade_exit(...)` for every exit except liquidation (and partial exits in backtesting). If it returns False the exit is refused ("User denied exit"). That covers `custom_exit` (`stop_missing`), exit signals, ROI and a stop-loss that is not on the exchange.
- `custom_exit_price` sets the limit price of an exit order. The base uses `"exit": "limit"`, so a strategy could price the exit far from the market and keep the trade open.
- `order_types` is a class-level dict. `FORBIDDEN_FLAGS` covers only booleans, so a strategy can replace it, for example turning `stoploss_on_exchange` off or changing the stop-loss order type.
- `engine/strategy/guards.py` `FORBIDDEN_OVERRIDES` today lists neither `confirm_trade_exit` nor `custom_exit_price`, and nothing checks `order_types`.

## Technical requirements
1. Add `confirm_trade_exit` and `custom_exit_price` to `FORBIDDEN_OVERRIDES`. The base does not define them, so Freqtrade's defaults (accept the exit; use the proposed rate) apply.
2. Refuse any subclass (or mixin before the base) that defines `order_types`, or require it to equal the base's dict exactly; the refinement picks one. Consider the same for `order_time_in_force` and `unfilledtimeout`, and decide in refinement.
3. The pre-start config guard (`engine/guard/validate_config.py`) refuses a config that overrides `order_types` (Freqtrade lets the config override it, `strategy_resolver.py`).
4. Update ADR-009's bypass table with a row for this path.

## Tests
- `engine/tests/test_strategy_guards.py`: each new forbidden override fails at class creation, also in a mixin; `order_types` change refused.
- `engine/tests/test_guard.py`: config with `order_types` refused.
- Container test (inside the pinned image): a backtest whose fixture strategy would veto exits cannot be created (import fails).

## Acceptance criteria
- A strategy that defines `confirm_trade_exit`, `custom_exit_price` or a different `order_types` fails at import with `StrategyContractError`.
- A config that overrides `order_types` is refused by the pre-start guard.
- All existing engine and container tests still pass; CI `stack` job green.

## Definition of done
Global definition of done; ADR-009 updated; progress register entry.

## Security and financial impact
Critical change (strategy code that feeds orders, A34/#125): the owner merges. No change to risk limits, sizing or `dry_run`.

## Rollback
Revert the PR; the guard returns to today's list.
