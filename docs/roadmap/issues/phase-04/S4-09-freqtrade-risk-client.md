# [S4-09] Freqtrade risk client: fail-closed approval, stake from approval, halt re-check before send

| Field | Value |
|---|---|
| ID | S4-09 |
| Phase | 4: Risk and execution |
| State | **READY** (batch 11e, Claude Web, 14 Dec 2026; refined to the full standard, EXECUTION_PROTOCOL.md section 6) |
| GitHub | #67; folds TD-21 (#217) |
| Labels | `priority:critical`, `type:security`, `area:trading`, `area:risk` |
| Depends on | S3-01, S4-02, TD-17, S4-04 Part A, S4-07a (all merged); #246's notations (TD-30, final) |
| Requirements | ADR-003, ADR-009, ADR-014, ADR-007 (L2), NFR-02, NFR-06, FR-29, NEW-7 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web for batch 11e (14 Dec 2026). **Every PR for this ticket waits for the owner's "merge N" (A47); it is critical.**

| Item | Value |
|---|---|
| Branch | `feat/67-freqtrade-risk-client`, from `main`, built against #246's contract (final) |
| Owner approvals | Before start: none; A1.3 option A Approved by the owner, 14 Dec 2026 13:11 UTC (below). Before merge: the owner's "merge N" (critical) |
| New dependencies | None (standard library only in the Freqtrade image) |
| Migration | None; no grant change (the risk service already reads `halt_state`) |
| PR opens | When #246 or #219 has merged (Track A cap, A59) |

### Outcome
No Freqtrade entry can reach the exchange without a fresh, recorded risk-service approval for that account, and no entry is sent while the account or the platform is halted, or while the halt cannot be read.

### Scope
**In:** `HttpRiskClient` (approval call, signing, parsing), its selection in `engine/strategy/base.py` for dry-run, the halt re-check (A1.3), tests, docs. **Out:** the S4-06 gate, S4-04 Part B values, any live mode, any testnet order run, changes to the approval contract beyond the halt read below.

