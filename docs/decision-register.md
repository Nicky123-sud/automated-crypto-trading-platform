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
| A10 | Roles and ownership | Superseded by A27 (user model) | The owner holds every role; personal use, own funds; no third-party capital. Still true for the platform-owner role; the single-user part is replaced by A27 | Done |
| A11 | Code repository | Approved | GitHub repository under Nicky123-sud; owner controls collaborators. **Changed to public by the owner on 2 Dec 2026** for GitHub integration | Done |
| A12 | GitHub plan and branch controls | Approved | GitHub Free, public repository. `main` protected by the ruleset in `docs/governance/main-ruleset.json` (pull request + passing `governance-checks`, no force-push or deletion, squash only). Applied by the owner and verified active (ruleset 28615675, no bypass) on 2 Dec 2026. Earlier position (private, process-only) superseded 2 Dec 2026 | Sprint 1 day 1 |
| A13 | Trading pairs | Approved, amended by A30 | BTC/USDT and ETH/USDT only in v1 (was P2). Amended 5 Dec 2026: BNB/USDT added (A30) | Done |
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
| A25 | Issue publication | Approved | All Phase 2 to 9 specifications are published as GitHub issues now (owner, 3 Dec 2026, 06:30 UTC: "complete all documentation all issues to github"), replacing the per-phase publication rule. Issues #35 to #107 carry the label `status:not-authorised`. **Publishing is not phase approval:** every phase still needs the owner's written approval, and a ticket is refined to the full standard before it can be READY. Claude Code works only on the single READY ticket | Done (issue #108) |
| A26 | Phase 2 start | Approved | Owner, 3 Dec 2026, 21:56 UTC: "phase 2 approved". Phase 2 (backend and owner dashboard, S2-01 to S2-12) is authorised, one READY ticket and one PR at a time. Phase 1 closeout (CO-1, CO-3, CO-4, CO-5, CO-9) continues in parallel, as offered on the decision card. The S2-01 libraries in docs/tooling-inventory.md are approved when the owner merges PR #109. Still NOT authorised: Phases 3 to 9, risk-limit changes, real money, production credentials, live deployment, `terraform apply`, cloud cost and testnet order experiments (O18) | Done (S2-01 READY) |
| A27 | User model: multiple users, non-custodial | Approved | Owner, 3 Dec 2026, 22:17 UTC, on the decision card: "Many users from Sprint 2"; restated in the project chat at 22:18 UTC: "The system should allow multiusers as other users will use the system in their trading". Each user trades their own exchange account with their own key; the platform never pools, holds or moves users' funds; invite-only. Per-account data isolated by row-level security; per-account risk limits capped at the approved 0.5% / 10% / 2%; per-account halt plus a platform-wide halt. Real money for any user other than the owner also needs the legal opinion covering third-party users and O22. Details: [ADR-012](adr/ADR-012-multi-user-non-custodial.md) (Provisional until merged). Supersedes A10's single-user scope | Phase 2 tickets reworked; S2-13, S2-14 added (#110, #111) |
| A28 | Row-level security scope for sessions and memberships | Approved | Owner, 4 Dec 2026, during the S2-02 implementation session (reported in PR #116): `sessions` and `account_memberships` are scoped by the signed-in user (`app.user_id`), not by `app.account_id`, because a session has no account and login must read a user's sessions and memberships before an account is chosen. Writes to `account_memberships` stay limited to the active account. A refinement of the S2-02 contract within ADR-012; no Approved decision changes. Follow-up, technical and not an owner decision: a request that holds only a session cookie must find its session through a narrow lookup by session hash (issue #115), designed in S2-03 | S2-02 (PR #116); #115 in S2-03 |
| A29 | Phase 3 research in parallel with Phase 2 (was O24) | Approved | Owner, 5 Dec 2026, 12:19 UTC, on the decision card "Start strategy research now, alongside the rest of Phase 2?": "Yes, run research in parallel". Scope: research tickets S3-01 to S3-06 and S3-08 only, as a second track with its own single READY ticket next to the Phase 2 track. **Conditions:** O15 and O16 decided first; results and tuned parameters stay out of the public repository (S3-10); S3-07 (C6), S3-09 (needs S2-05) and S3-10 storage location stay gated as written. Not live-trading or testnet-order permission | Owner |
| A30 | BNB/USDT as a third pair (was O23) | Approved | Owner, 5 Dec 2026, 12:20 UTC: "Add also BNB". Approved pairs are BTC/USDT, ETH/USDT and BNB/USDT, spot only. [ADR-013](adr/ADR-013-bnb-usdt-third-pair.md). Each pair still passes G1/G2 on its own evidence before it is traded; an allowed pair is not a validated pair | ADR-013 |
| A31 | Personal data in public documents (was O15) | Approved | Owner, 5 Dec 2026, 13:48 UTC, on the decision card: "Pseudonymise from now on". New and edited documents name the owner as "the owner" (the GitHub login stays, because it is the repository path). History already public is not rewritten | Owner |
| A32 | Strategy code in the public repository (was O16) | Approved | Owner, 5 Dec 2026, 13:48 UTC, on the decision card: "Framework public, strategies private". The research framework (strategy base, realism layer, cost model, backtest runner, walk-forward) and generic candidate strategies with default parameters may be committed. Tuned parameters, optimisation output, backtest and walk-forward results, and trained models never enter this repository (S3-10 private storage). The licence (including Freqtrade GPL-3.0 obligations) is settled in the legal review (O5); until then the repository has no licence file | Owner |
| A33 | Database-backed API tests in CI | Approved | Owner, 5 Dec 2026, during the S2-03 implementation session (recorded as A29 in PR #120 before its rebase; renumbered because main assigned A29 to the research track): the `quality` job runs TimescaleDB and Redis service containers, and only its existing "API tests with coverage gate" step receives `DATABASE_URL`, `REDIS_URL` and `REQUIRE_DB=1`, so the auth tests run against real services and count toward the `tradeapi` >= 90% gate. Widens S2-03's CI scope beyond the `stack` job; no check is removed or weakened | S2-03 |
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
| O14 | Machine-user account for Claude Code | Open | Recommended so PRs are not authored as the owner and the owner can review them | Sprint 1 |
| O17 | Gate G4 (small live to scale-up) | Open | The SDLC document defines G4; the owner's instructions name G1 to G3. Options: keep G4 as the Phase 8 to 9 gate, or fold it into Phase 9 acceptance | Before Phase 8 |
| O18 | M19 testnet order probe | Open | `spikes/m19/stop_orders.py probe` places and cancels testnet orders. Not authorised; needs a separate explicit owner message (constitution section 10) | Sprint 4 (ADR-010 stays Provisional until then) |
| O19 | Recorder evidence format | Decided | Accepted: the owner chose "Accept (O19)" on 4 Dec 2026, 01:54 UTC. Five chained segments (run 47004145959; 24 h 13 min, gaps of 38 to 48 s at four handovers) meet S1-09 "24 hours unattended" | Done (PR #26) |
| O20 | Issue #29 CodeQL alerts | Decided | Fix-forward: the owner chose the code fix and asked for the merge of PR #34 (3 Dec 2026, 21:56 UTC); merged as `c490963` | Done; the owner confirms the alerts closed (CO-7) |
| O21 | User model (single owner or multiple users) | Decided (A27) | Many users from Sprint 2, each on their own exchange account (owner, 3 Dec 2026, 22:17 UTC) | Done |
| O22 | Legal and data protection for other users | Open | Before any user other than the owner trades real money: (a) the legal opinion (S8-01) covers offering the platform to third parties in Kenya, including whether it needs a licence; (b) personal-data obligations for users' data, for example registration with Kenya's Office of the Data Protection Commissioner under the Data Protection Act 2019, a privacy notice and user terms. Testnet and paper use by invited users can start earlier | Before the first other user's live start (Phase 8) |
| C6 | Capped DCA under ADR-009 | Open | DCA through Freqtrade position adjustment would skip the risk callback. Options: drop DCA from v1, or DCA as separate risk-approved entries (S3-07) | Phase 3 |

**Numbering note (3 Dec 2026).** The owner's 3 Dec status audit and master instructions call the owner-merges rule "A21". In this register A21 is the operating constitution, A22 the draft routine-merge policy (not adopted) and **A23 the owner-merges rule**. Any reference to "A21 merge authority" in those two documents means A23.

## Owner decision queue

Ordered by deadline. A recommendation is Claude's advice, never an approval. Only the owner changes a status, in writing.

| ID | Decision | Options | Recommendation | If delayed | Deadline | Blocks |
|---|---|---|---|---|---|---|
| O22 | Legal and data protection for other users | Commission the legal opinion to cover third-party users and data protection, or keep other users on testnet and paper only | Cover both in the S8-01 legal opinion; keep other users off real money until then | Other users cannot go live | Before Phase 8 | Live start for other users |
| O17 | G4 disposition | Keep G4 as Phase 8 to 9 gate; fold into Phase 9 acceptance | Keep G4 as written in the SDLC document | Documentation inconsistency only | Before Phase 8 | Nothing now |
| O18 | M19 order probe | Authorise in a separate message; defer to Sprint 4 | Defer to Sprint 4 unless ADR-010 evidence is wanted earlier | ADR-010 stays Provisional | Sprint 4 | S4-11 design confidence |
| Phase 2 | Phase 1 closure and Phase 2 start | Approve in writing after the Phase 1 report | Approve once CO-1 to CO-8 close | All Sprint 2 work | After CO-9 | Sprint 2 |
| O14 | Machine user for Claude Code | Create one; keep PRs authored as the owner | Create before Sprint 2 | Weak separation of duties | Sprint 2 start | Nothing technically |
| O7 | External code reviewer | Name a provider | Name during Sprint 2 | G3 slips | Phase 2 exit | S7-06, G3 |
| O2 / P1 | Final exchange (Kenya access, sub-accounts, IP-locked keys) | Binance; Kraken (cancel-only permission); others | Keep Binance testnet for development; decide final by Sprint 3 | Calibration uses wrong fee tiers | Sprint 3 | S3-03, S7-01 |
| C6 | Capped DCA | Drop from v1; separate risk-approved entries | Drop from v1 (simplest safe option) | S3-07 cannot start | Phase 3 | S3-07 |
| P3 / ADR-001, ADR-009 | Freqtrade as execution engine with mitigations | Keep with Sprint 4 mitigations; replace | Keep; mitigations tested in S4-09 | None until Sprint 4 | Sprint 4 start | S4-09 |
| P5, P6, P9, ADR-003, -004, -007 | Risk service, watchdog authority, kill-switch ladder | Approve as proposed; amend | Approve at Sprint 4 start | Sprint 4 blocked | Sprint 4 start | S4-02 onward |
| O4 | Exit rule when protected exits fail | A: market-sell remainder with alert; B: hold behind exchange stops | A | L3 ladder cannot be finished | Sprint 4 | S4-08 |
| O12 | Daily-loss reset time | 00:00 UTC; 00:00 Nairobi | 00:00 UTC (matches the exchange day and candles) | Daily limit cannot be implemented | Sprint 4 | S4-05 |
| O1 | Profit split ratio | Owner sets a ratio; no default exists | No recommendation (owner's financial choice) | No sweep instruction is ever produced | Sprint 4 | S4-13 split part |
| O10 | Capital-floor ratchet | No ratchet; ratchet on new highs; ratchet on owner instruction | No ratchet in v1 (simplest, matches A4) | Floor logic cannot be finished | Sprint 4 | S4-03 |
| P12 | Hosting budget up to $80 a month and `terraform apply` | Approve; lower; defer | Decide at Sprint 6 start | Sprint 6 blocked | Sprint 6 start | S6-01 |
| O11 | G3 tolerances | Proposal: paper net return within 30% of backtest, slippage within 2× model | Approve the proposal or set tighter values | G3 cannot be assessed | Sprint 6 | S7-01, S7-08 |
| P16 | Database hosting | Self-host Postgres and TimescaleDB on EC2; Timescale Cloud | EC2 self-host | None until Sprint 6 | Sprint 6 | S6-02 |
| O8 | Penetration-test provider and budget | Name a provider | Engage during Sprint 6 | G3 slips | Sprint 7 | S7-07 |
| O5 | Legal opinion (Kenya VASP Regulations 2026) | Engage counsel | Start by Sprint 6; long lead time | G3 slips | Before G3 | S8-01 |
| O13 | Maintenance and response targets | Owner defines | Draft in S9-03, approve before G3 | G3 slips | Before G3 | S9-03 |
| O3 | Starting and small-live capital | Owner sets | No recommendation | Phase 8 cannot start | Sprint 8 | S8 |
| O9 | Tax treatment | Engage a tax adviser | Start with O5 | Phase 8 cannot start | Sprint 8 | S8-01 |

Real money, production credentials, withdrawal permission, production deployment and capital transfers each need their own separate written approval and are never implied by any decision above.
