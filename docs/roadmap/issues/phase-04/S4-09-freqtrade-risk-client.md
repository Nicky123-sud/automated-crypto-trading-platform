# [S4-09] Freqtrade risk client: fail-closed callback, stake from approval

| Field | Value |
|---|---|
| ID | S4-09 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #67 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `area:trading`, `area:risk` |
| Depends on | S3-01, S4-04 |
| Requirements | ADR-003, ADR-009, NFR-02 |

## Objective
Connect the strategy base to the risk service: `confirm_trade_entry` asks for approval with a 1-second timeout, `custom_stake_amount` uses the approved quantity, and any failure means no trade.

## Business justification
This is the hop that makes risk approval mandatory for Freqtrade entries (ADR-003). ADR-009 showed Freqtrade fails open on callback errors, so the client must catch everything itself.

## Technical requirements
- `HttpRiskClient(base_url, timeout=1.0)`: a POST to `/v1/approvals`. Any exception, timeout, non-200 response, schema mismatch or `decision != approve` returns `False`.
- The approval ID and client order ID are attached to the trade (custom data), so the order and the approval can be traced (NFR-06).
- `custom_stake_amount` returns `approved_quantity × entry_price` (Decimal, then converted at the Freqtrade boundary, the only float conversion, isolated and documented). It returns 0 when there is no fresh approval for the pair.
- Exits (`custom_exit`, stoploss) never call the risk service.
- The halt check runs before calling the service.

## Implementation scope
**In:** client, wiring, tests, an ADR-009 status update.
**Out:** none.

## Files or components
`engine/risk_client.py`, `engine/strategy_base.py`, `engine/tests/`.

## Dependencies
S3-01, S4-04.

## Security considerations
The single float conversion at the Freqtrade boundary gets an explicit no-float lint exemption, scoped to one function, with a comment and a test. Exits are never blocked.

## Testing requirements
- A table-driven test over failure modes (timeout, connection refused, 500, malformed JSON, refuse, approve) checks the callback result.
- A latency test: risk round trip under 2 s p99 on the local stack (NFR-02).
- Dry-run integration: a signal produces an approval record, and the trade carries its ID.

## Acceptance criteria
Every failure mode returns `False`, and ADR-009's "callback error" row is marked Done.

## Definition of done
Global definition of done.

## Documentation updates
ADR-009, `RISK_ENGINE_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-risk-client`; security-critical.

## Risks and rollback
A slow risk service means missed trades, which is acceptable. Rollback: revert to `RefuseAllRiskClient`.
