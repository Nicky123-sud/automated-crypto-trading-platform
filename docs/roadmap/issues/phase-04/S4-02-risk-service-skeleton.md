# [S4-02] Risk service skeleton and approval contract (fail closed)

| Field | Value |
|---|---|
| ID | S4-02 |
| Phase | 4: Risk and execution |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt (A38) |
| GitHub | #60 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk` |
| Depends on | S4-01; S2-01 patterns |
| Requirements | ADR-003 (P5), FR-21, NFR-02, NFR-06 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `5836ef0`. Phase 4 development is authorised (A37, 7 Dec 2026); this ticket places no order and holds no key.

| Item | Value |
|---|---|
| Branch | `feat/60-risk-service` |
| Owner approvals | Before starting: none. Before merging: **critical** (risk engine, role migration, new service): the owner's "merge N" |
| New dependencies | None beyond the approved API stack (FastAPI, uvicorn, SQLAlchemy, psycopg, structlog) reused as a new uv workspace member `risk` |
| Migration | Yes: the next free revision at implementation time (the spec's "0005" is taken; today it is `0007` or `0008`, depending on whether S2-13a lands first). Creates role `risk_app` (NOLOGIN, NOBYPASSRLS) and table `risk_approvals` with `account_id`, RLS and a cross-account test (TD-08 rule) |
| Files (hypotheses) | `risk/pyproject.toml`, `risk/src/riskengine/{app,contracts,pipeline,store}.py`, `risk/Dockerfile`, `risk/tests/`, `db/migrations/versions/00NN_risk_service.py`, `db/tests/`, `infra/compose/compose.yaml`, `pyproject.toml` (workspace member, mypy files, testpaths, no-float list), `.github/workflows/ci.yml` (coverage gate for `riskengine`) |
| Facts from the code | `risk_events` exists (0001) with `account_id` and RLS (0002); `halt_state` has a clear-guard trigger allowing only its owner role to clear (0002); `trading_app` and `api_app` exist; there is no `risk/` directory yet |

### Decisions (refinement)
1. **The contract carries `account_id`** (ADR-012). Every approval row and every risk event belongs to one account; RLS by `app.account_id`, as for the other per-account tables.
2. **Refuse-all pipeline.** Every request is persisted with decision `refuse` and reason `not_implemented`. Validation failure, database failure and any exception also answer `refuse` (HTTP 200 with a refusal body, or 503 that the caller must treat as refuse; the contract says which, and S4-09 relies on it).
3. **`risk_app` grants:** INSERT and SELECT on `risk_approvals` and `risk_events`; SELECT and set-only UPDATE on `halt_state` (the existing guard already stops it clearing). No grant on `capital_ledger`, users, sessions or keys.
4. **Network:** compose service `risk` on the internal network, no host port; the API does not call it in this ticket.
5. **Coverage:** `riskengine` gated at 80% in its own CI step, 95% target on calculations (none yet).

### Failure modes
| Failure | Behaviour |
|---|---|
| Malformed body, float value, unknown symbol, sell side | `refuse` with a reason; persisted |
| Database unreachable | `refuse` (or 503 per the contract); never approve |
| Unhandled exception | `refuse`; logged without request secrets |

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q risk/tests
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q db/tests risk/tests
docker compose -f infra/compose/compose.yaml up -d --build risk   # healthy in the stack (CI stack job)
```

### Acceptance criteria
Every request gets a persisted `refuse`; every error path refuses; `risk_app` cannot read another account's approvals or clear a halt (database tests); the service is healthy in the CI `stack` job; coverage gate passes.

### Evidence artefacts
CI run link; migration up/down output; the stack job's health line.

### Rollback
Revert the PR; the downgrade drops `risk_approvals` and `risk_app`.

## Objective
Create the separate `risk/` service with its own database role, a versioned approval contract and persisted approval records. Any internal error answers "refuse".

## Business justification
ADR-003: a separate service cannot be changed by editing a strategy, can be tested in isolation, and turns its own outage into "no new trades" rather than "unchecked trades".

## Technical requirements
- `risk/` is a uv workspace member (package `riskengine`), FastAPI, internal network only (compose network; no host port in production).
- Contract `riskengine.contracts.v1`:
  - `ApprovalRequest{request_id, strategy, config_version, symbol, side:"buy", entry_price, stop_price, signal_ts}`;
  - `ApprovalResponse{decision:"approve"|"refuse", quantity?, client_order_id?, reasons[], risk_amount?, approval_id}`.
  - Decimal strings throughout.
- `POST /v1/approvals`: in this issue the decision is computed by a placeholder pipeline that **refuses everything** with reason `not_implemented`. The real checks arrive in S4-03..S4-06; this issue proves the plumbing and the fail-closed path.
- Every request and decision is persisted to `risk_approvals` (migration 0005, first part).
- The `risk_app` role: INSERT and SELECT on `risk_approvals` and `risk_events`; set-only on `halt_state`.
- A latency histogram is logged; p99 must stay well under 1 s locally.

## Implementation scope
**In:** service, contract, persistence, refuse-all pipeline, Dockerfile, compose.
**Out:** checks (later issues), Freqtrade client (S4-09).

## Files or components
`risk/pyproject.toml`, `risk/src/riskengine/{app,contracts,pipeline,store}.py`, `db/migrations/versions/0005_risk.py`, `risk/tests/`, `infra/compose/compose.yaml`.

## Dependencies
S4-01.

## Security considerations
No exchange key of any kind in this service at this stage. An input validation failure is a refusal, never an exception that could be misread upstream.

## Testing requirements
- Contract validation (malformed, float values, unknown symbol, sell side are all refused).
- Persistence.
- Pipeline exception leads to a refusal.
- Coverage ≥ 80%, with a 95% target on calculations.

## Acceptance criteria
- Every request gets a persisted decision.
- Every error path refuses.
- The service is healthy in the stack.

## Definition of done
Global definition of done.

## Documentation updates
[RISK_ENGINE_ARCHITECTURE.md](../../../architecture/RISK_ENGINE_ARCHITECTURE.md), `DATABASE_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-risk-service`; security-critical.

## Risks and rollback
Low, because it refuses everything by design. Rollback: revert, with a tested migration downgrade.
