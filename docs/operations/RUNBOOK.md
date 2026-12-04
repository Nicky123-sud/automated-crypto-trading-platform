# Operations runbook

Status: master runbook (issue #32, 3 Dec 2026).

**Nothing is deployed.** Procedures marked **Current** work today on the local dry-run stack. Procedures marked **Planned** give the required steps and safety rules, and name the ticket that builds, completes and drills them. A planned procedure is not usable until its drill is recorded in the progress register.

General rule in any doubt: **halt first**. A halt blocks new entries only. Exits and exchange-side stops continue.

## 1. Start and stop

**Current (local):** [LOCAL_STACK_RUNBOOK.md](LOCAL_STACK_RUNBOOK.md) covers starting, health checks, stopping and resetting.

**Planned (cloud, S6-02):**
1. Deploy only through the owner-approved workflow (OIDC to an AWS role, then SSM), never from a laptop.
2. Start with `halt_state` still halted.
3. Check health: database, Redis, risk service, engine heartbeat, watchdog heartbeat.
4. Reconcile with the exchange.
5. Clear the halt as the Owner (step-up), only after reconciliation is clean.

## 2. Halt, emergency stop and kill switch

**Current (local):** inspect or clear the seeded halt as in LOCAL_STACK_RUNBOOK.md. Local clear is for development only.

**Planned (S4-07, S4-08, S6-05, drilled in S4-15):**

| Situation | Action | Who |
|---|---|---|
| Anything unexplained | Emergency stop in the dashboard or Telegram (L2): new entries blocked, open entry orders cancelled, stops kept | Owner, or the watchdog automatically |
| Equity at or below the floor, or the Owner decides to flatten | L3: halt plus the exit ladder, then the O4 rule | Automatic or Owner |
| The system is unreachable | Cancel open orders in the exchange app. Resting stops stay in force | Owner |
| Clearing a halt | Incident report written, reconciliation clean, then Owner clear with step-up | Owner only |

Drill pass criteria: [ACCEPTANCE_CRITERIA.md](../project/ACCEPTANCE_CRITERIA.md), section 4.

## 3. Incident response
**Current:** [INCIDENT_RESPONSE.md](../security/INCIDENT_RESPONSE.md) covers a secret pushed, a key compromised or a vulnerability reported.

**Planned additions (S6-10):** exchange outage, data-feed failure, reconciliation mismatch (L2), watchdog alarm, failed deploy.

Every incident gets a report in `docs/reports/incidents/`, with the timeline, cause, impact on capital (labelled), fix and prevention.

## 4. Backup and restore
**Planned (S6-03):**
- Nightly encrypted database backups to S3, kept 90 days (NFR-07).
- A restore drill each quarter, and before G3.
- After a restore, run the audit-chain verifier (S2-06, S7-04) and reconcile the ledger to the exchange before clearing any halt.

## 5. Deployment and rollback
**Planned (S6-02, S6-10):**
- Images are pinned by digest. A deploy needs the owner's approval in the workflow.
- Roll back by redeploying the previous digest.
- The schema rolls back only through Alembic downgrade, tested in CI. Never edit tables by hand.

## 6. Key rotation
**Current:** testnet keys are rotated by the owner whenever exposed, and at least every 90 days ([SECRETS_MANAGEMENT.md](../security/SECRETS_MANAGEMENT.md), section 5).

**Planned:**
- The production key ceremony (S8-02), for an owner-only key: create the new key, run the key checker, store it in Secrets Manager, revoke the old key.
- The watchdog read-only key (S6-06).

## 7. Monitoring and alerts
**Current:** CI status on GitHub; the recorder and evidence workflow summaries.

**Planned (S6-04):**
- Heartbeats from the engine, risk service and watchdog.
- Alerts to Telegram and email within 60 s, with escalation if unacknowledged.
- Alarms on stale data, reconciliation mismatch, daily-loss L1, halts, and backup failure.

## 8. Routine operations
**Planned:**
- Daily review in small live (S8-04).
- Monthly report (S7-05).
- Freqtrade upgrade: rerun the M18 trace (`spikes/m18/trace_entry_paths.py`). It must pass before an upgrade merges (ADR-009).

## 9. Handover and maintenance
**Planned (S9-03, O13):**
- Who maintains the system, the patch cadence, exchange maintenance windows, monthly drills, and where every credential lives (names only).
- The owner remains the only authority for live trading and emergency recovery.
