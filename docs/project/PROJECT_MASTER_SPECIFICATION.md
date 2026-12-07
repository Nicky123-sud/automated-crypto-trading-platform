# Project master specification

The single entry point for understanding this project. It summarises and links. It does not replace the decision register, which wins over every other document.

Last updated: 3 Dec 2026 (issue #27). Labels: **Approved** (owner said so in writing), **Provisional** (working assumption), **Open** (nobody may assume a value).

## 1. Charter

| Item | Position | Status |
|---|---|---|
| Purpose | A self-hosted, unattended crypto **spot** trading system used by the owner and invited users, each trading their own exchange account. It caps losses at written limits per account and ring-fences profits. It is not offered to the public and does not promise that capital cannot be lost. | Approved (A1, A27) |
| Owner | The owner (GitHub `Nicky123-sud`) is project owner, platform owner, system administrator, developer/technical lead, and the only authority for live trading and emergency recovery. He invites and disables users. | Approved (A10, A27) |
| Users and capital | Multi-user, non-custodial, invite-only. Each user connects their own exchange account and key, and trades their own funds. The platform never pools, holds or moves anyone's money; no investors or managed funds. Data, keys, risk limits and halts are separated per account ([ADR-012](../adr/ADR-012-multi-user-non-custodial.md)). Real money for users other than the owner also needs O22 | Approved (A27), supersedes A10's single-user scope |
| Engineering | Claude Code is the implementation engineer. It never holds production credentials or the Owner role. | Approved (CLAUDE.md) |
| Current authorisation | Sprint 1 (Phase 1) only, one issue and one PR at a time. Each later phase needs the owner's separate written approval. | Approved (A19); the owner merges every PR (A23) |
| Repository | Public on GitHub Free. `main` is protected by ruleset 28615675 (PR plus a green `governance-checks`, squash only, no bypass); the owner merges. | Approved (A11, A12, A24) |

## 2. Scope

**In scope for v1**
- Spot trading only, on one exchange. Development uses the Binance spot testnet and public data (P1). The final exchange is Open (O2).
- Pairs: BTC/USDT, ETH/USDT and BNB/USDT (A13, amended by A30 and ADR-013).
- Strategies emit signals only. Candidates are EMA/RSI trend, capped DCA (subject to the ADR-009 constraint, see section 8) and range mean-reversion (ADR-006).
- An independent, fail-closed risk and capital engine (ADR-003) with a trade-permission gate (ADR-008).
- A staged kill switch with a persistent halt (ADR-007).
- An execution-realism backtester (ADR-005), walk-forward validation and paper trading.
- Optional ML signal filter (LightGBM via FreqAI). It ships only if it beats the unfiltered strategy out of sample.
- FastAPI backend, Next.js owner dashboard, Telegram and email alerts.
- An independent watchdog in a separate AWS account (ADR-004).

**Out of scope for v1 (Approved: A8, A14, A17)**
Leverage, margin, futures, options, the Grid strategy, DEX integration, mining, a mobile app, third-party money, TradingView webhooks (FR-33) and a second exchange (FR-34).

## 3. Approved risk limits

| Limit | Value | Decision | Where enforced |
|---|---|---|---|
| Risk per trade | 0.5% of equity, sized by stop distance | A3 | `config/risk.toml`, `tradecore.config` ceiling guard, `tradecore.sizing`. The risk service is added in Phase 4. |
| Maximum drawdown | 10%; floor = starting capital × 0.90 | A4 | Ceiling guard now. L3 kill switch in Phase 4 (ADR-007). |
| Daily loss limit | 2% of start-of-day equity | A5 | Ceiling guard now. L1 pause in Phase 4. The reset time is Open (O12). |

The SDLC document's 1% and 3% are superseded. Code refuses any configured value above these ceilings. These limits are **controls, not guarantees**: gaps, slippage, exchange outages and failed exits can produce losses beyond them (ADR-007).

## 4. Hard safety rules (never, whoever asks)

The full list is in [CLAUDE.md](../../CLAUDE.md). In summary:
- no live orders, no `dry_run: false`, no production credentials;
- no key with withdrawal, transfer or margin permission;
- the risk engine, persistent halt and capital floor are never bypassed or weakened;
- strategies and ML never call the exchange;
- no secrets in Git;
- no suppressed failing test or security finding;
- no change to an Approved decision without an ADR and the owner's approval.

## 5. System overview

Three trust zones. Details are in [SYSTEM_ARCHITECTURE.md](../architecture/SYSTEM_ARCHITECTURE.md).

1. **Platform account (AWS, Phase 6):** Freqtrade engine (dry-run until separately approved), risk service, API, dashboard, Postgres + TimescaleDB, Redis.
2. **Watchdog account (separate AWS account):** read-only exchange key; may halt, never trade.
3. **Owner zone:** exchange master account and vault, hardware keys, Owner role. Profit sweeps are manual.

| Module | Path | State (3 Dec 2026) |
|---|---|---|
| Shared financial core | `libs/tradecore/` | Built: money, sizing, config ceilings, metrics, keycheck, no-float lint (S1-06, S1-07, S1-10) |
| Engine wrapper | `engine/` | Built: config guard, candle downloader, key-check CLI, placeholder strategy (S1-04, S1-08, S1-10). Recorder in PR #26 (S1-09) |
| Database | `db/` | Baseline migration 0001 (S1-05) |
| Infrastructure | `infra/` | Compose stack (S1-04); Terraform validated, never applied (S1-12) |
| Spikes | `spikes/` | M18 done (ADR-009); M19 partly done (ADR-010) |
| Risk service | `risk/` | Not started (Phase 4) |
| API | `api/` | Not started (Phase 2) |
| Dashboard | `web/` | Not started (Phase 2) |
| Backtest realism | `backtest/` | Not started (Phase 3) |
| ML | `ml/` | Not started (Phase 5) |
| Watchdog | `watchdog/` | Not started (Phase 6) |

## 6. Delivery plan

Ten phases (0–9), one two-week sprint each from Phase 1 onwards, separated by gates. The phase plans and the mapping from the owner's 11-phase directive are in the [complete development roadmap](../roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md). Gate criteria are in [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md).

| Phase | Name | Gate at exit | Status |
|---|---|---|---|
| 0 | Governance and repository readiness | Owner approval (A19) | Done |
| 1 | Foundation and financial core | Sprint 1 exit evidence | In progress, 8 of 12 issues merged |
| 2 | Backend and owner dashboard | Phase approval | Not authorised |
| 3 | Trading research and backtesting | G1, G2 | Not authorised |
| 4 | Risk and execution | Kill-switch drill | Not authorised |
| 5 | Machine learning (conditional) | Ships only if it beats the unfiltered strategy out of sample | Not authorised |
| 6 | Paper trading and operational monitoring | Watchdog drills | Not authorised |
| 7 | System validation | G3 readiness report | Not authorised |
| 8 | Small-live readiness | **Separate owner decision; real money** | Not authorised |
| 9 | Controlled operation | **Separate owner decision** | Not authorised |

## 7. Document precedence

When documents disagree, follow the first item in this list that covers the point:

1. [decision-register.md](../decision-register.md)
2. [requirements-mapping.md](../requirements-mapping.md), the ADRs in [docs/adr/](../adr/) and the Sprint 1 issue specifications
3. this specification and the roadmap
4. [docs/blueprint/](../blueprint/)
5. the original SDLC document in [docs/source/](../source/) (historical, never edited)

Name any conflict you find in the PR.

## 8. Known conflicts and how they are resolved

| # | Conflict | Resolution |
|---|---|---|
| C1 | SDLC document: 1% risk per trade, 3% daily loss | Superseded by A3 and A5 (0.5%, 2%) |
| C2 | SDLC document: Grid strategy | Excluded from v1 (A14, ADR-006) |
| C3 | SDLC document: RDS later; TimescaleDB is not available on RDS for PostgreSQL | Self-hosted Postgres + TimescaleDB on EC2 (P16, Provisional) |
| C4 | Blueprint: private repo, one human approval | Repo made public (A11); ruleset with 0 approvals plus a required check (A12) |
| C5 | Owner directive (3 Dec 2026): 11 phases, risk engine before API | Owner chose to keep Phases 0–9. The directive's phases are mapped in the roadmap. The API comes first because the halt and Owner approvals depend on it (blueprint section 6). |
| C6 | FR-10 capped DCA needs Freqtrade position adjustment, which ADR-009 disables because it skips the risk callback | Open. S3-07 needs an owner decision: DCA as separate risk-approved entries, or drop DCA from v1 |
| C7 | Issue S1-09 says "public WebSocket only"; Binance's order-book procedure needs one public REST depth snapshot | Named in PR #26; public endpoints only, no key |
| C8 | SDLC document: Gate G1 uses profit factor only | Full metric set; win rate never shown alone (blueprint A5) |

## 9. Open decisions

The live list is in the [decision register](../decision-register.md) under the O-rows. The ones that block planned work:

| ID | Decision | Blocks |
|---|---|---|
| O7 | External independent code reviewer | Real capital; review of risk, execution, key and auth code |
| O14 | Machine-user account for Claude Code | Raising required approvals to 1 |
| O15, O16 | Personal data in a public repo; licence | Decided: A36 (real name allowed, supersedes A31) and A32 (framework public, strategies private) |
| O2 | Final exchange | Phase 3 fee calibration |
| O1, O4, O10, O12 | Split ratio, kill-switch exit rule, floor ratchet, daily reset | Phase 4 |
| O11, P12 | Gate G3 tolerances; hosting budget | Phase 6 |
| O8, O5, O9, O3, O13 | Pen test, legal opinion, tax, capital, maintenance | Gate G3 and Phase 8 |
| C6 | Capped DCA under ADR-009 | S3-07 |
