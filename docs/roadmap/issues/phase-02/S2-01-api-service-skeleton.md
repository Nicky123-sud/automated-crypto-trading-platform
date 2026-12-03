# [S2-01] API service skeleton: settings, logging, errors, health

| Field | Value |
|---|---|
| ID | S2-01 |
| Phase | 2: Backend and owner dashboard |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #35 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:backend` |
| Depends on | Phase 1 complete; owner approval of Phase 2; FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2 (async), asyncpg, structlog and uvicorn added to the tooling inventory and approved |
| Requirements | NFR-03, NFR-10 |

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
Global definition of done ([ACCEPTANCE_CRITERIA.md](../../../project/ACCEPTANCE_CRITERIA.md)), plus the CI `stack` job evidence that `api` is healthy.

## Documentation updates
`docs/architecture/SYSTEM_ARCHITECTURE.md` (API section: actual module layout), `docs/development/DEVELOPMENT_SETUP.md` (how to run the API), tooling inventory, progress register.

## Pull request expectations
Branch `feat/<issue>-api-skeleton`; one PR; template complete; CI green; the PR lists the new dependencies with versions.

## Risks and rollback
Low. Rollback: revert the PR. No migration is involved.
