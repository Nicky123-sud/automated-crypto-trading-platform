> **Status: REFINED (8 Dec 2026).** Phase 2 approved (A26). Found in the review of PR #120 (S2-03); widened in the review of PR #160 (S2-09), because the dashboard's Next.js server now sits in front of the API. The repository file is the master.

# [TD-03] Trusted-proxy client IP and a per-email rate limit for `/api/v1/auth`

| Field | Value |
|---|---|
| ID | TD-03 |
| Phase | 2: Backend and owner dashboard (technical debt from the S2-03 review) |
| State | REFINED (8 Dec 2026). READY only when the owner names it in the Claude Code prompt or Claude Web marks it |
| GitHub | #127 |
| Labels | `priority:medium`, `type:security`, `area:backend` |
| Severity | MEDIUM |
| Depends on | S2-03 (merged, `f6b8ec2`); S2-09 (#43, PR #160) for the web hop. Stack on PR #160 while it is unmerged (A38) |
| Blocks | S2-10 (#44) sign-in through the dashboard by anyone but the owner on their own machine; S2-13 (#110) invitations; S6-02 (#84) and any deployment behind a reverse proxy, load balancer or CDN |
| Requirements | FR-01, NFR-03 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `8852eaf` plus PR #160 (`6483fd0`).

| Item | Value |
|---|---|
| Branch | `fix/127-trusted-proxy-rate-limit` |
| Owner approvals | Before starting: none. Before merging: **critical** (authentication, A34): the owner's "merge N" |
| Migration | `0007_login_devices.py` (owner decision of 8 Dec 2026: device cookies and `login_attempts.device_hash`) |
| New dependencies | None (uvicorn's `--forwarded-allow-ips` or a small middleware in `tradeapi`) |
| Files (hypotheses, checked against PR #160) | `api/src/tradeapi/auth/routes.py` (`AuthService.ip_hash`), `api/src/tradeapi/auth/ratelimit.py`, `api/src/tradeapi/settings.py` (`TRUSTED_PROXIES`), new `api/src/tradeapi/client_ip.py`, `api/Dockerfile` (CMD), `infra/compose/compose.yaml` (`api` and `web` services), `api/tests/auth/`, `docs/security/SECURITY_CONTROLS.md`, `docs/security/THREAT_MODEL.md`, `docs/development/DEVELOPMENT_SETUP.md`, `docs/operations/RUNBOOK.md` if present |
| Facts from the code | PR #160 rewrites `/api/:path*` from the Next.js server to `http://api:8000` (`web/next.config.ts`). Every browser request therefore reaches the API with the `web` container as its socket peer, so today all dashboard users share one 20-per-minute auth bucket. The API container runs `uvicorn --host 0.0.0.0` with uvicorn's default forwarded-header trust (127.0.0.1 only) |

### Decisions (refinement)
1. **The web hop is a trusted proxy.** Compose gives the internal network a fixed subnet, and `TRUSTED_PROXIES` in compose names only that subnet. Outside compose it stays empty (today's behaviour).
2. ~~**Per-email limit value:** 10 `POST /auth/login` requests per 15 minutes per email HMAC, counted on every attempt.~~ **Superseded by the owner on 8 Dec 2026, 09:37 UTC (see below):** the hard per-email limit and the S2-03 email lockout let anyone lock a known person out; both are removed.
3. **What Next.js forwards must be verified, not assumed.** A test against the built `web` image (or the `stack` job) records the headers the rewrite sends (`X-Forwarded-For` appended, not replaced). If the header is not forwarded, the ticket adds it in the proxy and says so in the PR.
4. Client IP resolution as in requirement 2: the right-most `X-Forwarded-For` address that is not a trusted proxy. A browser-supplied `X-Forwarded-For` passes through Next.js, so only the right-most untrusted entry counts.

### Owner decision, 8 Dec 2026, 09:37 UTC: no unauthenticated account lockout (binding)
Changes S2-03's merged lockout rule as well as this ticket's per-email limit.
- Remove the hard per-email limit and the account-wide lockout that failed attempts alone can trigger.
- Throttle per (email HMAC, client-address HMAC) pair: after 5 failures in 15 min, progressive delay (`Retry-After`, doubling, capped at 1 h) for that pair only.
- Keep the per-address limit (20 per minute) and add a per-address failure budget across emails (20 failures in 15 min, same progression).
- Distributed guessing on one email: a per-email failure count adds a short progressive delay (capped at 60 s) only for clients without a valid device cookie.
- Device cookie: set after a full login (password and TOTP), `__Host-`, HttpOnly, Secure, SameSite=Strict, opaque random value stored only as an HMAC with the user id and a 30-day expiry, revoked with the user's sessions.
- TOTP stays required; a failed code is a pair failure. Responses identical for unknown and known emails. `auth.login.throttled` audit event and a log line with hashes only.
- Implemented in `api/src/tradeapi/auth/throttle.py`, `devices.py`, migration 0007; tests `test_throttle_rules.py`, `test_no_lockout.py`, `db/tests/test_login_devices.py`.

### Failure modes
| Failure | Behaviour |
|---|---|
| `TRUSTED_PROXIES` invalid (not CIDR) | API refuses to start (settings validation) |
| Forwarded header missing or malformed from a trusted peer | Fall back to the peer address (the shared bucket), logged once per request without the raw value |
| Redis down | Both limits fail closed (503), as today |

### Implementation increments
1. `client_ip` function and its unit tests; settings validation.
2. Wire it into `ip_hash` and the rate limiter; per-email window; API tests.
3. Compose subnet and `TRUSTED_PROXIES`; forwarded-header evidence through the `web` image; docs.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q api/tests
docker compose -f infra/compose/compose.yaml --profile web up -d --build web   # owner's machine: two browsers, separate buckets
python .github/scripts/governance_check.py
```

### Evidence artefacts
CI run link; test names; the recorded forwarded headers from the web hop; the owner's two-browser check in the progress register (or NOT VERIFIED with the reason).

**Recorded 8 Dec 2026 (Claude Code, local build of `web`, Next.js 16.5.1; `next start` and the standalone `server.js` behave the same).** A request sent with `X-Forwarded-For: 203.0.113.9`, `Forwarded: for=198.51.100.7` and `X-Real-IP: 192.0.2.44` reached the upstream as:
- Next.js as shipped: `x-forwarded-for: 203.0.113.9`, `forwarded: for=198.51.100.7`, `x-real-ip: 192.0.2.44`, plus `x-forwarded-host`. With no client header, no `X-Forwarded-For` is sent at all. **The rewrite neither adds nor appends the client address; it passes the browser's values through.**
- With `web/forwarded-for-preload.mjs`: `x-forwarded-for: 127.0.0.1` (the real peer), no `forwarded`, no `x-real-ip`.

So decision 3 applies: the proxy now sets the header itself (overwrite, not append), and CI re-checks the built server on every run (`web/scripts/check-forwarded-headers.mjs`).

### Rollback
Revert the PR; with `TRUSTED_PROXIES` empty the old behaviour returns.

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
