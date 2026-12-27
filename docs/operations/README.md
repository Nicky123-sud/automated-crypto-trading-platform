# Operations

**Nothing is deployed.** No cloud environment exists, and none may be created without the owner's written approval of spend (S6-01). Runbooks for a system that does not exist yet would be fiction, so each one is assigned to the issue that builds the thing it operates, and is tested in a drill there.

## Available now

| Runbook | Covers |
|---|---|
| [LOCAL_STACK_RUNBOOK.md](LOCAL_STACK_RUNBOOK.md) | Starting, checking, halting and resetting the local dry-run stack |
| [LOCAL_DEMO_RUNBOOK.md](LOCAL_DEMO_RUNBOOK.md) | The owner-led local demo: start-up, environment check, walkthrough, halt drill, shutdown, and what must never be shown or said (S6-10 Part A, #92) |
| [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md) | Encrypted backups of the local database, the restore check, and recovery after losing it (S6-15) |
| [MONITORING_AND_ALERTING.md](MONITORING_AND_ALERTING.md) | What watches the practice bot, each alert, the automatic halt of a silent bot, searching the logs (S6-16 Part A) |
| [INCIDENT_RESPONSE.md](../security/INCIDENT_RESPONSE.md) | Secret pushed, key compromise, vulnerability reports (applies now) |

## Planned (written and drilled in the named issue)

| Document | Purpose | Issue |
|---|---|---|
| `DEPLOYMENT_GUIDE.md` | Owner-approved, manual cloud deploys via OIDC and SSM; rollback by image digest | S6-02, S6-10 |
| `BACKUP_AND_RECOVERY.md`, cloud part | Nightly backups to S3 with KMS and Object Lock | S6-03 |
| `MONITORING_AND_ALERTING.md`, outside channels and cloud part | Telegram and email, escalation, alarms | S6-16 Part B, S6-04 |
| `WATCHDOG_RUNBOOK.md` | What each watchdog finding means; the owner's steps; cancelling orders in the exchange app | S6-06..S6-08, S6-10 |
| `KILL_SWITCH_RUNBOOK.md` | L1, L2, L3 response; O4 rule; incident report and Owner clear | S4-15, S6-10 |
| `EXCHANGE_OUTAGE_RUNBOOK.md` | Stops stay in force; when to act in the exchange app | S6-10 |
| `LIVE_KEY_CEREMONY.md` | Owner-only creation, storage and rotation of the production key | S8-02 |
| `DAILY_REVIEW.md` | Small-live daily checklist | S8-04 |
| `CAPITAL_CHANGE_PROCEDURE.md` | Owner-only capital changes | S9-01 |
| `MAINTENANCE_GUIDE.md` | Patch cadence, monthly drills, Freqtrade upgrades (M18 trace) | S9-03 (O13) |
