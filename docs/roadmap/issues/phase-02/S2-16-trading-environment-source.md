# [S2-16] Authoritative trading environment and mode, verified server-side

| Field | Value |
|---|---|
| ID | S2-16 (S2-16a API read, S2-16b risk-service refusal) |
| Phase | 2: Backend and owner dashboard (backend track, A59). Prerequisite of the AfrikaFX environment indicator (S2-15d) |
| State | **SPEC, for owner review.** Not READY. Claude Web refines it against the code and marks it READY |
| GitHub | Not published yet. Publish with `.github/scripts/publish_phase_issues.sh 2` after this spec merges |
| Labels | `priority:high`, `type:feature`, `area:backend` |
| Depends on | S2-08 (read endpoints, DONE), S4-02 and S4-07a (risk pipeline and halt check, DONE) for S2-16b |
| Requirements | Owner decision on S2-15 C5, refined 10 Dec 2026, 18:47 UTC: ENVIRONMENT UNVERIFIED blocks all new exposure-increasing actions and must not block safe risk-reducing actions (quoted in requirement 4). Original decision, 14:50 UTC: "The backend must be the authoritative source for the environment and operating mode … An unknown, inconsistent or unverified environment must display `ENVIRONMENT UNVERIFIED` and fail closed for trading actions … Verify the configured exchange endpoint and environment identity server-side. Do not introduce production trading capability or production credentials." A40, A46, ADR-012 |

## Objective
Give the platform one server-side answer to "which environment is this?" (development, Binance Spot Testnet or paper trading), verified against the actual configuration, served read-only to the dashboard, and used by the backend to refuse exposure-increasing actions (never safe risk-reducing ones) when the answer is unknown or inconsistent.

## Business justification
Users must never mistake testnet or paper activity for live trading, and the system must not trade when it cannot prove where it is connected. Today the API serves no such field (`settings.env` is the deployment hardening level `local`/`test`/`production` and says nothing about trading).

## Technical requirements
1. **Declared mode:** a new setting `TRADING_MODE`, one of `development`, `testnet`, `paper`. No other value is accepted; `live`, `production` or anything else makes the environment `unverified` (the setting never enables a live mode). Unset means `unverified`.
2. **Server-side verification** (one pure function, unit-tested, used by the API and the risk service):
   - `testnet`: every configured exchange base URL has its host on the testnet allowlist `{"testnet.binance.vision"}` (the rule of `api/src/tradeapi/keys/check.py`); no production host (`api.binance.com`, `api1..4.binance.com`, futures or margin hosts) appears in any exchange setting.
   - `paper`: the engine configuration passes `engine/guard/validate_config.py` (`dry_run` exactly true) and no exchange order endpoint is configured; values are labelled `simulated` (A40).
   - `development`: `settings.env` is `local` or `test`, and the `paper` or `testnet` checks above hold for whatever is configured.
   - Any check failing or unreadable gives `unverified` with machine-readable reasons. Inconsistent combinations (for example `TRADING_MODE=testnet` with `settings.env=production` and no testnet URL) are `unverified`.
   - The function never contacts the exchange and never reads key material.
3. **Read endpoint (S2-16a):** `GET /api/v1/environment`, any signed-in user, no step-up: `{"mode": "development" | "testnet" | "paper" | "unverified", "verified": bool, "exchange": "Binance Spot Testnet" | null, "checked_at": "<UTC ISO-8601>", "reasons": [str]}`. No URL, host, key or account data in the answer. Errors answer `unverified`, never a guessed mode. OpenAPI and `web/src/api/schema.ts` regenerated.
4. **Fail closed for exposure, never for risk reduction (S2-16b; owner, 18:47 UTC).** While the environment is `unverified` the backend:
   - **refuses** every exposure-increasing action: new entries and order placement, any action that increases existing exposure, and strategy actions that start additional risk (reason `environment_unverified`);
   - **allows** safe risk-reducing actions: closing or reducing existing positions, cancelling unwanted or stale **entry** orders where safe, emergency risk-reduction actions, and protective actions needed to manage existing positions;
   - **never cancels a confirmed protective stop automatically**, and treats no cancellation as safe without first reading the order's current state and its effect on existing protection (a cancel that would leave a position without its exchange-side stop is refused or escalated, never assumed safe);
   - **audits** every refused and allowed action with the environment state and reasons.
   The check runs after the halt check, at service start and on every decision (cached for at most 60 s). The backend enforces it; no frontend path can bypass it. In this ticket the risk pipeline refuses exposure-increasing requests (the only order requests it decides today). The cancel and reduce rules above are carried as acceptance criteria into the order-path tickets that implement those actions (S4-08, S4-10, S4-11, S4-15, S6-05) and must be added to their specs when they are refined.
