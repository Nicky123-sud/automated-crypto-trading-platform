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
| A11 | Code repository | Approved | GitHub repository under Nicky123-sud; owner controls collaborators. **Changed to public by the owner on 2 Dec 2026** for GitHub integration | Done |
| A12 | GitHub plan and branch controls | Approved | GitHub Free, public repository. `main` protected by the ruleset in `docs/governance/main-ruleset.json` (pull request + passing `governance-checks`, no force-push or deletion, squash only). Applied by the owner and verified active (ruleset 28615675, no bypass) on 2 Dec 2026. Earlier position (private, process-only) superseded 2 Dec 2026 | Sprint 1 day 1 |
| A13 | Trading pairs | Approved | BTC/USDT and ETH/USDT only in v1 (was P2) | Done |
| A14 | Grid strategy | Approved | Excluded from v1 (was P8; ADR-006 remains the rationale) | Done |
| A15 | Owner approval of live configuration changes | Approved | Required (FR-32 is Must) | Done |
| A16 | Language runtime | Approved | Python 3.12 | Done |
| A17 | Market and leverage | Approved | Spot only; leverage and futures prohibited in v1 | Done |
| A18 | Independent security review before live | Approved | Required (with A7) | Before Gate G3 |
| A19 | Phase 0 package and Sprint 1 start | Approved | Owner approved the Phase 0 package and the start of Sprint 1 on 3 Dec 2026, asking for maximum automation. Sprint 1 only; later phases, risk-limit changes, real money, production credentials, infrastructure and cloud costs each need separate approval | Done |
| A20 | Who merges Sprint 1 pull requests | Superseded by A23 | Claude merges every Sprint 1 PR once CI is green (owner's choice, 3 Dec 2026). Exceptions in CLAUDE.md. Residual risk: no human reviews money or risk code before it reaches `main`; the external review before real capital (A7) is unchanged | Sprint 1 |
| A21 | Claude Code operating constitution | Approved | Owner's written Engineering Operating Constitution (3 Dec 2026), stored unchanged in `docs/governance/CLAUDE_CODE_CONSTITUTION.md`; applies to every session. Adds: explicit authorisation for every order-generating testnet experiment; live/testnet/simulated/unavailable data labels; Phase 0–9 structure stays authoritative. Reconciliation notes (G4 retained pending owner confirmation) are at the end of that file | Done |
| A22 | Pull-request merge authority | **Not adopted; superseded by A23** (the owner's written rule of 3 Dec 2026, 04:40 UTC: the owner merges every PR; recorded in PR #31). Draft kept as a record | Claude may merge eligible routine PRs when all nine conditions in `docs/governance/MERGE_POLICY.md` hold; owner approval is required for strategies/execution, orders, risk/sizing/limits, capital/ledger, auth/security architecture, credentials/API permissions, deployment/spend, and scope/architecture/governance changes. Every automatic merge is logged in `docs/governance/MERGE_LOG.md`. Supersedes A20; amends constitution section 5 (Amendment 1). Interpretation notes I1–I4 await the owner's confirmation | Done |
| A23 | Merge authority | Approved | The owner keeps final merge authority for every pull request, on all branches and in all phases (owner, 3 Dec 2026, in writing at 04:40 UTC; supersedes A20 and the draft routine-merge policy recorded as A22 in PR #28, which was never approved). A21 and A22 are numbered by PR #28 (constitution; draft policy). Claude may review, run every test and security check, fix issues and recommend approval, but never merges without the owner's explicit approval. Passing CI is not owner approval. Routine low-risk changes: concise review summary and approval request. Trading engine, risk controls, capital accounting, exchange integration, security, credentials, deployment or financial calculations: detailed review, then wait for explicit approval | Done |
| A24 | Repository visibility | Approved | **Public**, as A11 and A12 (owner, 3 Dec 2026, 05:34 UTC). The repository was private from 04:31 to about 05:00 UTC on 3 Dec; the owner first chose to keep it private, then made it public again and confirmed public. Verified via API at 05:33 UTC: `visibility: public`, ruleset 28615675 `enforcement: active`, `main` protected. No commit reached `main` during the private interval (`main` stayed at `ea723b6`). Residual risk: CodeQL and secret-scanning settings are not readable by Claude's token, so the owner confirms they are back on. The public-repository hygiene rules in CLAUDE.md apply | Done |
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
| P15 | Static analysis | Provisional | Public repository makes CodeQL and GitHub secret scanning with push protection available free: CodeQL + Semgrep CE + Bandit, and gitleaks in pre-commit. CodeQL default setup must be re-confirmed by the owner after the private interval on 3 Dec (A24) | Sprint 1 |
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
