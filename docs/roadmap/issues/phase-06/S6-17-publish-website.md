# [S6-17] Put the AfrikaFX website online: name check, domain, hosting

| Field | Value |
|---|---|
| ID | S6-17 |
| Phase | 6: Paper trading and operational monitoring |
| State | **BLOCKED**, filed 29 Dec 2026. Waits for the owner's items below |
| GitHub | #494 |
| Labels | `priority:medium`, `type:feature`, `area:infrastructure`, `needs:owner-decision`, `status:blocked` |
| Depends on | S2-27 (website built); the owner's approval of the domain and hosting cost; the lawyer's reading of the Risk notice and Privacy pages |
| Requirements | Owner's request of 29 Dec 2026; C1; A37 (no spend without approval) |

## Objective
The finished website is reachable at the owner's own domain.

## Business justification
A website nobody can reach has no use. It can go online before, and apart from, the trading platform.

## Background
S6-01 (#83) and S6-02 (#84) cover the trading platform on AWS. The website is static and needs neither. A74 allows the logo in the repository; public marketing use was held back until the checks of BRAND_GUIDELINES section 5. On 29 Dec 2026 (16:54 UTC) the owner reported that their lawyer said the AfrikaFX name and logo may be used in public. This records the owner's statement; Claude has not seen the advice.

## Detailed instructions
1. Claude prepares one page for the owner: two or three hosting options for a static site and the domain, with that day's prices and sources, and one recommendation.
2. Name: answered by the owner (see Background). Bring BRAND_GUIDELINES section 5 and the decision register into line with it. Still no ™ or ®, and no claim that the name is registered or licensed.
3. The owner buys the domain in their own name and opens the hosting account. Claude never holds that password.
4. The owner supplies the public contact address.
5. Publish with a workflow the owner starts by hand; no key is stored in GitHub.
6. Check HTTPS, headers, links and the risk notice on the real address, and write down how to take the site offline.

## Scope
**In:** the steps above, their tests and documents.
**Out:** The dashboard or the API on the public site; public sign-up; advertising. Any live mode, production credential or host, real money, testnet order, risk-limit change or cloud spend.

## Files or components (hypotheses until refined against the code)
`.github/workflows/` (new, manual start), `docs/operations/WEBSITE.md` (new)

## Dependencies
S2-27 (website built); the owner's approval of the domain and hosting cost; the lawyer's reading of the Risk notice and Privacy pages.

## Security considerations
No long-lived hosting key in GitHub. The website shares nothing with the platform's account or address. The domain account has two-step sign-in.

## Testing requirements
- Headers, certificate, links and accessibility on the real address.
- A trial of taking the site offline and back.

## Acceptance criteria
- [x] The owner recorded that the name may be used in public (29 Dec 2026).
- [ ] The site opens at the owner's domain over HTTPS.
- [ ] The lawyer has read the Risk notice and the Privacy page.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
`docs/operations/WEBSITE.md`, decision register (domain, host, cost), BRAND_GUIDELINES section 5.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Medium: publishing is public and may be copied. Take the site offline from the hosting account.

## Owner approvals
The owner's written approval of the cost and the publication, and the "merge N". Filing this issue authorises nothing (A25).
