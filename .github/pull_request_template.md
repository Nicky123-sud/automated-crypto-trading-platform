<!-- Every section is required. Write "None" rather than deleting a section. -->

## Related issue
Closes #

## Summary of changes

## Architecture impact
<!-- Does this change an Approved decision or the architecture? If yes, link the ADR and the owner's written approval. -->

## Security impact
<!-- Secrets, keys, permissions, auth, network exposure, new dependencies. -->

## Risk-control impact
<!-- Does this touch risk/, engine/, watchdog/, libs/tradecore/ or api/auth/? Confirm no limit was changed (0.5% / 10% / 2%). -->

## Tests added or changed

## Test and scan results
<!-- Paste commands and outcomes, or link the CI run. Do not summarise a result you did not see. -->

## Known limitations

## Merge gate (A34)
<!-- Critical (owner's explicit "merge N" required): risk limits or risk-engine logic, order placement/cancel paths, kill switch/watchdog, auth/crypto/key handling, migrations that drop or alter data, CI/security workflows, production or real money. Also critical (7 Dec 2026, #125): governance documents (CLAUDE.md, decision register, constitution, EXECUTION_PROTOCOL, merge rules, PR template, ruleset files); position sizing, capital, ledger or any financial calculation; exchange integration, and strategy or ML code that feeds orders; any migration that changes RLS policies, grants or roles; new or upgraded dependencies. Otherwise non-critical. Gate 1 includes: and Claude Web's review recommends the merge. Detailed review for engine, risk, capital, exchange, security, credentials, deployment, financial calculations. -->
- Classification (critical / non-critical; review depth):
- Auto-merge (A73): eligible or not, as the `automerge-policy` check says. If not eligible, write "waits for merge N":
- Gate evidence (CI run on the head commit, up to date with `main`, review comments, Claude Web's merge recommendation, acceptance criteria and coverage, secrets/dependencies/permissions):

## Documentation updated
- [ ] docs/progress-register.md entry added
- [ ] Decision register / ADR updated if a decision changed

## Checklist
- [ ] Branch is not `main`; this PR is the only route to `main`
- [ ] No secrets, `.env` files or production credentials
- [ ] No live trading path enabled (`dry_run` remains true)
- [ ] Money and quantities use `Decimal`
- [ ] No test, scan or finding was skipped or suppressed without a written reason
