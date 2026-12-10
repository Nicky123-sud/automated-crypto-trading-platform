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
| [S2-15](phase-02/S2-15-afrikafx-branding.md) | AfrikaFX brand identity and design system (epic S2-15a to S2-15g; C2 to C5 decided, not authorised for implementation) | medium |
| [S2-16](phase-02/S2-16-trading-environment-source.md) | Authoritative trading environment and mode, verified server-side (before the AfrikaFX environment indicator) | high |
| [S2-12](phase-02/S2-12-auth-threat-model-review.md) | Auth threat-model update and phase security review | high |

## Phase 3: Trading research and backtesting (11)
| ID | Title | Priority |
|---|---|---|
| [S3-01](phase-03/S3-01-strategy-base.md) | Strategy base class: signals only, ADR-009 guards | critical |
| [S3-02](phase-03/S3-02-fill-rules.md) | Realism layer: pessimistic fill rules | critical |
| [S3-03](phase-03/S3-03-cost-model.md) | Realism layer: fee, spread and slippage cost model | critical |
| [S3-04](phase-03/S3-04-backtest-runner.md) | Backtest runner, baselines and doubled-cost reports | high |
| [S3-05](phase-03/S3-05-walk-forward.md) | Walk-forward, deflated Sharpe and Monte Carlo | high |
| [S3-06](phase-03/S3-06-trend-strategy.md) | Candidate: EMA/RSI trend | high |
| [S3-07](phase-03/S3-07-capped-dca-decision.md) | Capped DCA under ADR-009 (owner decision first) | medium |
| [S3-08](phase-03/S3-08-range-mean-reversion.md) | Candidate: range mean-reversion | high |
| [S3-09](phase-03/S3-09-config-approval.md) | Owner-approved strategy configuration with 24-hour delay | critical |
| [S3-10](phase-03/S3-10-private-results-storage.md) | Private storage for results and parameters | high |
| [S3-11](phase-03/S3-11-backtest-ui-gate-report.md) | Backtest pages and G1/G2 gate report | medium |
| [TD-01](phase-03/TD-01-downloader-cli-tests.md) | Unit tests for the candle downloader CLI and store (debt from the baseline audit) | medium |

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

## Phase 8: Small-live readiness, separate owner decision (4)
| ID | Title | Priority |
|---|---|---|
| [S8-01](phase-08/S8-01-legal-tax-prerequisites.md) | Legal opinion and tax treatment (owner) | critical |
| [S8-02](phase-08/S8-02-live-key-ceremony.md) | Production key ceremony runbook (owner executes) | critical |
| [S8-03](phase-08/S8-03-live-approval-mechanism.md) | Live-start approval record and guard (owner merges) | critical |
| [S8-04](phase-08/S8-04-small-live-review.md) | Small-live daily review procedure and G4 report | high |

## Phase 9: Controlled operation, separate owner decision (3)
| ID | Title | Priority |
|---|---|---|
| [S9-01](phase-09/S9-01-capital-change-procedure.md) | Capital-change procedure (owner-only, never automatic) | high |
| [S9-02](phase-09/S9-02-scheduled-retraining.md) | Scheduled retraining under the promotion policy | medium |
| [S9-03](phase-09/S9-03-maintenance-handover.md) | Maintenance plan and handover | high |

**Total:** 73 specifications for Phases 2–9 (72 plus TD-01), 13 Phase 1 issues on GitHub, and 9 Sprint 1 closeout tickets in [docs/sprint-1/closeout/](../../sprint-1/closeout/).

**States** are not kept here. [BACKLOG.md](../BACKLOG.md) is the single list of ticket states, and every spec's State row points to it. The full ticket standard and the refinement rule are in [EXECUTION_PROTOCOL.md](../../EXECUTION_PROTOCOL.md), section 6.
