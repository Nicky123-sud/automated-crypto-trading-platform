# [TD-38] Risk-service caller keys: compose wiring, account status in single-key mode, refusal counters

| Field | Value |
|---|---|
| ID | TD-38 |
| Phase / sprint | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 from Claude Web's review of #315 (findings K-3, K-4, K-5). The owner starts it by naming it in a Claude Code prompt |
| GitHub | #318 (filed 24 Dec 2026) |
| Labels | `priority:high`, `type:security`, `area:risk` |
| Depends on | TD-33 (#261, merged as `2633add`) |
| Classification | **Critical** (risk service, key handling): the owner's own "merge N" |

## Objective
Make per-account caller keys usable in the local stack, and refuse a disabled account in single-key mode too.

## Business justification
TD-33 is complete in code but cannot be switched on through compose. In single-key mode, today's default, a disabled account whose halt was cleared is still answered "not halted".

## Background
`platform_clear_halt` (0013) can clear the L2 halt that disabling an account raises (0008). Migration 0022 added `risk_account_active`, which the service reads only when a key map is configured.

## Technical requirements
1. **K-4:** both endpoints check `risk_account_active` in single-key mode as well: 403 `account_disabled`, nothing recorded; 503 if the status cannot be read. Order of checks otherwise unchanged.
2. **K-3:** `infra/compose/compose.yaml` passes `RISK_SERVICE_KEYS_FILE` to the risk service only, as a mounted secret file, and gives the bot its own key variable and `RISK_SERVICE_KEY_ID`. With none of them set, single-key mode keeps working. The bot container never receives the shared key when the map is on.
3. **K-5:** `/v1/approvals` counts `account_mismatch` and `account_disabled` in `auth_failures`, as `/v1/halt-check` does.

## Files or components
`risk/src/riskengine/app.py`, `infra/compose/compose.yaml`, `infra/compose/.env.example`, `risk/tests/`, `docs/security/SECRETS_MANAGEMENT.md` 6.2, `docs/operations/RUNBOOK.md`.

## Security considerations
No key, key id or account mapping in Git or a log. CI uses throwaway keys. The change can only add a refusal.

## Testing requirements
Database test through the real path (disable, clear the halt, ask): 403 on both endpoints in both modes. Unreadable status is 503. Compose renders in both modes, and the bot's environment has no shared key when the map is on. Counter tests. One mutation check per new guard.

## Acceptance criteria
- [ ] A disabled account is refused on both endpoints in both modes, with nothing recorded.
- [ ] The stack starts in single-key mode unchanged, and in per-account mode with a throwaway map.
- [ ] Both refusals are counted on both endpoints.

## Definition of done, documentation and deliverables
`docs/quality/DEFINITION_OF_DONE.md`; the two documents above; a progress-register entry; one draft PR with every template section.

## Risks and rollback
A wrong compose change stops the bot's entries (fail closed), never exits. Rollback: revert the PR.

Must be done before a second account trades (K-3) and before the first approved entry (K-4).
