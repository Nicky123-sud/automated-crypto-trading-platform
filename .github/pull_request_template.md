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

## Merge eligibility (docs/governance/MERGE_POLICY.md, A22)
<!-- State "Routine (Claude may merge)" or "Owner approval required: <category>". List the changed paths checked against section 4 of the policy. -->
- Classification:
- Conditions 1–9 evidence (checks, security results, open alerts, review state, acceptance criteria, ruleset enforced):

## Documentation updated
- [ ] docs/progress-register.md entry added
- [ ] Decision register / ADR updated if a decision changed

## Checklist
- [ ] Branch is not `main`; this PR is the only route to `main`
- [ ] No secrets, `.env` files or production credentials
- [ ] No live trading path enabled (`dry_run` remains true)
- [ ] Money and quantities use `Decimal`
- [ ] No test, scan or finding was skipped or suppressed without a written reason
