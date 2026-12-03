# Decision register

Mirror of the Decision register tab in the planning blueprint (https://claude.ai/artifact/TTQWXFfixsuyBnsVKPe7zo). Last updated 3 Dec 2026 from the owner's Master Project Instruction (Approved constraints) and the GitHub plan decision. The online tab will be synced to this file.
**Approved** = stated in writing by the owner. **Provisional** = working assumption, not approved; never describe it as approved. **Open** = nobody may assume a value.

| ID | Decision | Status | Value or position | Needed by |
|---|---|---|---|---|
| A1 | Blueprint is the planning basis | Approved | Approved with eight amendments | Done |
| A2 | Authorised scope now | Approved | Planning and repository preparation only; no real money, production credentials, live deployment or financial transactions | Done |
| A3 | Risk per trade | Approved | 0.5% of equity | Done |
| A4 | Maximum drawdown | Approved | 10%; floor = starting capital x 0.90 | Done |
| A5 | Daily loss limit | Approved | 2% of start-of-day equity | Done |
| A6 | Starting and small-live capital | Approved | Deliberately undecided until Sprint 8 | Sprint 8 |
| A7 | Conditions before real capital | Approved | Independent security verification, legal review, watchdog testing, external penetration test | Before Gate G3 |
| A8 | Hard safety rules | Approved | Spot only, no leverage, no withdrawal permission, testnet/public data only in development | Done |
| A9 | Documentation labelling | Approved | Approved / Provisional / Open on every decision | Done |
| A10 | Roles and ownership | Approved | Nickson Onsombi holds every role; personal use, own funds; no third-party capital | Done |
| A11 | Code repository | Superseded by A24 | GitHub repository under Nicky123-sud; owner controls collaborators. Made public on 2 Dec 2026 for GitHub integration; returned to private on 3 Dec 2026 (A24) | Done |
| A12 | GitHub plan and branch controls | Superseded by A24 | GitHub Free, public repository, `main` protected by ruleset 28615675 (`docs/governance/main-ruleset.json`). The ruleset is kept but inactive while the repository is private on Free (A24) | Sprint 1 |
| A13 | Trading pairs | Approved | BTC/USDT and ETH/USDT only in v1 (was P2) | Done |
| A14 | Grid strategy | Approved | Excluded from v1 (was P8; ADR-006 remains the rationale) | Done |
| A15 | Owner approval of live configuration changes | Approved | Required (FR-32 is Must) | Done |
| A16 | Language runtime | Approved | Python 3.12 | Done |
| A17 | Market and leverage | Approved | Spot only; leverage and futures prohibited in v1 | Done |
| A18 | Independent security review before live | Approved | Required (with A7) | Before Gate G3 |
| A19 | Phase 0 package and Sprint 1 start | Approved | Owner approved the Phase 0 package and the start of Sprint 1 on 3 Dec 2026, asking for maximum automation. Sprint 1 only; later phases, risk-limit changes, real money, production credentials, infrastructure and cloud costs each need separate approval | Done |
| A20 | Who merges Sprint 1 pull requests | Superseded by A23 | Claude merges every Sprint 1 PR once CI is green (owner's choice, 3 Dec 2026). Exceptions in CLAUDE.md. Residual risk: no human reviews money or risk code before it reaches `main`; the external review before real capital (A7) is unchanged | Sprint 1 |
| A23 | Merge authority | Approved | The owner keeps final merge authority for every pull request, on all branches and in all phases (owner, 3 Dec 2026, in writing at 04:40 UTC; supersedes A20 and the draft routine-merge policy recorded as A22 in PR #28, which was never approved). A21 and A22 are numbered by PR #28 (constitution; draft policy). Claude may review, run every test and security check, fix issues and recommend approval, but never merges without the owner's explicit approval. Passing CI is not owner approval. Routine low-risk changes: concise review summary and approval request. Trading engine, risk controls, capital accounting, exchange integration, security, credentials, deployment or financial calculations: detailed review, then wait for explicit approval | Done |
| A24 | Repository visibility and `main` controls | Approved | **Private** on GitHub Free (owner, 3 Dec 2026; replaces the public stance in A11 and A12). GitHub Free does not enforce rulesets or run CodeQL on private repositories (API: rulesets 403 "Upgrade to GitHub Pro or make this repository public"; code scanning 403 "not enabled"). Rules, enforced by process (CLAUDE.md): every change through a pull request; `governance-checks` green before merge; only the owner merges (A23); no direct pushes to `main`, no force-push, no branch deletion of `main`; gitleaks, Bandit, Semgrep and pip-audit keep running in CI. **Residual risk:** GitHub does not technically block a direct or force push to `main`, a merge with a red check, or a pushed secret (no push protection); a mistake or a compromised token could change `main` unseen. Mitigations: owner-only merge, CI on every PR, gitleaks in pre-commit and CI, and a review of `main` history at each phase gate. Revisit by making the repository public again or upgrading to GitHub Pro (owner decision) | Done |
| P1 | Exchange for development | Provisional | Binance spot testnet; Kraken evaluated (ADR-004) | Sprint 1 |
| P3 | Execution engine | Provisional | Freqtrade, pinned, dry-run only (ADR-001) | Sprint 1 |
| P4 | Vault separation | Provisional | Trading sub-account; manual sweep by owner (ADR-002) | Sprint 4 |
| P5 | Risk engine independence | Provisional | Separate fail-closed service (ADR-003) | Sprint 4 |
| P6 | Watchdog authority | Provisional | Read-only exchange key; halt via our systems (ADR-004) | Sprint 6 |
| P7 | Backtest realism layer | Provisional | Pessimistic fills, cost model, cost-doubling stress (ADR-005) | Sprint 3 |
| P9 | Kill-switch ladder parameters | Provisional | See ADR-007 | Sprint 4 |
| P11 | Trade-permission gate thresholds | Provisional | Edge >= 1.5x round-trip cost; strategy pause after 2% or 5 straight losses (ADR-008) | Sprint 4 |
| P12 | Hosting budget | Provisional | Up to $80 a month including the watchdog account (was part of O11) | Sprint 6 |
| P13 | Range mean-reversion replaces Grid | Provisional | ADR-006 | Sprint 3 |
| P14 | Staged kill switch, manual sweep, AWS architecture | Provisional | ADR-002, ADR-007, Architecture tab | Sprint 4 to 6 |
| P15 | Static analysis | Provisional | Semgrep CE + Bandit + pip-audit in CI and gitleaks in pre-commit and CI. CodeQL and GitHub secret scanning with push protection are unavailable while the repository is private on Free (A24) | Sprint 1 |
| P16 | Database hosting | Provisional | Self-hosted Postgres + TimescaleDB on EC2. Conflict found: the SDLC document's later "RDS" option does not support TimescaleDB on RDS for PostgreSQL | Sprint 6 |
| O1 | Profit split ratio | Open | No default; owner's explicit written approval required | Sprint 4 |
| O2 | Final exchange | Open | Must serve Kenya, sub-accounts, IP-locked keys; cancel-only preferred | Sprint 3 |
| O3 | Starting and small-live capital | Open | Undecided by design | Sprint 8 |
| O4 | Kill-switch rule when protected exits fail | Open | Market-sell remainder, or hold behind exchange stops | Sprint 4 |
| O5 | Written legal opinion | Open | Kenya VASP Regulations 2026; personal-use reading to confirm | Before Gate G3 |
| O7 | External independent code reviewer | Open | Must be external | Sprint 2 |
| O8 | Penetration-test provider and budget | Open | Not named | Sprint 7 |
| O9 | Tax treatment | Open | Not assessed | Sprint 8 |
| O10 | Floor ratchet | Open | Not decided | Sprint 4 |
| O11 | Gate G3 tolerances | Open | Proposal: paper within 30% of backtest, slippage within 2x model | Sprint 6 |
| O12 | Daily-loss reset policy | Open | Proposal 00:00 UTC (was P10); Nairobi midnight is the alternative | Sprint 4 |
| O13 | Maintenance procedures | Open | Who maintains, patch cadence, exchange-maintenance windows | Before Gate G3 |
| O15 | Personal data in a public repository | Open | Owner's full name, country and plans are public. Keep, or pseudonymise documents going forward (history already public) | Sprint 1 |
| O16 | Licence for a public repository | Open | No licence = all rights reserved. Strategies built on GPL-3.0 Freqtrade may carry GPL obligations once published; include in the legal review (O5) | Before strategy code is committed |
| O14 | Machine-user account for Claude Code | Open | Recommended so PRs are not authored as the owner and the owner can review them | Sprint 1 |
