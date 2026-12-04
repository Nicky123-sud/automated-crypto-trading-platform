# [TD-02] Log redaction: secrets written as name=value in free text, and `signature`

| Field | Value |
|---|---|
| ID | TD-02 |
| Phase | 2: Backend and owner dashboard (technical debt from the S2-01 review) |
| State | SPEC: Phase 2 is approved (A26). Must be DONE before S2-14 |
| GitHub | #113 (published 4 Dec 2026) |
| Labels | `priority:high`, `type:security`, `area:backend` |
| Depends on | S2-01 (merged) |
| Requirements | NFR-03 |

## Objective
Close a redaction gap found in the review of PR #112. `tradeapi.logging` masks sensitive keys in structured fields, Bearer and Basic credentials, and URL passwords. It does **not** mask secrets that appear as `name=value` inside free text, and it has no rule for `signature`.

## Evidence (reproduced on the PR #112 head, 4 Dec 2026)
Logged with `configure_logging` and checked against the output:

| Input | Masked? |
|---|---|
| exception text `https://api.x/y?apiKey=AAA111&signature=SIG222` | No: both values printed |
| stdlib log message `password=PW444` | No |
| structlog field `detail="token=TOK777"` (non-sensitive key, value holds a secret) | No |
| `Bearer TOK333` in exception text | Yes |
| `postgresql://u:PW555@db` in exception text | Yes |
| structlog field `api_secret="S666"` | Yes |

## Why it matters
- S2-14 stores users' exchange keys, and Phase 4 calls the exchange. HTTP client errors routinely include the full request URL.
- Binance signs requests in the query string (`signature=`), and some clients put the API key in the query.
- One leaked line exposes another user's credentials (ADR-012, I2 and I6 in the threat model).

## Technical requirements
- `scrub_text` masks the value of any `name=value` or `name: value` pair whose name matches the sensitive pattern, in query strings, form bodies, JSON-ish text and log messages. Example: `apiKey=AAA111` becomes `apiKey=[REDACTED]`.
- Add `signature` and `credential` to the sensitive pattern, so it reads `secret|token|password|key|authorization|cookie|signature|credential`.
- Leave every currently masked case unchanged, and keep over-redaction acceptable. Never under-redact to keep a message readable.
- Keep the redaction processor in the same place in the chain, after exception formatting.

## Tests
- Every row of the evidence table becomes a test that asserts the value is absent.
- Property test (Hypothesis, already pinned): for random sensitive names and random values (URL-safe), embedded in URLs, messages and tracebacks, the value never appears in the output.
- A real-uvicorn regression test: a request whose query string carries `?apiKey=…&signature=…` leaves neither value in the log.

## Acceptance criteria
- All evidence rows are masked; the existing 88 API tests still pass; `tradeapi` coverage stays ≥ 90%.

## Definition of done
Global definition of done ([DEFINITION_OF_DONE.md](../../../quality/DEFINITION_OF_DONE.md)).

## Pull request expectations
Branch `fix/<issue>-free-text-redaction`. A small PR with a detailed review (security).

## Risks and rollback
Low. Rollback: revert the PR.
