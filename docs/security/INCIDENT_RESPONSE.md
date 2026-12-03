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
3. Remove it from the branch through a PR. History cleaning is optional, because the repo was public from 2 to 3 Dec 2026 (and may be again), so any pushed secret must be assumed copied.
4. Write an incident note in the progress register: what, when, the blast radius, the fix, and how detection failed.

### 2.2 Suspected exchange key compromise (testnet now; production in Phase 8)
1. Press Emergency Stop (L2), or have the watchdog do it.
2. Delete the key in the exchange app (owner).
3. Review exchange orders and fills against `risk_approvals`; any order without an approval is confirmed misuse.
4. Rotate following the key ceremony (S8-02). Clearing the halt requires an incident report.

### 2.3 Kill switch fired (Phase 4+)
Follow ADR-007 escalation. Do not clear until the incident report shows the cause, the realised loss and a clean reconciliation run. Clearing requires Owner WebAuthn (S4-07).

### 2.4 Unexplained balance or order (Phase 4+)
L2 is automatic (S4-12). Reconcile manually against the exchange, classify the difference, and record a `reconciliation_adjustment` only with an explanation.

### 2.5 Vulnerability reported privately
Reports arrive via GitHub private vulnerability reporting (enabled 3 Dec 2026; see [SECURITY.md](../../SECURITY.md)). Acknowledge, assess, fix through a PR, and credit the reporter if they wish.

## 3. Post-incident report template
Timeline (UTC); detection (which control, how fast); impact (orders, balances, data); root cause; actions taken; what would have prevented it; follow-up issues; and a statement that the reconciliation is clean before any restart.
