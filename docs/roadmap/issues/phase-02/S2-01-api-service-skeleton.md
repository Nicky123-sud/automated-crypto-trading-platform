# [S2-01] API service skeleton: settings, logging, errors, health

| Field | Value |
|---|---|
| ID | S2-01 |
| Phase | 2: Backend and owner dashboard |
| State | **DONE**: merged by the owner as PR #112 (`644b923`, 4 Dec 2026), all 9 CI checks green. Post-merge review: no BLOCKER or HIGH; one MEDIUM (free-text redaction) filed as TD-02 (#113) |
| GitHub | #35 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:feature`, `area:backend` |
| Depends on | Owner approval of Phase 2 (A26, given). Phase 1 closeout runs in parallel by the owner's choice; S2-01 uses none of the open closeout work. Tooling entries in docs/tooling-inventory.md (approved when the owner merges PR #109) |
| Requirements | NFR-03, NFR-10 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

| Item | Value |
|---|---|
| Branch | `feat/35-api-skeleton` |
| Owner approvals | Before starting: none beyond A26 and the merge of PR #109. Before merging: the owner merges (A23). Routine review: no money, keys or orders |
| Not dependent on O21 | The skeleton has no user model. Per-user design (O21) starts at S2-02 |
| Files (hypotheses, checked against `main` at `c490963`) | The uv workspace exists (`[tool.uv.workspace] members = ["libs/tradecore"]`): add `api` as a member. `infra/compose/compose.yaml` exists: add the `api` service. `.github/workflows/ci.yml` has `quality`, `security`, `database`, `stack` and `terraform` jobs: extend `quality` (tests and coverage) and `stack` (api healthy); do not add or remove a required check |
| Technical decision | Use the already-pinned `psycopg` 3 (async) driver with SQLAlchemy 2, not `asyncpg`, to avoid a second Postgres driver. If psycopg's async mode blocks a requirement, stop and record why before adding asyncpg |

### Contracts
- `GET /api/v1/health` returns 200 `{"status":"ok"}` with no dependency checks.
- `GET /api/v1/ready` returns 200 `{"status":"ready","checks":{"database":"ok","redis":"ok","migrations":"ok"}}`, or 503 with the failing check named as `"fail"`. It never includes connection strings or error text.
- Every error body is `{"code": str, "message": str, "request_id": str}`. Unhandled errors return `code: "internal_error"`.
- Every response has an `X-Request-ID` header (generated if the request had none; a supplied value is accepted only if it is at most 64 characters from `[A-Za-z0-9-]`).
- No database migration.

### Failure modes
| Failure | Required behaviour |
|---|---|
| Required setting missing or invalid | Process exits at start with the setting name only (never its value) |
| Database or Redis unreachable | `/health` stays 200; `/ready` returns 503 within 2 seconds (per-check timeout) |
| Migrations not at head | `/ready` returns 503 with `migrations: fail` |
| Unhandled exception | 500 with `internal_error` and a request ID; traceback only in the log, with secrets redacted |
| Log record carries a secret-like key or an `Authorization` / `Cookie` header | Value replaced with `[REDACTED]` before it is written |

### Implementation increments
1. Workspace member, settings and app factory, with unit tests.
2. Logging and redaction, with tests for every pattern.
3. Error model and request ID middleware, with tests.
4. Health and readiness, with dependency checks mocked up and down.
5. Dockerfile and compose service; extend the CI `stack` job.
6. Docs: SYSTEM_ARCHITECTURE.md API section, DEVELOPMENT_SETUP.md, tooling inventory versions, progress register, BACKLOG (`IN REVIEW`).

### Test commands
```sh
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q --cov=tradeapi --cov-fail-under=90 api/tests
uv run pytest -q
python .github/scripts/governance_check.py && pre-commit run --all-files
docker compose -f infra/compose/compose.yaml up -d --wait api   # local, optional; CI stack job is the evidence
```

### Evidence artefacts
CI run link (quality and stack jobs), coverage figure for `tradeapi`, the `/ready` 503 and 200 test names, the redaction test output.

### Migration and backward compatibility
None. New service only; nothing existing changes behaviour.

### Rollback
Revert the PR. No data or migration is involved.

## Objective
Create the `api/` service that every later endpoint builds on: typed settings, structured JSON logging with secret redaction, one error model, and health and readiness endpoints, running in the local stack.

