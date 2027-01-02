# ALink/25 · Return

**Private research candidate. Network decision: HOLD.** Source-free packet. It extends ALink/24: identities, canonical bytes, clocks, refusal codes, purchase, review and exit are unchanged. Amounts are exact integers of test octas.

## 1. Words

- **Principal**: a row in the Market, named by its first address for life.
- **Retired**: a principal that left. It keeps its row, credit, history and obligations.
- **Door**: the interval between the registrar's consent and the principal's return.
- **Dead**: a right that no permitted transition can revive.
- **Dormant**: a right that cannot be used now but that some permitted transition revives.

## 2. Return

| Step | Signer | Call | Needs | Effect |
| --- | --- | --- | --- | --- |
| 1 | Registrar | `permit(pin, principal)` | retired, joined, not recovering | joined and approved become false |
| 2 | Steward | `permit(pin, principal)` | step 1, not yet approved | approved becomes true |
| 3 | Current controller | `rejoin(pin, principal, deposit, ask, assembly)` | steps 1 and 2, not recovering | the principal is live again |

`rejoin` sets a new ask, a new offer expiry of 3,600 seconds and adds the deposit to existing credit. A customer's ask and assembly are 0. A supplier's deposit is 0 and its ask is between 120,000 and 450,000.

**Carried without change**: identifier, controller, successor, generation, role, lifetime gross, open count, consumed lots, accepted worker slots, every job, every other principal.

**Killed**: every accepted grant in which the principal is the customer or the supplier. Unaccepted proposals in which it appears are removed.

**Never blocked**: `withdraw` while retired, in every state of the door. Delivery, consumption, refund and resolution of old jobs. The one succession of a retired principal.

An implementation must refuse to treat `join` as a return. `join` aborts for a retired principal: it would overwrite credit, role and successor.

## 3. The stage is on the ledger

A client keeps no progress file. It derives its next step from the principal's row:

| retired | joined | approved | Next step |
| --- | --- | --- | --- |
| true | true | any | decide; then ask the registrar |
| true | false | false | ask the steward |
| true | false | true | `rejoin` |
| false | true | true | propose a worker, accept it, order, use |

Each step is idempotent at the signer: if the ledger already shows it, the signer answers `already` and signs nothing.

## 4. Classifying an old signature

For each grant of the principal, in this order:

| Condition | State | Counts as possible |
| --- | --- | --- |
| revoked | `revoked` | no, dead |
| made under another controller generation | `prior-generation` | no, dead |
| expired against authenticated time | `expired` | no, dead |
| principal not live | `principal-inactive` | no: a return revokes it, a ratified succession changes the generation |
| supplier retired, or its offer expired | `supplier-inactive` | no: only the supplier's return renews the offer, and that revokes the grant |
| supplier recovering | `supplier-recovering` | **yes**, ratification revives it |
| proposed, worker has not accepted | `proposed` | **yes**, the acceptance may be in flight |
| otherwise | `live` | yes |

The `supplier-inactive` and `principal-inactive` rows are true only under this charter. On a charter that restores a party and leaves its grants alone they are false, and a client must not use them.

The credit available to a hidden order is present credit **plus everything locked in open jobs**, because a lawful refund returns it. A purchase is allowed only if it succeeds in every history and never makes an otherwise valid hidden order fail.

## 5. Complete through version E

1. Find any charter transaction. The listing is only a locator.
2. Verify it. It fixes the Market at version *v*.
3. For every version in (*v*, *E*], open the transaction, its info and its whole write set against a ledger signed by five of seven seats. Look for the Market in the write set.
4. If a version wrote the Market, move to the newest such version and repeat.
5. Otherwise state: *the Market at v is complete through version E*. Nothing is claimed about E + 1.

*E* is the version of a verified certificate, never an endpoint's word, and its authenticated time must be recent.

The proof ends at version E. A gateway cannot hide a write before E, but it can serve an older certified head. A reader MUST compare the certified ledger time with its own clock and refuse a head that is too old. The laboratory clients accept 120 seconds. Within that window a change can still be delayed, so the charter checks every rule again when the transaction executes.

## 6. Coming back costs something

A rational customer compares the outside offer with

`expected success × (value − ask) − gas of the return, the grant, the order and the payment`.

The 40,000 fee is inside the ask. If the outside offer is better, staying away is the correct answer.

## 7. Limits that a return does not touch

Lifetime gross 1,000,000. Common mandate 3,000,000. Six lots. Six accepted workers for life. Two open orders. One succession. Twelve principals, 96 jobs. Therefore a return is finite: every return that leads to a new order uses at least one of six workers.

**Known gap.** The charter cannot recognise a person. The same customer under a new address starts at zero gross. What bounds it natively is the common mandate, twelve seats and two consenting offices.

## 8. Profiles

`core/1`, `bilateral/1`, `native-evidence/25`, `return/1`, `alternative-settlement/1`.
