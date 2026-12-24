# [S4-04] Pre-trade checks: sizing, exposure caps, stop validation

| Field | Value |
|---|---|
| ID | S4-04 |
| Phase | 4: Risk and execution |
| State | Part A **DONE** (PR #237, `1eddd46`). Part B: **cap values approved** by the owner, 24 Dec 2026 (A68): 30% per pair, 60% total, Binance Spot Testnet only. Not READY yet: Claude Web refines Part B to the full ticket standard first |
| GitHub | #62 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk` |
| Depends on | S4-03 |
| Requirements | FR-21 (0.5%, A3), FR-24, NEW-6 |

## Objective
Replace the refuse-all pipeline with real pre-trade checks: stop validation, position sizing at 0.5% of equity, exposure caps and exchange minimums.

## Business justification
This is the core of "every order independently approved".

## Technical requirements
Pipeline order (each step can only refuse):
1. Halt check: any halt means refuse.
2. Permission gate (S4-06; stubbed to "pass" in this issue only behind a test flag that is impossible in production config, and asserted by a test).
3. Stop validation: present, below entry for a long, distance within [min, max] as a percentage of price.
4. Sizing via `tradecore.sizing` with `risk_per_trade` from `config/risk.toml` (ceiling 0.005).
5. Exposure caps: per-pair and total open notional as a fraction of equity. Values live in `config/risk.toml` as new keys **below** limits the owner approves. Adding the keys requires extending `tradecore.config` with ceilings, through an ADR and owner approval before merge.
6. Exchange filters (tick, step, minimum notional).
7. Deterministic `client_order_id` (S4-10 scheme).

## Implementation scope
**In:** checks 1, 3, 4, 5, 6 and 7, plus the ADR for the exposure-cap keys.
**Out:** the gate itself (S4-06).

## Files or components
`risk/src/riskengine/checks/*.py`, `config/risk.toml` (new keys, owner-approved), `libs/tradecore/src/tradecore/config.py`, `docs/adr/ADR-0xx-exposure-caps.md`, tests.

## Dependencies
S4-03; owner approval of the exposure-cap values.

## Security considerations
Raising risk through config is impossible: ceilings are enforced in code, and changing them needs an ADR plus owner approval. The production config cannot enable the test flag (asserted by a test).

## Testing requirements
- Property tests: approved risk ≤ 0.5% × equity, including fees; exposure ≤ cap after approval.
- Boundary tests at each cap ±1 unit.
- Refusal reasons are exact strings.
- Coverage ≥ 95% on checks.

## Acceptance criteria
- Every refusal path is tested.
- The property tests pass at 10,000 examples.
- The approved limits are unchanged.

## Definition of done
Global definition of done; owner approval of the cap values is recorded.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`, decision register (cap values).

## Pull request expectations
Branch `feat/<issue>-pre-trade-checks`; security-critical; **must not merge without the owner's approval of the cap values**.

## Risks and rollback
Caps that are too tight mean no trades, which is the safe failure. Rollback: revert.

## Batch 10 refinement: Part A and Part B (Claude Web, 10 Dec 2026; filed in step 0)
This refinement changes no risk limit, gate or scope decision. It keeps or tightens fail-closed behaviour: with no owner-approved cap values, every entry is refused.

### Ticket control
| Item | Value |
|---|---|
| State | Part A: READY in batch 10 (Track A1), once step 0 is opened, #225 has merged and Track A has fewer than 2 critical PRs open. Part B: values approved (A68); see the notes at the end |
| GitHub | #62 ("Refs #62" from Part A; #62 closes with Part B) |
| Branch | Part A: `feat/62-pre-trade-checks-a` |
| Requirements | FR-21 (0.5%, A3), FR-24, NEW-6 |
| Prerequisites | S4-03 (DONE), S4-05 (DONE), TD-18 to TD-20 (#225, merged). Part B: the owner's exposure-cap ADR and values |

**Business outcome.** The risk service runs the real pre-trade checks in their fixed order, so the only thing still missing before an entry can be approved is the owner's cap values, and until those exist nothing is approved.

**Part A scope.**
1. Checks 1, 3, 4, 6 and 7 of the pipeline above: halt; stop validation (present, below entry for a long, distance within the configured minimum and maximum); sizing at `risk_per_trade` (ceiling 0.005) through `tradecore.sizing`, fees included; exchange filters (tick, step, minimum notional); the deterministic client id (S4-10 scheme).
2. The exposure-cap **check code** (check 5), taking caps as a typed, `Decimal`-only input. **With no owner-approved cap values configured, it refuses every entry with the exact reason `exposure_caps_not_configured`.**
3. No keys in `config/risk.toml`, no ceilings in `tradecore.config`, no cap values anywhere in the repository.
4. The permission-gate stub (check 2) stays behind a test flag the production config cannot enable (tested).
5. The `not_implemented` refusal in `pipeline.py` is replaced only by these checks, so the service still refuses every entry.

**Out of scope (Part A).** Cap values, the cap ADR, the permission gate (S4-06).

**Part B scope (BLOCKED, owner).** The exposure-cap ADR and values, the `config/risk.toml` keys and `tradecore.config` ceilings; #62 closes with Part B.

**Files likely affected (hypotheses).** `risk/src/riskengine/checks/*.py`, `risk/src/riskengine/pipeline.py`, `risk/tests/`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`.

**API and data contracts.** The decision response is unchanged in shape; refusal reasons are exact strings, documented in RISK_ENGINE_ARCHITECTURE. No migration expected (if one is needed: the next free number after checking main and every open PR; 0017 is #219's).

**Security and financial impact.** Critical: risk-engine logic. Every step can only refuse. Sizing can never exceed 0.5% of equity including fees.

**Failure modes.** Equity unknown, floor or daily-loss state refusing (S4-03, S4-05), caps not configured, stop missing or out of range, filters unknown: refuse with the exact reason. Exits are not checked by this pipeline and stay possible.

**Implementation steps.** One check per module, each a pure function on `Decimal` inputs; the pipeline wiring; tests; docs.

**Tests.** Every refusal path; property tests at 10,000 examples: approved risk ≤ 0.005 × equity including fees; no approval when equity is unknown, when the floor or daily-loss state refuses, or when caps are not configured. Boundaries: stop distance min and max ±1 tick; minimum notional ±1 step. The production config cannot enable the gate stub.

**Test commands.** `uv run --locked pytest risk/tests --cov=risk/src --cov-branch` (with the database, as in CI); the no-float check over `risk/src`.

**Acceptance criteria (Part A).** Every refusal path tested; property tests pass at 10,000 examples; the service still refuses every entry (`exposure_caps_not_configured`); approved limits unchanged; coverage ≥ 95% on checks and ≥ 80% on the risk service; CI green.

**Evidence.** CI run link; the property-test example counts; the refusal-string table.

**Documentation.** RISK_ENGINE_ARCHITECTURE (pipeline and refusal strings); the progress register.

**Rollback.** Revert; the service returns to refusing every entry with `not_implemented`.

**Owner approvals.** Part A: the owner's "merge N" (critical). Part B: the cap ADR and values before starting.

**Definition of done.** The general DoD; for #62, Part B too.

## Part B notes (Claude Web, 24 Dec 2026, from decision A68)
- **Values:** `per_pair` 0.30 and `total` 0.60 of equity, for Binance Spot Testnet only. A3, A4 and A5 (0.5%, 10%, 2%) are unchanged and keep applying to every entry.
- **Environment:** the caps load only when the environment is verified as Binance Spot Testnet. In any other environment, dry-run included, they are not configured and every entry is refused. Dry-run or live caps need a separate owner decision. *(Dry-run: decided later the same day, A72; see the refinement below.)*
- **Ceilings:** 0.30 and 0.60 are also ceilings in `tradecore.config`. Configuration may lower them, never raise them.
- **Interaction to test and document:** at 0.5% risk, a position is about 0.5% divided by the stop distance, before fees. A stop closer than about 1.67% of the entry price therefore needs more than 30% of equity. Part A's check **refuses** such an entry; it does not shrink it. Refinement keeps that behaviour unless the owner approves sizing down to the cap.
- **Order runs:** none is authorised by A68.

## Part B refinement (Claude Web, 24 Dec 2026, from the owner's decision A72)
| Item | Value |
|---|---|
| State | READY (Claude Web, 24 Dec 2026) on the owner's instruction "Proceed with the implementation through pull requests" |
| Branch | `feat/62-exposure-caps` |

**Scope.** ADR-016; ceilings 0.30 and 0.60 in `tradecore.config`; both keys in `config/risk.toml`; `riskengine.limits` gives the caps to `simulated` and `testnet` accounts only; `compose` mounts the limits into the risk service. The check keeps refusing an entry above a cap; it does not shrink it.

**Out of scope.** Where exposure comes from (S4-20 #325, S4-21 #326); stop-distance bounds and the gate thresholds (#64), which have no approved values; any order run.

**Acceptance criteria.** A configuration above a ceiling is refused; each cap at its exact boundary; each of the five limits refuses on its own with the others satisfied; no approval above any limit in 10,000 generated cases; a missing or invalid file, or an account that is neither simulated nor testnet, refuses; the service still refuses at the gate.
