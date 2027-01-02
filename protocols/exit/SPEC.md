# ALink/24 · The forgotten order

**Private research candidate. Network decision: HOLD.** This packet is source-free. It defines what an ALink/24 client must discover, compute, refuse and sign so that a principal can leave one application, one provider or one settlement service without losing an obligation it already accepted, and without being able to double-spend a right it already consumed. Chain 4, private test octas only. No real assets, no public network.

## 1. Scope and profiles

| Profile | Meaning | Normative parts |
| --- | --- | --- |
| `core/1` | Identities, canonical bytes, clocks, refusal codes, exit rules | §2, §3, §8, §9 |
| `bilateral/1` | Signed offer, acceptance and delivery frames between two peers with no native escrow (unchanged from ALink/23) | ALink/23 packet, unchanged |
| `native-evidence/24` | Authenticated Market boundary, absence semantics, safe-action calculus, the exit charter | §4, §5, §6, §7 |
| `alternative-settlement/1` | An independently originated job placed with another settlement service after a lawful exit | §9 |

A peer discovers supported profiles, limits, fees, the clock source, proof access, admission, exit procedure and refusal codes from `registry.json` and from an authenticated introduction (a deployment pin, a waypoint and a publisher address). Nothing else is preconfigured: no named buyer, provider, validator endpoint or preselected winner.

## 2. Identities and canonical bytes

- An address is 32 bytes, written as 64 lowercase hex digits. The deployment pin, the waypoint, job identifiers and keeper identifiers are 32-byte words in the same form. `0` repeated 64 times is the null address.
- Every amount is an exact non-negative integer of test octas below 2^64. No floats, no strings for numbers, no rounding except `floor(price / 8)` for bonds where the charter says so.
- Canonical JSON is UTF-8, keys sorted, no whitespace, integers unquoted. Two calculators must produce byte-identical canonical JSON for the same question (§6).
- The native transaction bytes for every signed operation are the BCS encoding of a chain-4 entry function call on `institution::lot` with the arguments in §7 order. Preview and execution use the same bytes.

## 3. Clocks

The only clock a client may trust is the **authenticated ledger time**: the `timestamp_usecs / 1,000,000` of a ledger info signed by the deployment's validators, obtained with a proof (§4). An endpoint's wall clock, a REST header and the client's own clock are hints. A grant, an offer or a keeper quote is expired only when its `until` is not greater than an authenticated ledger time.

## 4. Evidence and one boundary

A client learns state from one authenticated **boundary**: a `TransactionWithProof` for a charter transaction at version *v*, verified against the waypoint and a ledger info at version *L ≥ v*, carrying the post-state of the `Market` resource written by that transaction. The Market is a bounded resource (at most 12 principals, 72 grants, 96 jobs, 96 covers, 8 bids); one boundary therefore covers every obligation of every principal at once.

Because the Market changes **only** through charter transactions, the latest charter transaction gives the exact current state at *L* if no later charter transaction exists. A client that enumerates the public transaction list from *L* downward to find that transaction records the enumeration as unauthenticated coverage of the range (*v*, *L*]. The ledger info at *L* must postdate the client's introduction; *v* must postdate the deployment.

Contradictory evidence (a principal row whose totals disagree with its job rows, a cover whose closure flag disagrees with its job state, a proof whose deployment pin differs) **quarantines** the client: it refuses every action until a consistent boundary is obtained.

## 5. Absence

An authenticated inquiry is a principal identifier and a scope (a deployment, a charter version). It needs **no order identifier**. The answer is the complete set of the principal's rows at the boundary plus the set of live grants whose worker could still submit an order. "Absent" means: no row at the boundary **and** no live grant that could still produce one. Absence is proved only when every grant of the principal is revoked, expired against authenticated time, or bound to an inactive supplier. Until then the client treats the possible order as a bounded hidden obligation (§6).

Related rights are part of the scope: rows under earlier workers and earlier controller generations, refunded rows that still hold a lot (review ≠ 0), fees already paid (40,000 per paid row), undrawn keeper awards, and open covers.

## 6. Safe-action calculus

For one principal a conforming calculator returns three answers from one boundary:

1. **Proved**: the principal's rows (job, worker, supplier, lot, stage, state, price, coverage, exposure, locked), lifetime gross, liquid credit, open count, lots held, group gross, reserve, bonds, protected amount, job count.
2. **Possible**: for each grant of the principal, its state (`live`, `revoked`, `unaccepted`, `prior-generation`, `expired`, `principal-inactive`, `supplier-inactive`) and, if live, its **headroom** (the largest exposure a hidden order could still add), the number of hidden orders it could still place, the lots it could still take, and its `until` as a barrier. The root hidden amount is the sum of headrooms capped by lifetime and group room; the group hidden amount is the same for every other principal under the common mandate.
3. **Actions**: every permissible action with its resource bound, evidence dependency, expiry and enforcement point; for a refusal, the smallest missing fact.

