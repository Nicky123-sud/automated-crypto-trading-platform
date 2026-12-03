# Phase 1: Foundation and financial core (Sprint 1)

Milestone: "Phase 1: Foundation and financial core". Status: **Authorised (A19) and in progress.** 8 of 12 original issues merged as of 3 Dec 2026; see the [progress register](../../progress-register.md).

## 1. Objective
A reproducible, scanned and tested repository; the Decimal financial core every later service depends on; and public market data accumulating for calibration. No order of any kind, on any venue.

## 2. Scope
Repository governance, tooling, CI with independent scanners, local Docker stack (dry-run only), baseline schema, money and sizing core, metrics library, candle downloader, order-book recorder, key permission checker, spikes M18 and M19, Terraform skeleton (validate only), project knowledge base.

## 3. Features
See the issue table in section 17. Delivered so far:
- `tradecore`: money, sizing, ceilings, metrics, keycheck, no-float check;
- the pre-start guard that refuses live configurations;
- migration 0001 with an append-only ledger and audit tables and a seeded halt;
- 3 years of candles (3,737,396 rows);
- Terraform validated, with Checkov reporting 38 passed and 0 failed.

## 4. Technical architecture
uv workspace (Python 3.12) with `libs/tradecore` as a member. `engine/` wraps a pinned Freqtrade 2026.11 image. Postgres 16 with TimescaleDB 2.32.2 and Redis 8.12, all pinned by digest and bound to 127.0.0.1. Alembic migrations under `db/`. CI jobs: `quality`, `security`, `database`, `stack`, `terraform`; `governance-checks` is the required aggregate.

## 5. Dependencies
Phase 0 approval (A19, done). For the remaining work:
- the owner's Binance spot testnet key (S1-10, S1-11);
- the owner's machine, because the testnet answers HTTP 451 to GitHub runners;
- the 24-hour recorder run (S1-09).

## 6. Required files and components
`libs/tradecore/`, `engine/{guard,downloader,keycheck,recorder}/`, `db/migrations/`, `infra/{compose,terraform}/`, `spikes/`, `.github/workflows/ci.yml`, `config/risk.toml`, `docs/`.

## 7. Database changes
Migration 0001 creates:
- hypertables: `candles`, `orderbook_snapshots`, `public_trades`;
- append-only tables: `audit_log`, `risk_events`, `capital_ledger`;
- the singleton `halt_state`, seeded halted, with a guard trigger.

Details in [DATABASE_ARCHITECTURE.md](../../architecture/DATABASE_ARCHITECTURE.md).

## 8. API requirements
None. There is no HTTP API in Phase 1. Freqtrade's local web API is bound to 127.0.0.1 and uses random per-environment credentials.

## 9. Security requirements
- gitleaks in pre-commit and CI;
- Bandit, Semgrep, pip-audit and Checkov in CI;
- CodeQL, and secret scanning with push protection, were enabled on 3 Dec 2026 but are unavailable while the repository is private on GitHub Free (A24);
- the key checker refuses withdrawal, transfer, margin, futures and options permissions;
- no exchange key in CI secrets.

## 10. Unit tests
1,166 tests pass locally (3 Dec 2026), including property tests for sizing, all 1,024 permission-flag combinations, and known-answer tests for metrics.

## 11. Integration tests
- CI `database` job: migrations apply, roll back and re-apply; grants deny UPDATE and DELETE; the halt guard holds.
- CI `stack` job: compose health checks, halt state survives a database restart, the guard refuses a live config, and the M18 trace runs.

## 12. End-to-end tests
- Candle evidence run: 3,737,396 rows, then a rerun inserted 0.
- Recorder 24-hour run (S1-09, in progress).

## 13. Failure and recovery tests
- Downloader: retries on 429 and 5xx, 404 means not published, checksum mismatch is refused.
- Recorder: reconnects with backoff and resyncs on a sequence gap (PR #26).
- Key checker: fails closed on network errors and malformed responses.

## 14. Acceptance criteria
As in each S1 issue, plus the Sprint 1 exit evidence in [ACCEPTANCE_CRITERIA.md](../../project/ACCEPTANCE_CRITERIA.md).

## 15. Deliverables
The code above, ADR-009 and ADR-010, evidence runs, the knowledge base (S1-13), and a Phase 1 completion report in `docs/reports/`.

## 16. Definition of done
All 13 issues closed with evidence; completion report written; owner approves Phase 2.

## 17. Issues and status

| ID | GitHub | Title | Status |
|---|---|---|---|
| S1-01 | #2 | Repository governance and documentation baseline | Open: owner evidence (settings screenshot, a rejected direct push) |
| S1-02 | #3 | Tooling, pinned dependencies, secret scanning | Done (PR #14) |
| S1-03 | #4 | CI with coverage gates and security scans | Done (PR #16) |
| S1-04 | #5 | Local Docker stack, dry-run only | Done (PR #19) |
| S1-05 | #6 | Database schema and migrations | Done (PR #21) |
| S1-06 | #7 | Decimal money core and position sizing | Done (PR #17) |
| S1-07 | #8 | Performance metrics library | Done (PR #18) |
| S1-08 | #9 | Public candle downloader | Done (PR #23) |
| S1-09 | #10 | L2 order-book and trade recorder | PR #26 green; 24-hour evidence run in progress |
| S1-10 | #11 | Key permission checker | Code merged (PR #22); testnet run needs the owner |
| S1-11 | #12 | Spikes M18 and M19 | M18 done; M19 probe needs the owner |
| S1-12 | #13 | Terraform skeleton | Done (PR #24) |
| S1-13 | #27 | Knowledge base, roadmap and backlog | In progress |

## 18. Risks and unresolved decisions
- The testnet is geo-blocked for CI (HTTP 451). Every testnet step depends on the owner's machine.
- The owner merges every PR (A23), but the owner is not an independent reviewer of Claude's code. The external review (O7) is required before real capital.
- `main` protection is process-only while the repository is private on GitHub Free (A24 residual risk).
- O14 (machine user), O15 (personal data) and O16 (licence) are Open; O16 must be decided before strategy code is committed.
- Velocity is unmeasured. Re-baseline the roadmap at phase exit.
