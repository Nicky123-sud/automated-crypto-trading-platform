# 3. Technical architecture assessment

**Status: PROPOSAL.** Assessed against `main` at `41c58aa` and open PRs on 10 Dec 2026.

## 3.1 Stack (the owner's list against the repository)

| Component | In the repository | Assessment |
|---|---|---|
| Python 3.12 | Yes, every package (`pyproject.toml`, `uv.lock`) | Keep |
| FastAPI | `api/` and `risk/` services | Keep; two services, separate processes (ADR-003) |
| CCXT | **Not a direct dependency.** Reached only inside Freqtrade; PR #219 uses the standard library | Keep it that way (ADR-014): no second CCXT order path |
| Freqtrade | Pinned image, dry-run only, strategy base and guards (ADR-001, ADR-009) | Keep as the only order placer |
| Next.js / React | `web/` (login, Overview) | Keep |
| PostgreSQL + TimescaleDB | Migrations 0001 to 0016, forced RLS, hypertables for market data | Keep; self-host on EC2 proposed (P16) |
| Redis | Public price relay only | Keep; never a store of record for money or orders |
| LightGBM / FreqAI | Not added; S5-01 (#74) decides FreqAI vs standalone LightGBM | Decide in S5-01; veto-only (S5-07) |
| TradingView Lightweight Charts | Overview candle chart (`CandleChart.tsx`) | Keep |
| Docker | Compose stack, CI `stack` job | Keep |
| AWS | S3 Terraform module validated, never applied (A58); no spend approved | P12 / S6-01 first |
| WebAuthn / passkeys | `webauthn==3.0.1`, migration 0006 step-up; screens in #221 | Keep; finish S2-05b |

No stack change is recommended.

## 3.2 Execution authority: Freqtrade versus CCXT (the owner's question)

**Finding (VERIFIED).** Freqtrade places orders through its own CCXT layer. PR #219 (S4-10, unmerged) adds a second
signed Binance testnet client, `engine/execution/client.py`, with `place`, `cancel`, `amend` and lookups, and
states that "callers (the kill-switch ladder, cancels)" will use it; S4-07b and S4-08 plan to cancel orders through
it. Two writers on one account create these risks: duplicate entries if both place; one cancelling the other's
order without the other knowing; reconciliation that cannot tell which component intended an order; and a second
place path that bypasses Freqtrade's `confirm_trade_entry` and therefore the risk service.

**Recommendation: [ADR-014](../../adr/ADR-014-single-order-submission-authority.md) (Provisional).**
Freqtrade is the only component that places or amends orders, entries, exits and stops alike. The platform's client
is restricted to reads, lookups, reconciliation and **cancelling entry orders** when a halt is set, which is needed
precisely when Freqtrade is down. `place` and `amend` in `engine/execution` stay test-harness only (testnet probe
and the `testnet_orders` tests), unreachable from any service, enforced by an import-boundary test. This is the
smallest change: it narrows PR #219 instead of rewriting it, and keeps ADR-001.

## 3.3 Service boundaries

| Boundary | State | Risk | Smallest safe change |
|---|---|---|---|
| Strategy to exchange | Structural test forbids it (S3-01) | Low | None |
| Freqtrade to risk service | Not wired (S4-09) | **High** until done: today refuse-all | S4-09 with TD-21 re-check and 1 s timeout |
| Risk service authentication | HMAC caller auth (TD-17); key rotation TD-20 in PR #225 | Medium | Merge #225 |
| Platform client to exchange | PR #219 | **High** (C-1) | ADR-014 import boundary; R1 to R4 fixes |
| API to risk data | Owner-write routes with step-up (`/capital/*`) | Low | Same pattern for allocation policy |
| Watchdog | Not built; ADR-004 read-only key | High before real money | S6-06 to S6-08 |

## 3.4 Database

Strong: append-only ledger and transitions, forced RLS on every per-account table with cross-account tests,
`SECURITY DEFINER` write functions, frozen migration hashes, one head. Gaps: no positions table; the
`capital_ledger` CHECK list does not include allocation entry types, so adding them needs a migration that alters
a constraint (a **critical** migration under the #125 rule); recommend new tables (`allocation_policies`,
`allocation_runs`, `allocation_lines`) instead of widening `capital_ledger`, so the existing table stays frozen.
`capital_ledger` gained `account_id` (NOT NULL) with forced RLS and an `account_isolation` policy in migration 0002 (VERIFIED), so per-account postings need no schema change to that table.

## 3.5 Security

Verified controls: gitleaks, Bandit (scope widened by TD-27 PR #229), Semgrep, pip-audit, CodeQL, Trivy (in
#181), Checkov; keycheck refuses withdrawal, transfer and margin permissions; testnet host allowlist in #219; keys
from the environment only, never in CI (A46). Open: TD-14/TD-16 image findings, TD-15, TD-03 proxy rate limit,
S2-12 threat model, external review (O7) and pen test (O8).

## 3.6 Infrastructure

Local only. Before any hosted paper run: S6-01 (spend approval, P12), S6-02 deployment via OIDC and SSM, S6-03
backups and restore drill, S6-04 alerts, S6-06 watchdog in a separate account. NFR-09 says under $60 a month while
P12 asks for up to $80: an inconsistency for the owner to settle at S6-01.

## 3.7 Architectural risks and smallest safe changes (summary)

1. Dual order authority: ADR-014 (no new code path; narrows #219).
2. No position service between fills and ledger: a position read model as S4-12 Part C (#70; no new issue).
3. Allocation absent and sizing on full equity: S4-13 refined plus eligible trading equity in S4-04 sizing input.
4. Stale architecture docs (C-2, C-5, C-8, C-9): one docs sync PR.
5. Freqtrade database is a cache, not a record (ADR-011): reconcile from the exchange, never from Freqtrade alone.
