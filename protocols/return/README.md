# Genesis XXV · The Right to Return

**Private research candidate. Network decision: HOLD.** Chain 4, loopback, test octas. No real assets.

A customer bought something, lost the application it used, left, and worked elsewhere. Later Libra2 offers something it wants. In v0.24.0 it could never come back: the charter refuses any address that is already a person, retired or not. This directory adds a lawful return, and proves what a return must not do.

- **Same identity.** The retired principal resumes. No new row, no refilled limit.
- **No resurrection.** Every grant made before the return dies with it, whether the returning party was the customer or the supplier.
- **Nobody is held at the door.** Withdrawal works at every stage of a return.
- **Two offices and the principal.** Registrar, then steward, then the controller's own signature.

Read [the packet](SPEC.md), [the native evidence rules](NATIVE.md), [the erratum for v0.24.0](ERRATUM-v0.24.0.md) and [the first-contact brief](FIRST-CONTACT.md).

## Files

| File | Purpose |
| --- | --- |
| `workshop/sources/return.move` | The charter: the v0.24.0 exit charter, a reopened `permit`, and `rejoin`. The naive control is the same file without the marked `no-resurrection` block. |
| `calc.py`, `calc.mjs` | Two separately written calculators. A client signs nothing unless their canonical answers are byte-identical. |
| `client25.py`, `client25.mjs` | Two replacement clients. Each starts from an empty directory and reads its stage from the ledger. |
| `model25.py`, `agree25.py` | Exhaustive return and succession histories, and agreement of both calculators over the same grid. |
| `economy.py`, `market25.py`, `market_run25.py`, `outside25.py` | The preregistered market in which coming back is a choice, and its native execution. |
| `lab25.py`, `actor25.py`, `trials25.py` | The laboratory, one process and key home per party, and the declared trials. |
| `market/plan.json`, `market/seeds.json` | The plan as it was frozen, and the seeds revealed after the three blocks had run. |
| `rebuild25.py` | Finishes the audit files of a completed run from its saved proofs. It executes nothing. |
| `books25.py`, `release25.py`, `crosswalk25.py`, `report25.py` | Reconciliation, kits, prior claims, and the offline viewer. |

## Offline, without a validator or a key

Prerequisites: the private macOS laboratory in [the continuity setup](../continuity/README.md), with `V`, `R`, `BIN`, `L`, `ALINK_PY` and `NODE` set. `R` is a fresh direct child of `V/runs`.

~~~sh
./genesis v250-help          # every command, what it needs, how it fails
./genesis v250-baseline      # all 3,044 digests of v0.24.0
./genesis v250-build         # parse every program and compile the charter and its control
./genesis v250-model         # exhaustive histories; v0.24.0 must fail, v0.25.0 must not
./genesis v250-conformance   # both calculators over the same grid
./genesis v250-economy       # replay the frozen market plan from its revealed seeds
~~~

## Native trials

Each needs its own `R` and about four minutes, except `secondhour`, which needs about seventy.

~~~sh
./genesis v250-return python      # the first experiment; also `node`
./genesis v250-trial naive        # the matched control: the late signature succeeds
./genesis v250-trial <oneway|dormant|hostile|cuts|race|secondhour>
./genesis v250-freeze             # freeze a market plan before its seeds are used
./genesis v250-market <0|1|2>     # execute one frozen block
./genesis v250-audit              # books of the run in R, from genesis supply
~~~

## What the experiment found

The return works and refills nothing. Every signature made before the return aborted afterwards. The demand claims failed: customers came back by choice in one of three frozen blocks. In that block the outside provider failed half of its work. Libra2 costs more than the outside provider, and being able to return does not change that.

## What is shared, what is not

Both clients use the same Rust program, `agent-wallet`, to fetch and verify proofs. Market decoding, arithmetic and decisions are written twice. Every process ran on one host under one administrator. The two offices are test roles, not institutions.
