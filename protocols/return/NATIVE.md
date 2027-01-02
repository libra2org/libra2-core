# Native evidence for a return

**Private laboratory. Network decision: HOLD.**

## Two different facts

- A **native abort** is a transaction the validators executed and rejected. It has a certified version, an abort code and gas.
- A **client refusal** is a decision not to sign. It proves nothing about the charter.

Reports keep them apart. Every attempt in this release was written down with its expected outcome before it was made, in `attempts.ndjson`.

## Codes

`AUTH` 1 · `DATA` 2 · `CAP` 3 · `STATE` 4 · `TIME` 5 · `MONEY` 6 · `GROUP_CAP` 7

| Attempt | Code |
| --- | --- |
| Return under the v0.24.0 charter | AUTH |
| Order under a grant that predates the customer's or the supplier's return | AUTH |
| Return signed by a stranger, a worker, an office or a former controller | AUTH |
| Second first admission (`join`) of a retired principal | AUTH |
| Return with no consent, one consent, or twice | STATE |
| Order after the supplier's offer expired | AUTH |
| Order after the grant expired | TIME |
| Order above the lifetime remainder after a return | CAP |
| Second of two orders competing for the common mandate | GROUP_CAP |

## The interval proof

`agent-wallet stranger-span <dir> <pin> <waypoint> <publisher> <from> <to> <file>` fetches and verifies every version after `from` up to `to`, at most 4,096 per call. `span-replay` checks the saved file offline.

For each version it verifies the certificate against the seated committee, the inclusion of the transaction info, the transaction hash and the hash of the complete write set. It then reports every version that wrote the Market. The output says `complete` only if there is none.

A gateway that leaves the newest charter transaction out of its listing makes the v0.24.0 discovery accept a genuine but old Market. The interval proof finds the omitted version.

## Order of evidence

1. Boundary and interval. 2. Two calculators agree. 3. Signature by the principal's own signer. 4. Authenticated outcome. 5. New boundary and interval. A client that is killed between any two of these starts again at 1.

## Books

For each deployment: liquid balances + vault + bonds + reserve + protected amount + gas = genesis supply. The vault equals credits + escrow + open coverage + undrawn awards. Every `rejoin` is compared with the state immediately before it.
