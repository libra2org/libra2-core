# Native evidence · exit charter

The exit charter is the XXII workshop charter (`institution::lot`) with exactly one added execution-time rule: **a delegated worker holds at most one open first cut**. Every other constant, office, collateral rule and remedy is unchanged: 1,000,000 lifetime gross per principal, 3,000,000 per common mandate, six accepted worker slots per principal, one bounded controller succession, two simultaneous purchases per root, three open orders per supplier, two-office admission plus consent, a 3,200,000 reserve floor and a protected 240,000.

The added rule turns a grant's finite `limit` into a bound on both the money and the **count** of hidden first-cut orders: a live grant can produce at most one unresolved first cut, and that cut costs at least the bound supplier's fixed ask and at most the ask plus the largest call ceiling.

## Proof format

`agent-wallet stranger-proof <dir> <pin> <waypoint> <0xhash> <out.bcs>` fetches, verifies and stores a `TransactionWithProof` and returns a JSON receipt. `stranger-replay` re-verifies a stored proof offline. Fields a client binds:

| Field | Meaning |
| --- | --- |
| `tx_hash`, `version`, `sequence`, `payer` | exact transaction binding |
| `module`, `function`, `args` | the charter call and its BCS arguments (hex) |
| `success`, `execution` | execution status; an abort carries its code |
| `gas`, `gas_used`, `storage_fee`, `storage_refund` | fees actually charged, also on abort |
| `ledger_version`, `ledger_time`, `ledger_root`, `epoch` | the signed ledger info this proof is verified against; `ledger_time` is the authenticated clock |
| `native_pin`, `waypoint` | independent trust anchors |
| `market` | the `Market` resource after this transaction, BCS hex, present only for successful charter calls |

A second, independently written path (`protocols/stranger/portable.py` with blst) re-verifies the same bytes, including aborted receipts, and decodes the Market independently (`protocols/standard/reader.mjs`, `market-reader.mjs`, `protocols/continuity/ledger22.py`). Disagreement between paths is preserved, never repaired silently.

## Reserve

`form` withdraws 4,000,000 into the reserve. Each booking moves `floor(price / 8)` from the reserve into bonds; each closure moves it back. Lifetime common gross never exceeds 3,000,000 and never decreases, and every open price is part of it, so bonds never exceed 375,000 and the reserve never falls below 3,625,000, above the highest floor 3,256,250. `reserve.py` executes this induction over every transition and audits every recorded Market. The reserve check in `book` therefore never binds under ordinary spending. The reachable binding limits are `open < 2`, lifetime gross, grant limit, `busy < 3` and the job table.

## Bound arithmetic

For a principal with lifetime gross *G*, credit *C*, group gross *Σ* and a live grant with `limit − used = r`, policy cap *p*, supplier ask *a*:

```
room      = min(r, 1,000,000 − G, C, 3,000,000 − Σ, p)
headroom  = 0                         if room < a
          = min(room, n · (a + 200,000))   otherwise, n = 1 (exit) or min(2, floor(room / a)) (reference)
remaining = 1,000,000 − G − Σ headroom      (lifetime)
          = 3,000,000 − Σ − Σ headroom − Σ other principals' headroom   (common mandate)
```

Public example: G = 220,000, one live grant with r = p = 347,114, a = 235,847 gives headroom 347,114 and remaining 432,886; a confirmed 400,000 leaves 32,886; without the bound on the grant (r = 780,000) headroom is 435,847 and remaining 344,153 under the exit charter, 0 under the reference charter.
