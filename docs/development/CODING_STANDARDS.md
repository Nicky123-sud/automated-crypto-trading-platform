# Coding standards

These are enforced by tooling where possible. Configuration lives in `pyproject.toml` and `.pre-commit-config.yaml`.

## 1. Python
- Python 3.12; `from __future__ import annotations`; type hints everywhere; **mypy strict** with `warn_unreachable`.
- Ruff, line length 100, rule sets `E F W I B UP S N SIM PL RUF DTZ T20`. `S` gives security lints; `DTZ` bans naive datetimes; `T20` bans `print` outside the CLIs and scripts allowed in `per-file-ignores`.
- Every timestamp is timezone-aware UTC.
- Small modules with explicit `__all__`; pure functions in `tradecore`; I/O at the edges.
- Errors: raise specific exceptions (`MoneyError` and similar). Never swallow an exception silently, **except** at fail-closed boundaries (the risk callback), where catching everything and refusing is the documented intent, with a comment and a test.

## 2. Money and quantities (NEW-6)
- `Decimal` only. Build values with `tradecore.money.to_decimal`, which refuses floats, bools, NaN and infinity.
- No `float()` in financial code. The `tradecore.nofloat` check runs in pre-commit and CI; new financial packages (`risk/`, `backtest/`, `ml/`) are added to it.
- Quantities round **down** to the exchange step; prices round to tick; minimum notional is checked before an order exists.
- Configuration money values are quoted strings (`"0.005"`), never TOML floats.
- The only float boundary is Freqtrade's API. It is isolated in one documented function per call site (S4-09).

## 3. Risk and safety code
- Risk limits are read through `tradecore.config` and never hard-coded elsewhere.
- Fail closed: an unknown state means refuse an entry. **Never block an exit or a stop.**
- Deterministic client order IDs; look up before retrying.
- Strategies emit signals only: no network or exchange imports; no overriding the callbacks the base class marks final.
- ML may only veto.

## 4. Configuration and secrets
- Settings come from the environment or versioned config files. Secrets come from the environment or Secrets Manager only.
- No credentials in config files; the guard refuses them.

## 5. Logging
- Structured JSON from Phase 2 onwards, with a request or event ID.
- Never log secrets, keys, tokens, cookies or full exchange responses that carry account data.
- Log every refusal with its reason; they are product data (ADR-008).

## 6. Database
- Change the schema only through Alembic migrations. Each migration has a working downgrade and tests.
- `NUMERIC` for money. Append-only tables never get UPDATE or DELETE grants.
- **Audit rows are the last statement of a transaction, and every audit-writing helper sets `lock_timeout` (TD-06).** The hash-chain trigger locks `audit_chain_head` until commit, so an audit row written early holds every other audit writer while the rest of the transaction runs. `tradeapi.auth.audit.record` sets `SET LOCAL lock_timeout = '2s'`; a timeout (SQLSTATE 55P03) rolls the whole transaction back and answers 503 `audit_busy` with `Retry-After: 1`. Audit rows are never skipped. Phase 3 and 4 writers (engine, risk, halts) follow the same rule, and their tickets cite it.

## 7. Tests
See [TESTING_STRATEGY.md](TESTING_STRATEGY.md). Every behaviour change ships with tests; financial code needs property tests and known answers.

## 8. TypeScript (Phase 2+)
`strict: true`; ESLint with no warnings; no `any` without a justification comment; money rendered from strings; no `dangerouslySetInnerHTML`.

## 9. Documentation
- Every decision is labelled Approved, Provisional or Open.
- Architecture changes need an ADR.
- Never describe a Provisional item as approved, or a planned feature as built.
