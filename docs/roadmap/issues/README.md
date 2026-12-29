# Implementation backlog: issue specifications

Every issue is a self-contained engineering assignment with these 16 fields: ID, phase, title, objective, business justification, technical requirements, implementation scope, files, dependencies, security considerations, testing requirements, acceptance criteria, definition of done, documentation updates, PR expectations, and risks and rollback.

**Publication rule (A25, 3 Dec 2026).** On the owner's instruction, every Phase 2 to 9 specification is published as a GitHub issue (#35 to #107) labelled `status:not-authorised`. Publishing is not approval: a phase still needs the owner's written approval, and a ticket is refined before it can be READY. The repository file is the master; when a spec changes, update its issue body too. To publish a new spec, use:

```sh
.github/scripts/publish_phase_issues.sh <phase>          # dry run: lists what would be created
.github/scripts/publish_phase_issues.sh <phase> --apply  # creates missing issues, skips existing titles
```

Then record each new issue number in its spec's "GitHub" row. Relative links inside a spec do not resolve on GitHub; read the spec in the repository for working links.

## Phase 1: Foundation and financial core (published, in progress)

Specifications in [docs/sprint-1/issues/](../../sprint-1/issues/) (13-section Phase 0 format). GitHub issues #2–#13, plus #27 for the knowledge base (S1-13). Status is in [PHASE_01_FOUNDATION.md](../phases/PHASE_01_FOUNDATION.md).

## Phase 2: Backend and owner dashboard (12)
| ID | Title | Priority |
|---|---|---|
| [S2-01](phase-02/S2-01-api-service-skeleton.md) | API service skeleton: settings, logging, errors, health | critical |
| [S2-02](phase-02/S2-02-auth-schema.md) | Auth schema migration and `api_app` role | critical |
| [S2-03](phase-02/S2-03-password-totp-login.md) | Password and TOTP login, lockout, rate limits, sessions | critical |
| [S2-04](phase-02/S2-04-rbac.md) | RBAC with deny-by-default and permission-matrix tests | critical |
| [S2-05](phase-02/S2-05-owner-step-up.md) | Owner step-up with a hardware key (WebAuthn) | high |
| [S2-06](phase-02/S2-06-audit-hash-chain.md) | Hash-chained audit log and verifier | critical |
| [S2-07](phase-02/S2-07-live-price-relay.md) | Public live-price relay through Redis | high |
| [S2-08](phase-02/S2-08-read-endpoints.md) | Read-only market, portfolio and halt endpoints | high |
| [S2-09](phase-02/S2-09-web-foundation.md) | Next.js dashboard foundation | high |
| [S2-10](phase-02/S2-10-overview-screens.md) | Overview screens, phone-first | high |
| [S2-11](phase-02/S2-11-ci-web-e2e-dast.md) | CI: web checks, Playwright, Trivy, ZAP | critical |
| [S2-13](phase-02/S2-13-invitations-user-admin.md) | Invitations and user administration (multi-user) | critical |
| [TD-02](phase-02/TD-02-free-text-log-redaction.md) | Log redaction: name=value secrets in free text | high |
| [S2-14](phase-02/S2-14-user-exchange-key-storage.md) | Per-user exchange key storage with permission check | critical |
| [S2-15](phase-02/S2-15-afrikafx-branding.md) | AfrikaFX brand identity and design system (epic, S2-15a to S2-15k; logo and palette decided, A74) | medium |
| [S2-16](phase-02/S2-16-trading-environment-source.md) | Authoritative trading environment and mode, verified server-side (before the AfrikaFX environment indicator) | high |
| [S2-12](phase-02/S2-12-auth-threat-model-review.md) | Auth threat-model update and phase security review | high |
| [S2-15h](phase-02/S2-15h-brand-design-system-docs.md) | AfrikaFX brand guidelines, design-system and asset-register documents | high |
| [S2-15b](phase-02/S2-15b-design-tokens-themes.md) | Design tokens, dark and light themes, typography scale | high |
| [S2-15b-2](phase-02/S2-15b-2-brand-fonts.md) | Inter and Space Grotesk fonts (OFL) served locally | medium |
| [S2-15a](phase-02/S2-15a-logo-assets.md) | AfrikaFX logo, favicon and app-icon assets | medium |
| [S2-15i](phase-02/S2-15i-shared-components.md) | Shared dashboard components with all data states | high |
| [S2-15j](phase-02/S2-15j-app-shell-sidebar.md) | App shell: sidebar, top bar and global halt banner | high |
| [S2-15c](phase-02/S2-15c-sign-in-naming.md) | Sign-in, sign-out and product naming | medium |
| [S2-15e](phase-02/S2-15e-overview-theming.md) | Overview KPI cards and chart theming | medium |
| [S2-15k](phase-02/S2-15k-orders-research-screens.md) | Orders and Research screens on the design system | medium |
| [S2-15d](phase-02/S2-15d-environment-pill.md) | Environment indicator pill in the top bar | high |
| [S2-15f](phase-02/S2-15f-accessibility-visual-regression.md) | Accessibility checks and visual-regression screenshots | high |
| [S2-15g](phase-02/S2-15g-authenticator-labels.md) | Authenticator labels: TOTP issuer and passkey display name | low |
| [S2-17](phase-02/S2-17-system-health-bot-state.md) | System health and bot-state reads, and the System Health page | high |
| [S2-18](phase-02/S2-18-markets-page.md) | Markets page (BTC, ETH and BNB prices and charts) | medium |
| [S2-19](phase-02/S2-19-performance-page.md) | Performance page from served metrics | medium |
| [S2-20](phase-02/S2-20-strategies-page.md) | Strategies page: configuration versions and state (read-only) | medium |
| [S2-21](phase-02/S2-21-activity-log-read.md) | Activity log: audit read API and Activity Logs page | high |
| [S2-22](phase-02/S2-22-phase-2-completion-report.md) | Phase 2 completion report | high |
| [S2-24](phase-02/S2-24-admin-accounts-page.md) | Admin view: a page with every trading account, and switching one off or on | high |
| [S2-25](phase-02/S2-25-admin-open-invitations.md) | Admin view: see open invitations and withdraw one | medium |
| [S2-26](phase-02/S2-26-admin-home-page.md) | Admin view: a home page that shows the state of the whole platform | high |
| [S2-27](phase-02/S2-27-official-website.md) | AfrikaFX official website: pages and content, built and shown locally | medium |
| [S2-28](phase-02/S2-28-public-applications.md) | Anyone may apply for an account; nobody gets in before the platform owner approves | high |
| [TD-40](phase-02/TD-40-local-stack-settings.md) | Local stack passes the security-key, bot-connection and origin settings to the API | high |
| [TD-41](phase-02/TD-41-dashboard-admin-view.md) | Switch to the platform admin view in the dashboard | medium |

