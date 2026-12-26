# [TD-55] Response headers on API answers and static files, and password-field help

| Field | Value |
|---|---|
| ID | TD-55 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** by Claude Web, 26 Dec 2026: items 1 to 3 (headers, caching, unused methods). Item 4 (password fields) follows once the password forms of #254, #110 and #381 are on `main` |
| GitHub | #382 |
| Labels | `priority:medium`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-12 Part B (#46) |
| Requirements | NFR-03; OWASP ASVS 4.0.3 L2 2.1.8, 2.1.12, 8.2.1, 14.4.4, 14.4.5, 14.5.1 |

## Objective
Every answer the web server gives carries the same basic protection headers as the pages do, and password fields help a person choose and check a password.

## Business justification
These are the gaps the review of the screens found. None exposes data by itself; each removes one layer of defence that the pages already have.

## Background
VERIFIED on 25 Dec 2026, on a production build on one computer:
1. Pages carry `X-Content-Type-Options`, `Strict-Transport-Security` and the other headers. Answers under `/api/` and files under `/_next/static/` do not carry these two.
2. Sign-in, session, invitation, account and exchange-key answers say `Cache-Control: no-store`. Several other API answers, refusals (401, 403) included, say nothing about caching.
3. A page asked for with a method nobody uses (`TRACE`) answers 500, not 405.
4. The password fields have no strength meter and no way to show what was typed.

## Detailed instructions
1. One middleware in the API sets `X-Content-Type-Options: nosniff` and `Cache-Control: no-store` on every answer that does not already set its own caching rule.
2. The web server's configuration sets `X-Content-Type-Options` and, in production, `Strict-Transport-Security` on everything it serves, `/api/` and static files included. Static files keep their long cache.
3. The proxy answers 405 to methods other than GET, HEAD and POST on pages.
4. A "Show" button on each password field (`aria-pressed`, hidden again on submit), and a length and common-pattern meter without a new package. Screening against a list of breached passwords stays in TD-31 Part B (#254).

## Scope
**In:** the four items. **Out:** any change of the CSP; TLS at the edge (Phase 6).

## Files or components
`api/src/tradeapi/app.py` or a new middleware module, `web/response-rules.mjs` (new, called by the preload `web/forwarded-for.mjs`), `web/scripts/check-forwarded-headers.mjs`, the password forms.

## Security considerations
A header set twice with two values is worse than one: the tests read the final answer, through the web server.

## Testing requirements
- API: every route of the permission matrix, refused and allowed, carries both headers.
- Web: a page, an API answer and a static file, through the built server.
- Browser: the show button; the field is masked again after a refused submit.

## Acceptance criteria
- [ ] No answer of the web server lacks `nosniff`, and none lacks HSTS in production.
- [ ] No API answer may be stored by a browser or a proxy.
- [ ] An unused method on a page is answered with 405.
- [ ] Every password field can be shown and hidden by keyboard and pointer.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with the ASVS rows in `phase-02-review.md` updated.

## Documentation updates
SECURITY_CONTROLS (headers), `phase-02-review.md`, the progress register.

## Pull request requirements
Its own PR. Critical: it changes security headers; the owner's "merge N".

## Risks and rollback
A wrong caching header could slow the dashboard; static files keep theirs. Rollback: revert, no data involved.

## Owner approvals
The owner's "merge N".

## Implementation note (items 1 to 3)
Items 2 and 3 are in the web server's preload, not in `next.config.ts` and `src/proxy.ts`: Next.js fails on `TRACE` before it runs `src/proxy.ts`, and that file does not see `/api/*`, static files, prefetched pages or Next.js's own redirects.