### Contracts
- `POST /v1/approvals` v1: unchanged.
- New (A1.3): `POST /v1/halt-check`, body `{"account_id": "<canonical uuid>", "request_id": "<canonical non-nil uuid>"}` (TD-36, #267: a fresh uuid4 per check; any other shape, the old `{"account_id"}` alone included, is `invalid_request` / `malformed_body`; every 200 answer echoes `request_id` inside the signed body, and the bot refuses an answer that does not echo its own id as `halt_unknown`; the service stores nothing), signed exactly like approvals (TD-17 headers, replay window, the body-size limit before the read). Answers: 200 `{"halted": false, "reasons": []}`; 200 `{"halted": true, "reasons": ["platform_halt:L2", ...]}` (fixed words and the level only); 503 `{"halted": true, "reasons": ["halt_unknown"]}` when unreadable; 401 when unsigned.

### A1.3 Halt re-check: option A, Approved by the owner, 14 Dec 2026 13:11 UTC
Option A: the signed, read-only `POST /v1/halt-check` on the risk service, called from `confirm_trade_entry` after the cached approval passes and immediately before returning True. It reuses the service's fail-closed `read_halt`, needs no migration, no new database role and no grant for the Freqtrade container, and records no second approval.

The owner's seven requirements: (1) reuse `read_halt`; (2) never modify halt state; (3) verify authenticity and freshness; (4) an unavailable, invalid or unverifiable response rejects the entry; (5) the late check runs in `confirm_trade_entry`; (6) no duplicate approval rows; (7) the risk service stays the only halt authority. Each answer of the endpoint (and of `/v1/approvals`) carries `X-Risk-Response-Signature` so the client can refuse an unverifiable answer (requirement 3 and 4; batch 11e fixes F1).

Rejected by the owner: (B) a read-only database role for the Freqtrade container; (C) a second `POST /v1/approvals` in `confirm_trade_entry`.

### Failure modes (all fail closed for entries; exits never call the service)
Timeout (1 s); connection refused; any non-200; a body that does not parse or fails `ApprovalResponse`; `decision != "approve"`; a missing quantity or approval id; an approval older than `APPROVAL_TTL_SECONDS` (Provisional 10 s, may only be lowered) or already used; an amount above the approved quantity; a halt-check that is not 200 `halted: false`. Each gives no entry and a log line with a fixed reason (`halted_before_send`, `halt_unknown`, `approval_stale`, ...), never an exception into Freqtrade.

### Increments
(a) the signer and a known-answer test; (b) `HttpRiskClient.size()` = one `POST /v1/approvals` in `custom_stake_amount`, caching `{approval_id, client_order_id, quantity, obtained_at}` per pair; (c) `confirm_trade_entry` uses that approval once (amount at most the quantity, within the TTL), then runs the halt re-check as the last step before returning True; (d) the halt-check endpoint in the risk service; (e) `order_filled` stores `approval_id` and `client_order_id` on the trade (custom data, NFR-06); (f) docs.

### Security and financial impact
This is the hop that makes risk approval mandatory (ADR-003). Signing uses `RISK_SERVICE_KEY` from the environment, never logged. The signer produces what `riskengine.auth.authenticate` accepts: a standard-library signer in `tradecore` (installable in the Freqtrade image without new packages) or a standard-library copy in `engine/strategy` with a known-answer test against `riskengine.auth`. One float conversion, at the Freqtrade boundary, in one function with a scoped exemption and a test.

### Rollback
Revert; strategies fall back to `RefuseAllRiskClient` (no entries).

## Objective
Connect the strategy base to the risk service: `custom_stake_amount` asks for a signed approval (1-second timeout) and takes the stake from its quantity; `confirm_trade_entry` uses that approval once and re-checks the halt immediately before the order is sent; any failure means no trade.

## Business justification
This is the hop that makes risk approval mandatory for Freqtrade entries (ADR-003). ADR-009 showed Freqtrade fails open on callback errors, so the client must catch everything itself. TD-21 closes the window between an approval and the send.

## Technical requirements
As in "Contracts", "Failure modes" and "Increments" above. `RefuseAllRiskClient` stays the default when the URL or key is missing; backtest and hyperopt keep `BacktestRiskClient`.

## Implementation scope
**In:** client, endpoint, wiring, tests, docs. **Out:** see "Scope" above.

## Files or components
(Hypotheses until checked.) `engine/strategy/risk_client.py`, `engine/strategy/base.py`, `engine/strategy/container_tests/`, `engine/tests/`, a request signer, `risk/src/riskengine/app.py` and `halt.py` (A1.3 endpoint), `risk/tests/`, `docs/adr/ADR-009-*.md`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`, `docs/architecture/EXCHANGE_INTEGRATION.md`.

## Dependencies
S3-01, S4-02, TD-17, S4-04 Part A, S4-07a (merged); #246 (TD-30, final).

## Security considerations
The key is never logged or put in an error; requests are signed and time-bound (TD-17); the halt check fails closed; exits are never blocked.

## Testing requirements
Table-driven failure modes (each above) give stake 0 / False. Every body the client builds passes `ApprovalRequest.model_validate` (TD-30 notations: `format(d, "f")` of a quantized Decimal, an aware UTC `signal_ts`, canonical `str(uuid)`). A signature known answer. The halt-check endpoint: unsigned 401, replay refused, halted account, halted platform, unreadable (503, `halt_unknown`), cross-account (account B's halt never reported for A, A's never for B). TD-21: an approval then an account halt gives no entry; the same for a platform halt and an unreadable halt; an exit during a halt still goes out. Latency p99 < 2 s on the local stack (NFR-02). A container test in the pinned Freqtrade image with a mocked risk service. A dry-run integration (`dry_run: true` only) shows a refusal recorded with the trade's request id. Commands: `uv run ruff check . && uv run ruff format --check . && uv run mypy`; `uv run pytest -q engine/tests risk/tests`; the container tests as in TESTING_STRATEGY; then `uv run pytest -q` on a fresh database.

## Acceptance criteria
Every failure mode refuses; no entry is sent while halted or with an unreadable halt (tests above); the stake comes only from the approval; exits never wait on the service; #219's import-boundary test still passes; coverage gates unchanged or higher; ADR-009's "callback error" row marked Done. The PR states that the real service still refuses every entry (`permission_gate_not_implemented` / `exposure_caps_not_configured`) until S4-06 and S4-04 Part B; only the approved-entry dry-run acceptance waits for S4-04 Part B values.

## Definition of done
Global definition of done, with evidence: the CI run on the head, pasted pytest counts, the container-test output and the latency numbers.

## Documentation updates
ADR-009, RISK_ENGINE_ARCHITECTURE (halt-check endpoint, refusal words), EXCHANGE_INTEGRATION (entry path), the TD-21 file, the progress register.

## Pull request expectations
Branch `feat/67-freqtrade-risk-client`; security-critical; "Refs #67"; "Closes #217" only if every TD-21 criterion has evidence (the owner-run testnet case stays listed as not run).

## Risks and rollback
A slow risk service means missed trades, which is acceptable. Rollback: revert to `RefuseAllRiskClient`.
