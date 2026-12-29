# [S2-27] AfrikaFX official website: pages and content, built and shown locally

| Field | Value |
|---|---|
| ID | S2-27 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (marked by Claude Web on 29 Dec 2026). Filed 29 Dec 2026 on the owner's request |
| GitHub | #493 |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-15a (#281, DONE), S2-15b (#279, DONE), S2-15b-2 (#280, DONE) |
| Requirements | Owner's request of 29 Dec 2026; A74 (brand); BRAND_GUIDELINES sections 1, 5 and 6; ADR-012 |

## Objective
A small public website in the AfrikaFX brand that says honestly what the platform is, ready to be put online under S6-17.

## Business justification
The owner asked for an official website. Nobody outside the platform can read today what it is, how it protects an account and how a person gets in.

## Background
VERIFIED at `0d24a6b`: no website or ticket for one exists. The dashboard (`web/`) sends every visitor without a session to the sign-in page. Building the site is allowed; publishing it is not yet: hosting, cost and the publication itself wait for the owner (S6-17, #494). On 29 Dec 2026 (16:54 UTC) the owner reported that their lawyer said the AfrikaFX name and logo may be used in public. This records the owner's statement; Claude has not seen the advice.

## Detailed instructions
1. Build it as its own static site in `site/`, separate from the dashboard, so that the public site and the sign-in never share an address, a cookie or a security policy. Reuse the logo files, fonts and colour tokens, and only packages the repository already has.
2. Pages: **Home** (what it is, in three sentences, and who it is for); **How it works** (market data, strategy, independent risk check, order, stop, record); **Safety** (your money stays in your own exchange account, no withdrawal permission, limits of 0.5% per trade, 2% per day and 10% in total, emergency stop); **How strategies are tested** (method and gates, no results); **Access** (by invitation today; the owner decided on 29 Dec 2026 that anyone may apply and the owner approves, S2-28 #500, so keep the text in one place and change it only when that is switched on); **Questions**; **Contact**; **Risk notice**; **Privacy**.
3. Take every sentence about the product from something the code does today. What is planned is marked as planned. State that nothing trades real money.
4. Show the limits as limits, never as a promise: prices can jump past a stop, and a loss can be larger than the limit.
5. No profit figures, no backtest results, no testimonials, no user counts, no price ticker. Follow "Claims never used" in BRAND_GUIDELINES, and add a test that fails when one of those phrases appears.
6. The Risk notice and Privacy pages carry drafts, clearly marked, until the lawyer has read them (#101, #304).
7. No forms, cookies, analytics or outside requests in this version. Dashboard pictures use made-up data and say so on the picture.

## Scope
**In:** the steps above, their tests and documents.
**Out:** Putting it online, buying a domain, hosting (S6-17); public sign-up; a sign-up or waiting list; prices, performance or research results. Any live mode, production credential or host, real money, testnet order, risk-limit change or cloud spend.

## Files or components (hypotheses until refined against the code)
`site/` (new), `pnpm-workspace.yaml`, `.github/workflows/ci.yml` (build, link check, accessibility), `docs/brand/`

## Dependencies
S2-15a (#281, DONE), S2-15b (#279, DONE), S2-15b-2 (#280, DONE).

## Security considerations
Static files only, no secret and no address of the dashboard. A strict content security policy. No personal name, email or phone number is committed: the owner supplies the contact at publishing time (S6-17). The repository is public, so drafts are public too.

## Testing requirements
- Every page builds, every link works, headings and contrast pass the accessibility check.
- The forbidden-phrase test, shown to fail on a planted phrase.
- No request leaves the page's own address.
- Pictures of every page, phone and desktop, for the owner.

## Acceptance criteria
- [ ] All nine pages open on the owner's computer.
- [ ] Each product claim names its source in the pull request.
- [ ] The owner has read the text and said it is right.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
BRAND_GUIDELINES (website section), ASSET_REGISTER, README, RUN_IN_BROWSER.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Low while it stays local. The risk is a claim that is not true or not allowed; the text review and the phrase test address it.

## Owner approvals
Critical only for the CI workflow change. The owner's "merge N". Filing this issue authorises nothing (A25).