## Phase 3: Trading research and backtesting (11)
| ID | Title | Priority |
|---|---|---|
| [S3-01](phase-03/S3-01-strategy-base.md) | Strategy base class: signals only, ADR-009 guards | critical |
| [S3-02](phase-03/S3-02-fill-rules.md) | Realism layer: pessimistic fill rules | critical |
| [S3-03](phase-03/S3-03-cost-model.md) | Realism layer: fee, spread and slippage cost model | critical |
| [S3-04](phase-03/S3-04-backtest-runner.md) | Backtest runner, baselines and doubled-cost reports | high |
| [S3-05](phase-03/S3-05-walk-forward.md) | Walk-forward, deflated Sharpe and Monte Carlo | high |
| [S3-06](phase-03/S3-06-trend-strategy.md) | Candidate: EMA/RSI trend | high |
| [S3-07](phase-03/S3-07-capped-dca-decision.md) | Capped DCA under ADR-009 (DROPPED, A64) | medium |
| [S3-08](phase-03/S3-08-range-mean-reversion.md) | Candidate: range mean-reversion | high |
| [S3-09](phase-03/S3-09-config-approval.md) | Owner-approved strategy configuration with 24-hour delay | critical |
| [S3-10](phase-03/S3-10-private-results-storage.md) | Private storage for results and parameters | high |
| [S3-11](phase-03/S3-11-backtest-ui-gate-report.md) | Backtest pages and G1/G2 gate report | medium |
| [TD-01](phase-03/TD-01-downloader-cli-tests.md) | Unit tests for the candle downloader CLI and store (debt from the baseline audit) | medium |
| [S3-13](phase-03/S3-13-phase-3-completion-g1-g2.md) | Phase 3 completion report with the G1 and G2 assessment | high |
| [S3-14](phase-03/S3-14-timeframes-15m-4h.md) | Add the 15m and 4h research timeframes end to end | high |
| [S3-15](phase-03/S3-15-market-data-service.md) | Supervised market-data service: scheduled candles, gap repair and the recorder | high |
| [S3-16](phase-03/S3-16-backtest-matches-live-limits.md) | The backtest refuses what the risk engine refuses, and the candidates run on 1h and 4h candles | critical |
| [TD-46](phase-03/TD-46-slippage-candle-size.md) | Charge the same slippage whatever the candle size | high |

