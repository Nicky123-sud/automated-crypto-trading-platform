# [TD-02] Log redaction: secrets written as name=value in free text, and `signature`

| Field | Value |
|---|---|
| ID | TD-02 |
| Phase | 2: Backend and owner dashboard (technical debt from the S2-01 review) |
| State | REFINED (7 Dec 2026). Must be DONE before S2-14a. READY when the owner names it in the Claude Code prompt (A38) |
| GitHub | #113 (published 4 Dec 2026) |
| Labels | `priority:high`, `type:security`, `area:backend` |
| Depends on | S2-01 (merged) |
| Requirements | NFR-03 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `813c498`. Not READY until Claude Web marks it READY.

| Item | Value |
|---|---|
| Branch | `fix/113-free-text-redaction` |
| Owner approvals | None before starting. Before merging: non-critical under A34 (logging only; no auth, key, risk or workflow change); a detailed security review; self-merge allowed under A38 when CI is green and Claude Web recommends it |
| Migration | None |
| Files (hypotheses) | `api/src/tradeapi/logging.py` (`scrub_text`, the sensitive-name pattern), `api/tests/test_api_logging.py`; if the engine has its own redaction, the same rule is applied there (check `engine/` for a logging helper in increment 1) |
| Scope note | Also mask `credential`, `assertion`, `clientDataJSON` and `attestationObject` names, which S2-05 will handle (defence in depth; S2-05 does not log them) |

### Failure modes
| Failure | Behaviour |
|---|---|
| A secret in free text matching `name=value` or `name: value` | Value replaced by `[REDACTED]` |
| Ambiguous text | Over-redact; never under-redact |
| Redaction raises | The log line is dropped and a fixed message `log_redaction_error` is written; the request is not affected |

### Implementation increments
1. Evidence-table tests (each must fail on `main` first), then the pattern change.
2. Hypothesis property test and the uvicorn query-string regression test.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -q api/tests/test_api_logging.py && uv run pytest -q
```

### Evidence artefacts
CI run link; the test names that failed before the change and pass after.

### Rollback
Revert the PR.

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