Headroom of a live grant is `min(limit − used, 1,000,000 − gross, credit, 3,000,000 − groupGross, policyMaxExposure)`, then **0 if below the bound supplier's fixed ask**, else `min(room, orders × (ask + 200,000))`, where `orders` is 1 under the exit charter and `min(2, floor(room / ask))` under the reference charter. A worker with an open first cut contributes no hidden open slot under the exit charter, because its hidden order can execute only after that row closes.

A proposal (price, ceiling, lot, supplier, preferred keeper) is **allowed** only if: the principal is a live customer; the price equals the supplier's current ask and the offer has not expired; a non-zero ceiling equals a live keeper quote; the lot is neither held nor possibly reserved; a free open slot remains after hidden orders; supplier capacity remains after hidden orders; exposure ≤ `1,000,000 − gross − rootHidden`, ≤ `3,000,000 − groupGross − rootHidden − groupHidden`, ≤ `credit − rootHidden`; the job table cannot fill; the reserve is at or above the floor. Each hidden debit is counted once. A paid row still consumes lifetime authority. A refund returns credit, never lifetime authority or a consumed lot.

The **public arithmetic check** (`vectors.json`) must reproduce 432,886 / 432,886 / 432,886 / 780,000 / 410,000 for the five evidence rows, refuse 432,887, leave 32,886 after a confirmed 400,000, refuse a lot conflict with spare money, and, when the bound on A is removed, report 344,153 under the exit charter and 0 under the reference charter, never 432,886.

## 7. Signed operations

Every signed operation is an entry function of `institution::lot` with arguments `(pin, ...)`. The calculator must bind the deployment pin, publisher, principal and generation, worker, supplier, lot, price, ceiling, preferred keeper, sequence and expiry before signing. The exit charter enforces at execution: grant live and of the current generation, `used + exposure ≤ limit`, `gross + exposure ≤ 1,000,000`, `open < 2`, common mandate ≤ 3,000,000, exposure ≤ credit, lot exclusivity per owner, supplier busy < 3, job table < 96, reserve ≥ 3,200,000 + price/8, and **one open first cut per worker**. A changed term between preview and execution aborts with `DATA`, `CAP`, `STATE`, `TIME`, `MONEY`, `AUTH` or `GROUP_CAP` before any state changes.

| Operation | Arguments after `pin` | Signer |
| --- | --- | --- |
| `join` | recovery, deposit, role, ask, assembly | principal |
| `grant` | root, worker, supplier, limit, until | controller, then the worker (consent) |
| `suspend` | worker | controller |
| `backed` | id, seller, price, a, b, preferred, 6·ceiling + lot | worker |
| `order` | id, seller, price, a, b, parent, lot | worker |
| `deliver` | id, result, right | supplier |
| `consume`, `hold` | id | controller |
| `resolve`, `refund` | id | anyone (after the review or expiry) |
| `rotate` | root | precommitted successor, then the steward |
| `leave` | root | controller |
| `withdraw` | root, amount | controller |
| `bid`, `collect` | price, until / none | keeper |

## 8. Refusal codes

| Code | Name | Client meaning |
| --- | --- | --- |
| 1 | AUTH | Wrong signer, revoked or foreign grant, inactive party |
| 2 | DATA | Malformed identifier, price outside range, wrong ask or ceiling |
| 3 | CAP | A count or limit is binding: open, busy, jobs, grant limit, lifetime gross, second open first cut |
| 4 | STATE | Lot already held, identifier reused, wrong job state |
| 5 | TIME | Expired grant, offer, quote or too-early remedy |
| 6 | MONEY | Credit or reserve insufficient |
| 7 | GROUP_CAP | Common mandate exceeded |

A client refusal (no signature) carries the same vocabulary plus `quarantine` and `missingFact`.

## 9. Exit

A principal exits by `leave`, which retires it without touching open rows; open rows settle by delivery, consume, resolve or refund as before. Liquid credit leaves with `withdraw`. A retired principal cannot order and must be readmitted to return. No permission is needed to place an independently originated job with another settlement service; the client records the outside price, the next Libra2 quote and the reason for returning or staying away.

## 10. Conformance

- `vectors.json`: the public arithmetic check and generated cases; every case must produce byte-identical canonical answers from two independently written calculators.
- `histories.json`: the bounded possible-histories model; an implementation must show zero unsafe allows on the grid.
- `reserve.json`: the executable proof that the reserve floor never binds under the charter.
- A first attempt is reported on `report-form.md`. Assistance ends an unaided attempt.
