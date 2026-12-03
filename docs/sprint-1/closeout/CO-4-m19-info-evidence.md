# [CO-4] S1-11 closeout: M19 `info` evidence (public, read-only)

## Ticket control

| Field | Value |
|---|---|
| ID | CO-4 (ADR-010 evidence item 2) |
| Phase / sprint | Phase 1 / Sprint 1 closeout |
| State | REFINED. It becomes READY when CO-3 is merged |
| GitHub | Issue #12, which stays open: the probe (CO-8) is separate |
| Source requirements | FR-20 (exchange-side stop on every entry) |
| Branch | `docs/12-m19-info-evidence` |
| Runs where | The owner's machine (the testnet host answers 451 to cloud runners). No key needed |
| Owner approvals | The owner merges |

## Business outcome
Records which order types and filters the Binance spot testnet offers for BTC/USDT and ETH/USDT. The Sprint 4 stop design (ADR-010, S4-11) then rests on observed facts rather than on Freqtrade's source alone.

## Scope
**In:**
- `uv run python spikes/m19/stop_orders.py info`, with the key variables unset;
- recording `orderTypes` and the PRICE_FILTER, LOT_SIZE, NOTIONAL/MIN_NOTIONAL and PERCENT_PRICE filters;
- updating ADR-010 evidence item 2;
- a progress-register entry.

**Out:**
- `probe`, which places orders and is CO-8 (not authorised);
- changing ADR-010's decision text or status.

## Prerequisites
CO-3 merged. The protocol allows one ticket at a time.

## Files likely affected (hypothesis)
`docs/adr/ADR-010-testnet-stop-orders.md` (evidence item 2), `docs/progress-register.md`.

## Contracts
`info()` calls the public `exchangeInfo` endpoint on `https://testnet.binance.vision` and prints JSON. It holds no state.

## Security and financial impact
None: a public endpoint, no key and no orders. Unset the key variables first so that no key is in the environment.

## Failure modes
| Failure | Behaviour |
|---|---|
| 451 or network error | Record it as an external failure. Do not work around it from the cloud |
| A filter is missing from the response | Record it as missing. Do not guess values |

## Implementation steps
1. Run `unset BINANCE_TESTNET_API_KEY BINANCE_TESTNET_API_SECRET`.
2. Run the `info` command and save its output to a scratch file. Do not commit the raw output.
3. Copy the order types and the four filters for each pair into ADR-010 item 2, with the date and command. Keep the status "Provisional, partly evidenced".
4. Add a progress-register entry titled "S1-11 M19 info".
5. Run the standard checks and open a draft PR with `Refs #12`.

## Migration and compatibility
None.

## Tests and commands
No new tests. Run the standard commands from EXECUTION_PROTOCOL.md section 3, step 7.

## Acceptance criteria
- ADR-010 item 2 lists the observed values for both pairs, with the date.
- The status and decision text are unchanged.
- CI is green.

## Evidence artefacts
The values in ADR-010 and the CI run link.

## Docs and register updates
ADR-010, the progress register, BACKLOG.md, and the traceability row FR-20.

## Rollback
Revert the documentation commit.

## Definition of done
The general DoD. Issue #12 stays open until CO-8 runs, or the owner decides to close it with ADR-010 left Provisional (O18).
