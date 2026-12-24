# [TD-40] Local stack passes the security-key, bot-connection and origin settings to the API

| Field | Value |
|---|---|
| ID | TD-40 |
| Phase | 2: Backend and owner dashboard |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #321 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:high`, `type:bug`, `area:devops`, `area:backend` |
| Depends on | S2-05 (#39, DONE), S2-08 (#42, DONE). Before S2-05b (#221) |
| Requirements | A40, NFR-03 |

## Objective
A normal local start gives the API every setting its merged features need, so security keys can be registered and the dry-run bot's portfolio and metrics can be read.

## Business justification
Two merged features are switched off in the normal stack only because their settings are not passed.

## Background
VERIFIED at `c2bd319`: the `api` service in `infra/compose/compose.yaml` has no `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGINS`, `WEBAUTHN_RP_NAME`, `WEB_ORIGINS`, `FREQTRADE_DRYRUN_ACCOUNT_ID`, `FREQTRADE_API_URL`, `FREQTRADE_API_USERNAME` or `FREQTRADE_API_PASSWORD`, although `api/src/tradeapi/settings.py` reads them. In a running copy `GET /portfolio` and `/metrics` answered `unavailable`, `no simulated account bound`. `API_ENV` defaults to `production`, where `http://localhost` origins are refused.

## Detailed instructions
1. Pass the settings above to `api` only, empty by default, so an unset value keeps today's fail-closed answer.
2. Document names (never values) in `.env.example`; give the localhost values and why they need `API_ENV=local`.
3. The bot credentials go to the API only; `web`, `risk` and `marketfeed` never receive them.
4. Extend the CI stack step: with the values set, `/portfolio` answers `simulated` for the bound account and `unavailable` for another; WebAuthn registration options are offered.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** New screens (S2-05b), any change to step-up rules, weaker origin checks in production. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`infra/compose/compose.yaml`, `infra/compose/.env.example`, `.github/workflows/ci.yml` (stack job), `docs/operations/LOCAL_STACK_RUNBOOK.md`

## Dependencies
S2-05 (#39, DONE), S2-08 (#42, DONE). Before S2-05b (#221)

## Security considerations
No secret value committed. The API gains read access to the dry-run bot only. Production keeps https-only origins.

## Testing requirements
- Compose configuration test: which service holds which name.
- Stack job: the calls in step 4, and secrets absent from the API log.

## Acceptance criteria
- [ ] Portfolio and metrics are labelled simulated for the bound account in the CI stack.
- [ ] A second account still gets `unavailable`.
- [ ] With the settings empty, behaviour is unchanged.
- [ ] CI green.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
LOCAL_STACK_RUNBOOK, LOCAL_DEMO_RUNBOOK, SECRETS_MANAGEMENT.

## Deliverables
Compose settings, CI evidence.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
A wrong origin blocks registration (fail closed). Revert the PR.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". It touches auth settings and a CI workflow. Filing this issue authorises nothing (A25).
