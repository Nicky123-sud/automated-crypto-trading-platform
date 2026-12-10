# [CO-8] S1-11: M19 testnet order probe

## Ticket control

| Field | Value |
|---|---|
| ID | CO-8 (ADR-010 evidence item 3) |
| Phase / sprint | Phase 1, optional; can move to Sprint 4 |
| State | **NOT AUTHORISED**. It needs a separate, explicit owner message authorising this experiment (O18, constitution section 10) |
| GitHub | Issue #12 |
| Source requirements | FR-20 |
| Runs where | The owner's machine, with the owner's testnet key |

**Authorisation package (10 Dec 2026):** [CO-8a-m19-probe-proposal.md](CO-8a-m19-probe-proposal.md) answers the owner's 11 points: cases, sizes, endpoint and key controls, expected lifecycle, cancellation, cleanup, exposure, failure handling, the no-withdrawal evidence and the exact commands. Nothing runs until the owner authorises named cases.

## Business outcome
Confirms how a resting STOP_LOSS_LIMIT behaves on the testnet before Sprint 4 relies on it.

## What the probe does
`python spikes/m19/stop_orders.py probe`:
1. buys 20 USDT of BTC on the testnet;
2. rests a stop 0.5% below the market and queries it;
3. tries one stop above the market (expected to be refused);
4. cancels the stop;
5. sells back.

Testnet funds are not real, but this is still an order-placing experiment.

## Failure modes
| Failure | Behaviour |
|---|---|
| A step fails midway | The script cancels open orders and sells back. If that fails, the owner cleans up in the testnet UI. Record everything |

## Acceptance criteria
- ADR-010 item 3 records the observed behaviour.
- The ADR's decision is confirmed or amended in a PR, for the owner to approve.

## If not authorised
S1-11 closes with ADR-010 left Provisional, by owner decision. S4-11 then carries this probe.