5. **Startup:** both services log one line with the verified mode and reasons (no URLs or secrets); an `unverified` start is logged as a warning, not a crash, so the halt and exits keep working.

## Implementation scope
**In:** the setting, the verification function, the read endpoint, the risk-pipeline refusal, tests, docs.
**Out:** any live or production mode, production credentials or hosts, changes to risk limits or halt semantics, the frontend indicator (S2-15d), environment switching from the UI.

## Files or components (hypotheses until refined)
`api/src/tradeapi/settings.py`, new `api/src/tradeapi/environment.py` (or a shared module in `libs/tradecore` if the risk service may depend on it; S4-03 kept the risk service free of the library, so refinement decides), `api/src/tradeapi/app.py` (router), `api/openapi.json`, `risk/src/riskengine/pipeline.py`, `risk/src/riskengine/contracts.py` (new reason), `infra/compose/` environment files (`TRADING_MODE`), tests in `api/tests/` and `risk/tests/`, `docs/architecture/` and `docs/operations/` pages.

## Dependencies
S2-08, S4-02, S4-07a (DONE). Blocks the environment indicator in S2-15d.

## Security considerations
The endpoint reveals only the mode and reasons, not hosts or keys. The verification can only narrow (anything unknown is `unverified`); no input can produce a live mode. The risk refusal can only add a refusal, never approve. S2-16b changes risk-engine logic: **critical**, owner's individual "merge N". S2-16a is a new read endpoint: non-critical unless the reviewer finds it touches auth or RBAC rules beyond the existing "signed-in" dependency.

## Testing requirements
- Unit (verification function): every valid mode with a consistent configuration verifies; each failing check gives `unverified` with its reason; `live`, `production`, empty and unknown values give `unverified`; a production host in any exchange setting gives `unverified` whatever the mode; a property test that no generated input yields a mode outside the three allowed values without `verified=true` being backed by all checks.
- API: signed-in users get the shape above; signed-out callers get 401; no host, URL or key in any response (asserted); a raising check answers `unverified`.
- Risk: `unverified` refuses an entry and an exposure increase with `environment_unverified`; a close or reduce request is not refused by this check; every decision under `unverified` writes an audit record; the order of checks (halt first) is unchanged; coverage stays ≥ 80% (target 95%).
- Contract tests that pin the classification table (exposure-increasing vs risk-reducing) so later order-path tickets reuse it, including: cancelling a resting entry order = risk-reducing; cancelling a confirmed protective stop = not automatic and not assumed safe.
- No network in CI.

## Acceptance criteria
1. `GET /api/v1/environment` returns the verified mode or `unverified`, never a guess, with no host, URL or key data.
2. Only `development`, `testnet` and `paper` can verify; every other input is `unverified`.
3. A production exchange host anywhere in the configuration makes the environment `unverified`.
4. With `unverified`, the risk service refuses every exposure-increasing request with `environment_unverified`, never refuses a close or reduce, and audits every decision.
4a. No code path cancels a confirmed protective stop because the environment is unverified (test).
4b. The cancel and reduce rules are added to the specs of S4-08, S4-10, S4-11, S4-15 and S6-05 (docs check at refinement).
5. All checks green; coverage thresholds met; docs updated.

## Definition of done
Global definition in docs/quality/DEFINITION_OF_DONE.md, plus the owner's merge of S2-16b as a critical change.

## Documentation updates
`docs/architecture/` (environment identity), the risk-engine architecture page (new refusal reason), `docs/operations/` (setting `TRADING_MODE`), `docs/progress-register.md`.

## Pull request expectations
Two PRs: S2-16a (`feat/<issue>-environment-read`), then S2-16b (`feat/<issue>-environment-refusal`, critical). Draft PRs with every template section filled.

## Risks and rollback
Risk: a misconfigured deployment shows `unverified` and refuses entries; intended (fail closed), and the reasons tell the operator what to fix. Risk: an over-broad rule blocks a needed exit or cancels protection; mitigated by the classification table, the no-auto-cancel rule and its tests. Risk: two services compute different answers; mitigated by one shared function and a test that both use it. Rollback: revert S2-16b first (entries no longer refused on this check), then S2-16a.
