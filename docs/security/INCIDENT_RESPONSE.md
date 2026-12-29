# Incident response

Applies now to the repository and the local and test environments. It extends to the cloud dry-run system in Phase 6 (runbooks in S6-10). The owner is the only responder (A10); the system's safe state is **halted, with exchange-side stops in place**.

## 1. Severity

| Severity | Examples | First response |
|---|---|---|
| SEV-1 | Possible key compromise; unexplained order or balance; secret pushed to the repo; floor breached | Halt (L2/L3), revoke the affected key, page the owner |
| SEV-2 | Risk service or engine down; stale data persisting; backup failing; CI security job red on `main` | Confirm the halt or pause; fix forward via a PR |
| SEV-3 | A single failed alert, or a flaky test | Issue filed |

## 2. Playbooks

### 2.1 Secret committed or pushed (applies now)
1. **Revoke** the secret at its source (exchange, AWS, Telegram, GitHub) before anything else.
2. If it is an exchange key: check the exchange order and withdrawal history; halt the system.
3. Remove it from the branch through a PR. History cleaning is optional, because the repo is public and the secret must be assumed copied.
4. Write an incident note in the progress register: what, when, the blast radius, the fix, and how detection failed.

### 2.2 Suspected exchange key compromise (testnet now; production in Phase 8)
1. Press Emergency Stop (L2), or have the watchdog do it.
2. Delete the key in the exchange app (owner).
3. Review exchange orders and fills against `risk_approvals`; any order without an approval is confirmed misuse.
4. Rotate following the key ceremony (S8-02). Clearing the halt requires an incident report.

### 2.3 Kill switch fired (Phase 4+)
Follow ADR-007 escalation. Do not clear until the incident report shows the cause, the realised loss and a clean reconciliation run. Clearing requires Owner WebAuthn (S4-07).

**Stopping and clearing a halt (S4-07a, from 9 Dec 2026).** Testnet and paper only.

0. From the dashboard (S6-05 Part A): **Emergency stop** at the top of every page. In the account view it stops that account; in the admin view it stops the platform and clears a halt. Both need your security key, so register it before you need it. "NOT STOPPED" and "NOT CONFIRMED" mean what they say: read the halt state and try again. The admin view lists the platform's halt and every account's, the halted ones first, with the reason and the time (TD-64), and **Clear** beside each. If it says that the halt state could not be read, nothing is known about it: the stop still works, and only the platform and your own accounts can be chosen to clear. For another person's account then use the call in step 4.
1. Stop: the account owner calls `POST /api/v1/halt/stop` for their own account (step-up `halt.stop.account`, phrase `STOP ACCOUNT`); the platform owner calls `POST /api/v1/halt/platform/stop` for every account (step-up `halt.stop.platform`, phrase `STOP PLATFORM`). Both set L2, are idempotent and never lower a halt. Open entry orders are not yet cancelled by the stop (S4-07b): check the testnet account by hand.
2. Investigate while halted: the risk service refuses every entry for the halted account (or for all accounts under the platform halt), including after any restart.
3. Write the incident report (section 3): cause, realised loss, and what was checked. Until the reconciler exists (S4-12) there is no reconciliation run ID; the clear records "not available", so state in the report how the exchange and the database were compared by hand.
4. Clear: only the platform owner, in the admin context, calls `POST /api/v1/halt/clear` with `{"account_id": <account or null for the platform>, "incident_report": <20 to 4000 characters>}` and the step-up `halt.clear` (phrase `CLEAR HALT`) bound to that payload. A missing or short report is refused (422) and audited; a missing or mismatched step-up is refused (403) and audited; the halt is unchanged in both cases. The clear and the report are in `audit_log` (`halt.clear`).
5. Clearing only lifts the refusal. It never enables live trading, and every later entry still needs a risk approval.

### 2.4 Unexplained balance or order (Phase 4+)
L2 is automatic (S4-12). Reconcile manually against the exchange, classify the difference, and record a `reconciliation_adjustment` only with an explanation.

### 2.5 Vulnerability reported privately
Reports arrive via GitHub private vulnerability reporting (enabled 3 Dec 2026; see [SECURITY.md](../../SECURITY.md)). Acknowledge, assess, fix through a PR, and credit the reporter if they wish.

### 2.6 A backup failed, or the local database is lost (S6-15)
1. `status` names the failure. Fix the cause (disk full, folder not connected, AfrikaFX stopped), run `backup` and then `restore-check`.
2. If the database is lost, follow [BACKUP_AND_RECOVERY.md](../operations/BACKUP_AND_RECOVERY.md). Restore into an empty database only; never delete a damaged one first.
3. If a backup file and `BACKUP_KEY` may both have been copied by someone else, treat it as a personal-data breach: change every key in `.env` that can be changed, reset the logins, and report it as section 3 says.

## 3. Post-incident report template
Timeline (UTC); detection (which control, how fast); impact (orders, balances, data); root cause; actions taken; what would have prevented it; follow-up issues; and a statement that the reconciliation is clean before any restart.
