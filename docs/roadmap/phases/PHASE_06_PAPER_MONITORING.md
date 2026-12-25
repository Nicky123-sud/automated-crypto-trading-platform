# Phase 6: Paper trading and operational monitoring (Sprint 6)

Milestone: "Phase 6: Paper trading and operational monitoring". Status: **Development authorised (A37, 7 Dec 2026); spend not authorised.** This is the first phase that **costs money** (AWS). `terraform apply` needs the owner's separate written approval (P12).

## 1. Objective
Run the complete system 24/7 in the cloud in **dry-run** (paper trading on live public prices, using the backtest fill model), watched by an independent watchdog in a separate AWS account. Alerts must reach the owner's phone, the emergency stop must persist, and backups must restore.

## 2. Scope
- Spend approval and `terraform apply`.
- Platform deployment via OIDC and SSM.
- Backups and restore.
- Monitoring and alerts (Telegram, email).
- Emergency stop.
- Watchdog service, halt path and drills.
- Paper run start.
- Runbooks.

## 3. Features
- **Platform account:**
  - one Graviton EC2 instance with an Elastic IP;
  - Secrets Manager (the engine role reads the testnet key; the Admin role is denied);
  - CloudWatch, SES, encrypted S3 backups kept 90 days.
- **Watchdog:** a scheduled Lambda in the watchdog account with its own read-only key. It computes equity from the exchange, checks the engine heartbeat, price staleness, unexpected orders (no approval record), balance mismatch, loss rate and floor proximity. It halts via the halt API, the engine stop endpoint and, as a last resort, the ECS stop role. It alerts on its own path.
- **Emergency stop:** from the web and from Telegram; persists across restart and redeploy.
- **Paper run:** 4+ weeks starting this phase. Fills are modelled with the ADR-005 model for calibration.

## 4. Technical architecture
See [INFRASTRUCTURE in SYSTEM_ARCHITECTURE.md](../../architecture/SYSTEM_ARCHITECTURE.md#6-infrastructure) and ADR-004. Modules live in `infra/terraform/modules/` (Phase 1 skeleton, extended here). CI deploys through GitHub OIDC with no stored AWS keys. The remote state backend is chosen in S6-01.

## 5. Dependencies
- Phases 2 and 4 complete (Phase 5 optional).
- Owner decisions: P12 budget, O11 tolerances, M16 domain and alert recipients, the AWS accounts.
- A testnet key placed in Secrets Manager by the owner. Claude never sees it.

## 6. Required files and components
`infra/terraform/{modules,envs}/` (network, compute, secrets, backups, alarms), `watchdog/`, `api/control/`, `engine/notify/`, `.github/workflows/deploy.yml` (OIDC; manual approval environment), `docs/operations/*` runbooks.

## 7. Database changes
0007 adds:
- `heartbeats`;
- `alerts` (delivery status and latency);
- `watchdog_findings`;
- `backup_runs` (status, restore test results).

## 8. API requirements
- `POST /control/stop` (Admin or Owner): sets L2.
- `POST /halt/clear` (Owner step-up plus incident report).
- `GET /health/deep`.
- Engine stop endpoint, reachable only by the watchdog role through a narrowly scoped path.

## 9. Security requirements
- Least-privilege IAM, with policy tests.
- The Admin role is explicitly denied reading the exchange secret.
- The exchange key is IP-locked to the Elastic IP (NFR-04).
- No public SSH; access via SSM.
- Encrypted volumes and backups.
- The watchdog has no trade permission; a test proves it cannot place orders.
- Checkov and Trivy clean.

## 10. Unit tests
Watchdog detectors on recorded scenarios; alert formatting and redaction; heartbeat staleness logic.

## 11. Integration tests
- `terraform plan` reviewed by the owner before apply.
- Deployed health checks.
- Alert delivery under 60 s.
- Emergency stop persists across `systemctl restart` and a redeploy.

## 12. End-to-end tests
Paper trading runs end to end on live public prices: signal, gate, approval, simulated fill, ledger, dashboard, daily summary email.

## 13. Failure and recovery tests
- Watchdog drills (ACCEPTANCE_CRITERIA section 5).
- Restore drill from an S3 backup to a fresh instance.
- Instance reboot.
- A testnet call from a non-whitelisted IP is rejected.

## 14. Acceptance criteria
Phase 6 exit criteria in [ACCEPTANCE_CRITERIA.md](../../project/ACCEPTANCE_CRITERIA.md).

## 15. Deliverables
Deployed dry-run platform and watchdog; runbooks; drill reports; the first paper-trading weekly report; the Phase 6 completion report.

## 16. Definition of done
All S6 issues closed with drill evidence; monthly cost within the approved budget; owner approves Phase 7.

## 17. Issues

| ID | Title |
|---|---|
| [S6-01](../issues/phase-06/S6-01-cloud-spend-approval.md) | Owner approval: AWS accounts, budget, state backend, `terraform apply` |
| [S6-02](../issues/phase-06/S6-02-platform-deployment.md) | Platform deployment in dry-run via OIDC and SSM |
| [S6-03](../issues/phase-06/S6-03-backups-restore.md) | Encrypted backups and restore drill |
| [S6-04](../issues/phase-06/S6-04-monitoring-alerts.md) | Monitoring, heartbeats, Telegram and email alerts |
| [S6-05](../issues/phase-06/S6-05-emergency-stop.md) | Emergency stop (web and Telegram), persistent |
| [S6-06](../issues/phase-06/S6-06-watchdog-service.md) | Watchdog service in the separate account |
| [S6-07](../issues/phase-06/S6-07-watchdog-halt-escalation.md) | Watchdog halt path and escalation |
| [S6-08](../issues/phase-06/S6-08-watchdog-drills.md) | Watchdog drills |
| [S6-09](../issues/phase-06/S6-09-paper-trading-run.md) | Paper trading run and calibration capture |
| [S6-10](../issues/phase-06/S6-10-operational-runbooks.md) | Operational runbooks |
| [S6-11](../issues/phase-06/S6-11-observability-logs-dashboard.md) | Centralised logs, metrics, retention and an operations dashboard |
| [S6-12](../issues/phase-06/S6-12-notifications-page.md) | Alert history read API and the Notifications page |
| [S6-13](../issues/phase-06/S6-13-phase-6-completion-report.md) | Phase 6 completion report with the watchdog and restore drill assessment |

## 18. Risks and unresolved decisions
- Cloud cost: P12 is $80 a month, Provisional.
- Binance geo-restrictions for the AWS region (section 8.1 of the SDLC document); region choice is the owner's.
- Single EC2 instance is a single point of failure, covered by exchange-side stops and the watchdog.
- Decisions needed: O11, M16, the SMS provider.