## Phase 4: Risk and execution (15)
| ID | Title | Priority |
|---|---|---|
| [S4-01](phase-04/S4-01-source-of-truth-adr.md) | ADR-011: exchange as source of truth; reconciliation model | critical |
| [S4-02](phase-04/S4-02-risk-service-skeleton.md) | Risk service skeleton and approval contract (fail closed) | critical |
| [S4-03](phase-04/S4-03-equity-capital-state.md) | Equity, start-of-day snapshot and capital floor | critical |
| [S4-04](phase-04/S4-04-pre-trade-checks.md) | Pre-trade checks: sizing, exposure caps, stop validation | critical |
| [S4-05](phase-04/S4-05-daily-loss-l1.md) | Daily loss limit and L1 pause | critical |
| [S4-06](phase-04/S4-06-permission-gate.md) | Trade-permission gate and "not trading because" | critical |
| [S4-07](phase-04/S4-07-persistent-halt-l2.md) | Persistent halt, L2, Owner-only clear | critical |
| [S4-08](phase-04/S4-08-l3-exit-ladder.md) | L3 kill switch exit ladder (ADR-007, O4) | critical |
| [S4-09](phase-04/S4-09-freqtrade-risk-client.md) | Freqtrade risk client: fail-closed callback, stake from approval | critical |
| [S4-10](phase-04/S4-10-order-lifecycle.md) | Order lifecycle, deterministic IDs, retries, partial fills | critical |
| [S4-11](phase-04/S4-11-exchange-stops.md) | Exchange-side stop on every entry | critical |
| [S4-12](phase-04/S4-12-reconciler.md) | Reconciler and order trace | critical |
| [S4-13](phase-04/S4-13-capital-ledger-split.md) | Capital ledger and profit-split instruction | high |
| [S4-14](phase-04/S4-14-adversarial-suite.md) | Adversarial test suite | critical |
| [S4-15](phase-04/S4-15-kill-switch-drill.md) | Kill-switch drill on testnet | critical |
| [S4-17](phase-04/S4-17-risk-status-read.md) | Risk status and stop-verification reads, and the Risk Management page | high |
| [S4-18](phase-04/S4-18-positions-page.md) | Positions page from the reconciled positions read | medium |
| [S4-19](phase-04/S4-19-phase-4-completion-report.md) | Phase 4 completion report with the kill-switch drill assessment | high |
| [S4-20](phase-04/S4-20-dry-run-account-model.md) | ADR: how equity, reconciliation and order records work for a dry-run account | critical |
| [S4-21](phase-04/S4-21-balance-equity-feed.md) | Balance and equity feed: write the snapshots the risk service needs | critical |
| [S4-22](phase-04/S4-22-trading-worker-service.md) | Trading worker: run the reconciler, order recording, halt cancel and weekly ledger | critical |
| [S4-23](phase-04/S4-23-approved-config-to-bot.md) | The bot runs only the approved strategy configuration, and starts deliberately | high |
| [S4-24](phase-04/S4-24-testnet-execution-mode.md) | Testnet execution mode for Freqtrade, behind the guard | critical |
| [S4-25](phase-04/S4-25-bot-per-account.md) | One isolated bot, worker and key per account | medium |
| [S4-26](phase-04/S4-26-signal-log-and-page.md) | Record every trading signal and show it | medium |
| [S4-27](phase-04/S4-27-stop-distance-limits.md) | Smallest and largest allowed stop distance: approved values and where they are read | critical |
| [S4-28](phase-04/S4-28-permission-gate-inputs.md) | Give the permission gate its real inputs: the G2 pass, losses, regime, volatility, spread, depth, data age and edge | critical |
| [TD-42](phase-04/TD-42-practice-books-hardening.md) | Practice account books: recovery after a lost approval, price checks and a separate role | medium |
| [TD-44](phase-04/TD-44-stop-already-passed.md) | Close a trade at once when the price has already passed its approved stop | critical |
| [TD-45](phase-04/TD-45-resend-ignored-order-list.md) | Send the practice bot's order list again when the books ignored it | medium |
| [TD-47](phase-04/TD-47-unreadable-order-answer.md) | An accepted order whose answer cannot be read is unknown, not rejected | critical |
| [TD-48](phase-04/TD-48-withdraw-configuration.md) | Withdraw an approved strategy configuration | high |
| [TD-49](phase-04/TD-49-approve-candle-size.md) | Name the candle size in a strategy approval | medium |
| [TD-50](phase-04/TD-50-resend-after-timeout.md) | Never send an order twice after a timeout | critical |

