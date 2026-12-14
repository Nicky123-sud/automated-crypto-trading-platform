# [TD-11] Live-price WebSocket through the dashboard's web server

| Field | Value |
|---|---|
| ID | TD-11 |
| Phase | 2: Backend and owner dashboard (technical debt found while capturing the S2-10 screenshots, 8 Dec 2026) |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt (A38) |
| GitHub | #175 |
| Labels | `priority:medium`, `type:feature`, `area:frontend`, `area:backend` |
| Depends on | S2-07 (DONE), S2-09 (DONE), TD-03 (#169, the web server's forwarded-address preload) |
| Requirements | FR-05, NFR-08 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `41c510d`. Option A is chosen (recommended; no new tool, so no owner decision is needed).

| Item | Value |
|---|---|
| Branch | `fix/175-websocket-proxy` |
| Owner approvals | Before starting: none. Before merging: **critical** (auth-adjacent request path, A34 and #125): the owner's "merge N" |
| Migration | None |
| New dependencies | None (`node:http`, `node:net` only) |
| Files (hypotheses) | `web/forwarded-for.mjs` (or a sibling module it imports), `web/tests/` for the proxy test, `.github/workflows/ci.yml` (extend the existing forwarded-header check; a CI change is critical), `docs/security/THREAT_MODEL.md` (one line), progress register |

### Failure modes
| Failure | Behaviour |
|---|---|
| Upgrade for any path other than `/api/v1/ws/prices` | 404, socket destroyed |
| API origin down or upgrade stalls | Socket destroyed after a fixed timeout; the Overview keeps polling |
| Either socket errors or closes | Both are closed; no half-open sockets |
| Forged `X-Forwarded-For`, `Forwarded`, `X-Real-IP` | Replaced or dropped; the TCP peer is stamped |

### Implementation increments
1. Tests with a fake upstream (they fail first), then the proxy for the one path.
2. Extend the CI check on the built server to open a WebSocket through it.
3. Threat-model line and progress-register entry.

### Test commands
```sh
pnpm --dir web lint && pnpm --dir web typecheck && pnpm --dir web test
```
Then the existing CI forwarded-header check, run as CI runs it.

## Objective
Make `WS /api/v1/ws/prices` work from the browser through the dashboard's web server, so the Overview gets pushed prices instead of falling back to polling every 5 seconds.

## Correction (8 Dec 2026, from PR #178)
Claude Code verified that Next.js 16.5.1 **does** forward WebSocket upgrades through its `/api/*` rewrite, for every path. The 404 comes from the **API image**, which has no WebSocket library, so uvicorn treats the upgrade as a plain GET. The proxy in this ticket is kept because it narrows what the web server forwards to one path with a header allow-list; making pushed prices work also needs `websockets` in the API image (owner decision, see PR #178).

## Finding (original, partly wrong)
With the compose stack, the browser's WebSocket upgrade to `/api/v1/ws/prices` on the web server gets a 404: Next.js rewrites forward ordinary requests to the API but not WebSocket upgrades. The Overview (S2-10) falls back to polling `GET /api/v1/prices` every 5 seconds. Nothing is wrong or unsafe: it is slower, and S2-07's relay has no browser client in practice.

## Options and recommendation
| Option | Consequence |
|---|---|
| A. Handle `upgrade` for that one path in the web server's existing preload (`web/forwarded-for.mjs` already patches the server's events), piping to `API_ORIGIN` with `node:http` and `node:net` | No new package or tool. Keeps one origin, so the `__Host-` session cookie, the CSP and the API's Origin check stay as they are. **Recommended** |
| B. Let the browser connect straight to the API's port | Different origin: the `__Host-` cookie is not sent, CSP `connect-src` must widen, the API would need to be public. Not acceptable |
| C. Add a reverse proxy container (Caddy, nginx or Traefik) | New tool needing an inventory entry and your approval. Likely wanted anyway for production (S6-02), so decide there |

## Technical requirements (option A)
- Proxy only the upgrade for exactly `/api/v1/ws/prices`; every other upgrade is refused with 404 and the socket destroyed.
- Forward the session cookie and `Origin` unchanged; set `X-Forwarded-For` to the TCP peer as the existing preload does; drop `Forwarded` and `X-Real-IP`.
- The API stays the only authority: session, Origin allow-list and per-session socket limit are checked there (S2-07). The proxy adds no checks of its own and no credentials.
- Close both sockets when either closes or errors; a timeout for a stalled upgrade; no buffering of frames beyond the pipe.
- No logging of cookies, frames or addresses.

## Testing requirements
- Unit test with a local fake upstream: upgrade is piped, the stamped header reaches the upstream, an unknown path gets 404, a forged `X-Forwarded-For` is replaced.
- The existing CI check on the built server (TD-03) extended to open a WebSocket through it.
- Playwright (S2-11) later: prices arrive by push.

## Acceptance criteria
In the compose stack the Overview receives pushed prices; a logged-out socket is refused by the API (4401); a wrong Origin is refused (4403); no new package.

## Risks and rollback
Hand-written upgrade proxying is easy to get subtly wrong (half-open sockets, header smuggling); keep it to one path and test it. Rollback: revert; the Overview keeps polling.
