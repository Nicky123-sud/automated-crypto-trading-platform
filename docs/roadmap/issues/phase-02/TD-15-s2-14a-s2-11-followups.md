# [TD-15] Follow-ups from the review of S2-14a (#180) and S2-11 (#181)

| Field | Value |
|---|---|
| ID | TD-15 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC (8 Dec 2026), LOW priority. Not READY; refine with the S2-12 phase review or when the owner names it |
| GitHub | #184 |
| Labels | `priority:low`, `type:security`, `area:backend`, `area:infra` |
| Depends on | S2-14a, S2-11 merged |

## Items (from Claude Web's review, 8 Dec 2026)
1. **Count the key submission after the step-up, not before.** In `PUT /accounts/{id}/exchange-key` every attempt counts against 5 per hour before the hardware-key check, so someone holding a session (without the hardware key) can burn the limit and block the owner's own submission for an hour. Count after `verify_step_up` and before the exchange call (the limit protects the exchange call and the audit log); failed step-ups are already throttled by the step-up rules. Test both orders.
2. **ZAP sees only the login page.** The `dast` job scans the unauthenticated dashboard. Add an authenticated scan using the e2e job's throwaway user (session cookie injected, never logged), still passive, still High-only gate.
3. **Trivy mounts the Docker socket.** The official, digest-pinned scanner container mounts `/var/run/docker.sock` (read-only flag does not restrict the API). Replace with `docker save` to a tar scanned with `trivy image --input`, which needs no socket.
4. **Testnet `canWithdraw` verification.** S2-14a refuses any key whose account reports withdrawal enabled. If the first real testnet key (CO-3, owner machine) is refused for that reason alone, record what the testnet reports and propose a rule; do not loosen it without the owner's approval.

Each item is its own small PR when taken.