## Business justification
Auth, audit, halt control and every dashboard view depend on one well-behaved service. Getting logging redaction and the error model right first prevents secrets or stack traces from leaking later.

## Technical requirements
- `api/` is a uv workspace member (`api/pyproject.toml`, package `tradeapi`), Python 3.12, mypy strict, ruff.
- App factory `create_app(settings)`; settings via pydantic-settings from the environment only. Fail at start if a required setting is missing.
- Logging: JSON lines (structlog) with `request_id`, `route`, `status`, `latency_ms`. A redaction processor masks keys matching `secret|token|password|key|authorization|cookie`.
- Errors: one exception handler that returns `{"code", "message", "request_id"}`. Internal details are logged, never returned.
- `GET /api/v1/health` (liveness, no dependencies) and `GET /api/v1/ready` (database and Redis reachable, migrations at head).
- Dockerfile: multi-stage, non-root user, pinned base image digest. Compose service `api` bound to 127.0.0.1.

## Implementation scope
**In:** skeleton, logging, errors, health, Dockerfile, compose service, CI coverage of the new package.
**Out:** authentication (S2-03), business endpoints (S2-08).

## Files or components
`api/pyproject.toml`, `api/src/tradeapi/{__init__,app,settings,logging,errors,health}.py`, `api/tests/`, `api/Dockerfile`, `infra/compose/compose.yaml`, `pyproject.toml` (workspace), `uv.lock`, `.github/workflows/ci.yml`, `docs/tooling-inventory.md`.

## Dependencies
Phase 1 complete; tooling inventory entries approved.

## Security considerations
Redaction is tested against every pattern above. The default bind is 127.0.0.1. No debug mode in any shipped config. The OpenAPI docs UI is disabled outside local development.

## Testing requirements
- Unit tests: settings validation, redaction, error handler (no stack trace in the body), health and ready responses with dependencies up and down (mocked).
- CI `stack` job: the `api` container becomes healthy.
- Coverage ≥ 90% for `tradeapi`.

## Acceptance criteria
- `docker compose up` brings `api` to healthy.
- `/ready` returns 503 when the database is stopped and 200 when it is back.
- A log line produced from a request carrying `Authorization: Bearer abc...` contains no token.
- An unhandled exception returns `{"code":"internal_error",...}` with a request ID and no traceback.

## Definition of done
Global definition of done ([DEFINITION_OF_DONE.md](../../../quality/DEFINITION_OF_DONE.md)), plus the CI `stack` job evidence that `api` is healthy.

## Documentation updates
`docs/architecture/SYSTEM_ARCHITECTURE.md` (API section: actual module layout), `docs/development/DEVELOPMENT_SETUP.md` (how to run the API), tooling inventory, progress register.

## Pull request expectations
Branch `feat/<issue>-api-skeleton`; one PR; template complete; CI green; the PR lists the new dependencies with versions.

## Risks and rollback
Low. Rollback: revert the PR. No migration is involved.

## Evidence (4 Dec 2026, branch `feat/35-api-skeleton`)

| Acceptance criterion | Evidence |
|---|---|
| `docker compose up` brings `api` to healthy | CI `stack` job: "Start stack and wait for health checks" (`up -d --wait`, api healthcheck on `/api/v1/health`). Run link in the PR |
| `/ready` returns 503 when the database is stopped and 200 when it is back | Unit: `test_ready_returns_503_naming_the_failing_check`, `test_ready_goes_from_503_to_200_when_the_database_returns`, `test_hanging_dependency_fails_within_the_timeout`, `test_real_checks_fail_closed_when_nothing_is_listening`. CI `stack`: "API readiness follows the database (S2-01)" stops and restarts `db` |
| A log line from a request with `Authorization: Bearer ...` contains no token | Unit: `test_authorization_header_never_reaches_the_log`, `test_every_sensitive_key_pattern_is_redacted` (one case per pattern), `test_credentials_inside_text_are_scrubbed`, `test_traceback_is_scrubbed`. CI `stack`: "API logs never contain a bearer token" greps the container log for a random token |
| An unhandled exception returns `{"code":"internal_error",...}` with a request ID and no traceback | Unit: `test_unhandled_exception_returns_internal_error_without_traceback` |

Local results: 88 API tests passed, `tradeapi` coverage 100% (gate 90%); full suite 1,258 passed, 2 skipped; ruff, mypy strict, Bandit, pip-audit and governance all clean.