## Phase 5: Machine learning, conditional (9)
| ID | Title | Priority |
|---|---|---|
| [S5-01](phase-05/S5-01-ml-stack-evaluation.md) | ML stack evaluation and dependency approval | high |
| [S5-02](phase-05/S5-02-features-no-leakage.md) | Point-in-time feature pipeline with leakage tests | critical |
| [S5-03](phase-05/S5-03-triple-barrier-labels.md) | Triple-barrier labelling | high |
| [S5-04](phase-05/S5-04-walk-forward-evaluation.md) | Walk-forward training and filtered-versus-unfiltered evaluation | critical |
| [S5-05](phase-05/S5-05-model-registry.md) | Model registry, artefact verification, rollback | high |
| [S5-06](phase-05/S5-06-promotion-policy.md) | Promotion policy and guarded retraining | high |
| [S5-07](phase-05/S5-07-filter-integration.md) | Signal filter integration (veto only) | critical |
| [S5-08](phase-05/S5-08-drift-monitoring.md) | Drift monitoring feeding the permission gate | high |
| [S5-09](phase-05/S5-09-regime-detector.md) | Regime detector (FR-12) | high |
| [S5-10](phase-05/S5-10-phase-5-completion-ship-or-drop.md) | Phase 5 completion report: ship-or-drop decision for the ML filter | high |

## Phase 6: Paper trading and operational monitoring (10)
| ID | Title | Priority |
|---|---|---|
| [S6-01](phase-06/S6-01-cloud-spend-approval.md) | Owner approval: AWS accounts, budget, state backend, apply | critical |
| [S6-02](phase-06/S6-02-platform-deployment.md) | Platform deployment in dry-run via OIDC and SSM | critical |
| [S6-03](phase-06/S6-03-backups-restore.md) | Encrypted backups and restore drill | high |
| [S6-04](phase-06/S6-04-monitoring-alerts.md) | Monitoring, heartbeats, Telegram and email alerts | critical |
| [S6-05](phase-06/S6-05-emergency-stop.md) | Emergency stop (web and Telegram), persistent | critical |
| [S6-06](phase-06/S6-06-watchdog-service.md) | Watchdog service in the separate account | critical |
| [S6-07](phase-06/S6-07-watchdog-halt-escalation.md) | Watchdog halt path and escalation | critical |
| [S6-08](phase-06/S6-08-watchdog-drills.md) | Watchdog drills | critical |
| [S6-09](phase-06/S6-09-paper-trading-run.md) | Paper trading run and calibration capture | high |
| [S6-10](phase-06/S6-10-operational-runbooks.md) | Operational runbooks | high |
| [S6-11](phase-06/S6-11-observability-logs-dashboard.md) | Centralised logs, metrics, retention and an operations dashboard | high |
| [S6-12](phase-06/S6-12-notifications-page.md) | Alert history read API and the Notifications page | medium |
| [S6-13](phase-06/S6-13-phase-6-completion-report.md) | Phase 6 completion report with the watchdog and restore drill assessment | high |
| [S6-14](phase-06/S6-14-local-unattended-operation.md) | Local stack runs unattended: restart rules, resource limits and safe start order | high |
| [S6-15](phase-06/S6-15-local-backup-restore.md) | Local encrypted database backup and a restore drill | high |
| [S6-16](phase-06/S6-16-local-heartbeats-alerts.md) | Local heartbeats, alerts and searchable logs without cloud services | high |
| [S6-17](phase-06/S6-17-publish-website.md) | Put the AfrikaFX website online: name check, domain, hosting | medium |
| [S6-18](phase-06/S6-18-password-reset-email.md) | Forgotten password: the person asks for a reset link and gets it by email | high |

