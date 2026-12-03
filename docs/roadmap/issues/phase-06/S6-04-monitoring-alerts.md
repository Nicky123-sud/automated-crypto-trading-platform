# [S6-04] Monitoring, heartbeats, Telegram and email alerts

| Field | Value |
|---|---|
| ID | S6-04 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #86 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:backend`, `area:infrastructure` |
| Depends on | S6-02; owner provides alert recipients (M16) and creates the Telegram bot token, stored in Secrets Manager |
| Requirements | FR-28, NFR-01, ADR-007 escalation |

## Objective
Every critical event (risk events, halts, reconciliation failures, heartbeat loss, backup failure) reaches the owner by Telegram and email within 60 s, with escalation per ADR-007.

## Business justification
Controls that fire silently do not protect anyone. ADR-007's escalation timeline depends on alert delivery.

## Technical requirements
- Heartbeats: engine, risk, api and marketfeed write every 15 s. Missing for 2 min means L2 "silent engine" (S4-07) and a critical alert.
- `notify` service: reads critical `risk_events` and `halt_state` changes (LISTEN/NOTIFY), sends to Telegram (bot API) and SES email, records `alerts` with delivery latency.
- Escalation per ADR-007: repeat at 60 s, then every 15 min until the Owner acknowledges (an acknowledge button in the dashboard). SMS is optional, with the provider chosen by the owner.
- CloudWatch alarms: instance status, disk > 80%, memory, backup failure.
- Alert text contains no secrets and no account identifiers.

## Implementation scope
**In:** heartbeats, notifier, escalation, alarms, acknowledge.
**Out:** the watchdog's independent alert path (S6-07).

## Files or components
`engine/notify/`, `api/src/tradeapi/alerts/`, `db/migrations/versions/0007_ops.py`, `infra/terraform/modules/alarms/`.

## Dependencies
S6-02; owner inputs.

## Security considerations
The Telegram token lives in Secrets Manager. Inbound Telegram commands are S6-05 only, restricted to the owner's chat ID.

## Testing requirements
- Unit tests: escalation timing with a frozen clock; redaction.
- Integration: a staged critical event delivers within 60 s (measured).
- Heartbeat loss leads to L2 plus an alert.

## Acceptance criteria
Measured delivery under 60 s in 10 consecutive trials, and escalation repeats until acknowledged.

## Definition of done
Global definition of done.

## Documentation updates
`docs/operations/MONITORING_AND_ALERTING.md`.

## Pull request expectations
Branch `feat/<issue>-alerts`.

## Risks and rollback
Telegram or SES outage. Two channels give redundancy, and the watchdog has a third path.
