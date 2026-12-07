> **Status: SPEC.** Phase 2 approved (A26). Found in the review of PR #120 (S2-03). Must be DONE before any deployment behind a proxy or load balancer (S6-02). The repository file is the master.

# [TD-03] Trusted-proxy client IP and a per-email rate limit for `/api/v1/auth`

| Field | Value |
|---|---|
| ID | TD-03 |
| Phase | 2: Backend and owner dashboard (technical debt from the S2-03 review) |
| State | SPEC: Phase 2 is approved (A26). Must be DONE before S6-02 or any other deployment behind a proxy |
| GitHub | #127 |
| Labels | `priority:medium`, `type:security`, `area:backend` |
| Severity | MEDIUM |
| Depends on | S2-03 (merged, `f6b8ec2`) |
| Blocks | S6-02 (#84) and any deployment behind a reverse proxy, load balancer or CDN |
| Requirements | FR-01, NFR-03 |

## Objective
Make the auth rate limit count each real client, and add a per-email limit, so that one client cannot use up the shared limit or be hidden behind a proxy.

## Background (S2-03 as merged)
- `AuthService.ip_hash` (`api/src/tradeapi/auth/routes.py`) hashes `request.client.host`, the socket peer.
- The rate limit (`auth/ratelimit.py`) allows 20 requests per minute per hashed peer on every `/api/v1/auth` route (Redis fixed window, fail closed). Lockout (`auth/lockout.py`) is per email: 5 failures in 15 minutes.
- The API runs `uvicorn ... --host 0.0.0.0` (`api/Dockerfile`). uvicorn's proxy-header handling trusts `X-Forwarded-For` only from `127.0.0.1` by default, so inside the container every request appears to come from the container network gateway.

## Why it matters
- **Behind a reverse proxy or load balancer,** every request has the proxy's address as its peer. The per-IP limit then becomes a single shared limit: one client sending 20 requests a minute blocks every user's login, and per-client limiting disappears.
- **If forwarded headers are trusted carelessly,** for example from any peer, a client can set `X-Forwarded-For` to a new value on each request and dodge the limit entirely.
- **Lockout only engages after failures.** There is no request-rate limit per email, so a distributed attacker can spread password guesses across many IPs at up to 5 per 15 minutes per email, and keep the owner locked out (a known limitation in S2-03).

## Technical requirements
1. **Trusted proxies only.** A new setting `TRUSTED_PROXIES` (a list of CIDRs, empty by default) sets uvicorn's `--forwarded-allow-ips` (or the equivalent middleware). With it empty, forwarded headers are never trusted and the socket peer is the client, which is today's behaviour.
2. **Client IP resolution.** When the peer is a trusted proxy, the client IP is the right-most `X-Forwarded-For` address that is not itself a trusted proxy. A header from an untrusted peer is ignored. Malformed or missing values fall back to the peer. All of this lives in one function with unit tests.
3. **Per-email limit.** Add a second Redis fixed window keyed by the email HMAC on `POST /auth/login`, with a proposed 10 requests per 15 minutes; the value is set in refinement. It counts every attempt, not only failures. It fails closed like the IP limit.
4. **No raw values.** Keys use the existing HMACs (`email_hash`, `ip_hash`). Raw IPs and emails are never logged.
5. **Documentation:** SECURITY_CONTROLS (rate limit row), DEVELOPMENT_SETUP and RUNBOOK (setting `TRUSTED_PROXIES` at deployment), and the threat model (spoofing entry).

## Tests
- Client IP resolution: no proxy configured (header ignored); a trusted proxy with one or several hops; an untrusted peer sending a forged header (ignored); malformed header; IPv6.
- The rate limit counts per resolved client: two clients behind one trusted proxy have separate windows, and a forged header from an untrusted peer does not create a new window.
- Per-email limit: the 11th login request for one email within the window gets 429, even when spread across different IPs; other emails are unaffected; Redis down gives 503 (fail closed).
- Captured-log test: no raw IP or email appears.

## Acceptance criteria
- With `TRUSTED_PROXIES` empty, behaviour is unchanged and every existing auth test passes.
- Every test above passes, and `tradeapi` coverage stays at 90% or higher.
- The per-email limit and the proxy trust are documented, including the deployment step.

## Definition of done
Global definition of done ([DEFINITION_OF_DONE.md](../../../quality/DEFINITION_OF_DONE.md)).

## Pull request expectations
Branch `fix/127-trusted-proxy-rate-limit`. Detailed review (security). Under A34 this is an authentication change, so it is **critical: the owner merges**.

## Risks and rollback
- A wrong `TRUSTED_PROXIES` value either trusts spoofed headers (too wide) or keeps the shared-limit problem (too narrow). The deployment runbook states the exact value.
- Rollback: revert the PR. There is no schema change.