## Phase 7: System validation (8)
| ID | Title | Priority |
|---|---|---|
| [S7-01](phase-07/S7-01-calibration-report.md) | Paper-versus-backtest calibration report | critical |
| [S7-02](phase-07/S7-02-chaos-suite.md) | Long-running reliability and chaos suite | critical |
| [S7-03](phase-07/S7-03-security-hardening.md) | Security hardening and threat-model validation | critical |
| [S7-04](phase-07/S7-04-audit-integrity.md) | Audit-log integrity verification and tamper tests | high |
| [S7-05](phase-07/S7-05-monthly-report.md) | Monthly PDF/CSV report (FR-30) | medium |
| [S7-06](phase-07/S7-06-external-code-review.md) | External independent code review (O7) | critical |
| [S7-07](phase-07/S7-07-penetration-test.md) | External penetration test (O8) | critical |
| [S7-08](phase-07/S7-08-g3-readiness-report.md) | Gate G3 readiness report | critical |
| [S7-09](phase-07/S7-09-full-system-e2e.md) | Full-system end-to-end test: from signal to dashboard in one run | critical |
| [S7-10](phase-07/S7-10-completion-validation-report.md) | Extended local validation and the AfrikaFX completion report | high |

## Phase 8: Small-live readiness, separate owner decision (4)
| ID | Title | Priority |
|---|---|---|
| [S8-01](phase-08/S8-01-legal-tax-prerequisites.md) | Legal opinion and tax treatment (owner) | critical |
| [S8-02](phase-08/S8-02-live-key-ceremony.md) | Production key ceremony runbook (owner executes) | critical |
| [S8-03](phase-08/S8-03-live-approval-mechanism.md) | Live-start approval record and guard (owner merges) | critical |
| [S8-04](phase-08/S8-04-small-live-review.md) | Small-live daily review procedure and G4 report | high |
| [S8-05](phase-08/S8-05-multi-user-data-protection.md) | Multi-user data protection, user terms and risk disclosure (O22) | critical |
| [S8-06](phase-08/S8-06-go-live-cutover-runbook.md) | Go-live cutover, first-day checks and rollback to dry-run (runbook and testnet rehearsal) | critical |
| [S8-07](phase-08/S8-07-live-exposure-caps.md) | Exposure caps for a live account | critical |
| [S8-08](phase-08/S8-08-live-venue-path.md) | The live path for balances, orders, stops and reconciliation, switched off until a signed approval | critical |

## Phase 9: Controlled operation, separate owner decision (3)
| ID | Title | Priority |
|---|---|---|
| [S9-01](phase-09/S9-01-capital-change-procedure.md) | Capital-change procedure (owner-only, never automatic) | high |
| [S9-02](phase-09/S9-02-scheduled-retraining.md) | Scheduled retraining under the promotion policy | medium |
| [S9-03](phase-09/S9-03-maintenance-handover.md) | Maintenance plan and handover | high |

**Total:** 73 specifications for Phases 2–9 (72 plus TD-01), 13 Phase 1 issues on GitHub, and 9 Sprint 1 closeout tickets in [docs/sprint-1/closeout/](../../sprint-1/closeout/).

**States** are not kept here. [BACKLOG.md](../BACKLOG.md) is the single list of ticket states, and every spec's State row points to it. The full ticket standard and the refinement rule are in [EXECUTION_PROTOCOL.md](../../EXECUTION_PROTOCOL.md), section 6.
