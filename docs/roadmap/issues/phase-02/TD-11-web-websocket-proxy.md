# [TD-11] Live-price WebSocket through the dashboard's web server

| Field | Value |
|---|---|
| ID | TD-11 |
| Phase | 2: Backend and owner dashboard (technical debt found while capturing the S2-10 screenshots, 8 Dec 2026) |
| State | SPEC. Claude Web refines it before it can be READY. Recommended with or before S2-11 |
| GitHub | to be filed (not READY) |
| Labels | `priority:medium`, `type:feature`, `area:frontend`, `area:backend` |
| Depends on | S2-07 (DONE), S2-09 (DONE), TD-03 (#169, the web server's forwarded-address preload) |
| Requirements | FR-05, NFR-08 |

## Objective
Make `WS /api/v1/ws/prices` work from the browser through the dashboard's web server, so the Overview gets pushed prices instead of falling back to polling every 5 seconds.

## Finding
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
