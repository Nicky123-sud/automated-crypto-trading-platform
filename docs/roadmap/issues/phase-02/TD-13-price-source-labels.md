# [TD-13] Price endpoints must keep the stored source label (A40)

| Field | Value |
|---|---|
| ID | TD-13 |
| Phase | 2: Backend and owner dashboard (defect found by S2-11's e2e job, #181, 8 Dec 2026) |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt (A38). Merge **before** S2-11 (#181) |
| GitHub | #182 |
| Labels | `priority:high`, `type:bug`, `area:backend` |
| Depends on | S2-07, S2-08 (both DONE) |
| Requirements | A40 (real-data rule), FR-07 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `70d64cb`.

| Item | Value |
|---|---|
| Branch | `fix/td-13-price-source-labels` (from `main`, not stacked) |
| Owner approvals | Before merging: **critical** is not triggered by the code (read endpoint, no auth or order path), but A40 and A47 apply: the owner's "merge N" |
| Migration, new dependencies | None |
| Files (hypotheses) | `api/src/tradeapi/market/routes.py` (`prices`), `api/src/tradeapi/market/ws.py` (`annotate`), `api/tests/read/`, `api/tests/market/`, `api/openapi.json` only if the schema changes |

## Finding (VERIFIED by Claude Web in code)
1. `GET /api/v1/prices` sets `source="live"` for every stored price, whatever the message says, so a `simulated` fixture shows as LIVE (A40 breach).
2. The relay writes `source: "public"` (`engine/marketfeed/binance_public.py`, `SOURCE`), which is not in the API's `Source` set (`live`, `testnet`, `simulated`, `unavailable`). The WebSocket passes it through unchanged, and the dashboard's `isSource` rejects it, so a pushed real price would show as unavailable. Nothing maps the relay's word to the dashboard's.

## Requirements
- One mapping table in one module, used by both the snapshot endpoint and the WebSocket: `public` (real Binance public market data) maps to `live`; `testnet` and `simulated` pass through; `live` passes through; **any other or missing value maps to `unavailable`** with a fixed reason, never to `live` (fail closed).
- The label of a price is the label of the message it came from; no endpoint invents one.
- Tests: a stored `simulated` price answers `simulated`; `testnet` answers `testnet`; relay `public` answers `live` on the endpoint and on the socket; an unknown value answers `unavailable`; a hypothesis test that no input outside the allow-list ever yields `live`.
- Do not change what the relay writes (S2-07 is DONE); the mapping lives at the API edge.

## Acceptance criteria
The tests above pass; the Overview shows SIMULATED for the e2e fixture and LIVE for relay messages; no change to any limit or risk code.

## Rollback
Revert the PR; both endpoints return to their previous labels.
