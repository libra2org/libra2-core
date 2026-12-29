# Enterprise VIII · engineering products and operator trials

## Product contract

A demand ID from 0 through 63 selects a versioned bill of rectangular parts. The generator covers small kits, exactly tiled two-column jobs and irregular larger jobs. Dimensions are synthetic cells, including a tool allowance. A sheet has 12 columns and 10 rows. Rotation through a quarter turn is allowed. This grid does not model a physical tool, cutting paths, tolerances or machine safety.

Each request binds the bill, stock, rotation rule, simulated deadline and order. Each placement row stores part ID, sheet, left, bottom, width and height. Coordinates start at zero and rectangles use half-open intervals. Each material row records sheet, occupied cells and unused cells. Each schedule row stores part, sheet, cut start, cut end, bench, inspection start and inspection end. Cutting takes the perimeter divided by eight, rounded up. Inspection takes five ticks. One cutter and two benches have exclusive calendars. A schedule may be geometrically valid yet late. The consumer refuses late schedules.

`goods.py` accepts plain JSON data and uses compact, ASCII-escaped, sorted-key JSON for artifact hashes. The implementation separates the customer specification, initial shelf arrangement, optimization, scheduling, independent geometry and resource checks, and consumer application. The optimizer searches multiple orderings and both orientations against the submitted shelf plan. It stops at the area lower bound. The verifier uses occupied cells and calendar intervals without invoking the optimizer. The consumer serializes and reloads the artifact, decrements a virtual material grid, assembles the verified parts and identifies the resulting kit. A pure recomputation has no external side effects. The consumer principal stores one application and signature under the order in its deployment-local SQLite transaction before returning the receipt. The ledger binds that receipt to the authorized permit and order through the signed delivery.

## Comparisons

`goods_solver.py` gives the local customer the same heuristic plus a separate solver for slicing layouts. For each part subset, the second solver enumerates unordered bipartitions and the two possible cutting directions, keeping nondominated width and height envelopes. It then finds a minimum-sheet partition into feasible slicing trees. It can certify the optimum for this slicing class only. The strong control may choose either solution. It skips the extra search when the first solution already reaches the unrestricted area lower bound.

`goods_test.py` runs five shuffled repetitions per method and order. The first repetition counts. Timers use a monotonic nanosecond clock and cover planning, checking and virtual consumption in one process. The two columns in each timing row separate planning from checking plus use. The artifact for each combination is retained once and all repetitions must produce identical data. The cost model values a sheet at five synthetic units and a simulated tick at 0.01. No ledger posting arises from these modeled costs. The service-level comparison excludes process communication, negotiation, transport, signing, settlement and audit. Those require separate end-to-end measurements. When quality is equal and the customer can run the same planner locally, this study supplies no reason to pay for an enterprise.

Inspect `production-results.json` and `goods/00.json` through `goods/63.json` in the private run folder. The aggregate report includes content hashes, time summaries, deadline compliance and negative cases. A repeat run rebuilds all artifacts, rechecks the negative cases and recomputes summaries from the original elapsed times. Historical wall-clock timings cannot be reconstructed independently.

## Independent projection

`goods_projection.py` reads all complete `e-*/proof.json` histories and their public configuration, pins and receipts. It does not invoke the account transition function, signer workers, production solver or native client. It reconstitutes signing identities, verifies the signed intent sets and software replica votes, independently encodes the native charter and profile bytes, and prices the complete open and settled claim set at each revision. Its cash equations are independent of the sequence of runtime debits and credits.

- A locks or pays the gross price for each noncancelled order. Each reservation irrevocably credits one unit to E.
- Active or unpaid jobs lock customer price, current provider fee, two service units and two bond units. A substitution changes the bond owner. It never changes the earned premium.
- A paid job credits its current provider and the two complementary participants. The treasury receives the gross price and bears the actual service costs. The bond returns to the current provider.
- The board contributes eight, four and four units. Its residual distribution requires zero claims. F and G each receive a quarter rounded down and B receives the remainder.
- The projector recomputes geometry with pairwise interval comparisons, checks sheet and schedule constraints, reconstructs the bill and independently checks the signed consumption digest. It rejects missing and excess applications.

Each complete deployment has its own synthetic supply. Never sum these balances across deployments as a single economic history. The profile audit assumes the supplied deployment pin. Native transaction inclusion and Byzantine consensus require the separate database verifier. Software witnesses, local timing and generated demand are experimental assumptions. An operator with control of the host or all evidence stores is outside this test boundary.

## Disabled operator packages

`operators.py` creates one deterministic ZIP per role instance under `hosts80/`. Seven fixed validator seats, three enterprise members, three resource owners, two witnesses, the auditor and customer receive distinct templates. The archive contains a role profile, instructions and an offline gate. Each package must match the locally pinned byte set before it is unpacked. The verifier runs each gate in an empty temporary directory. Profile edits, role swaps and extra imported files are rejected. Test keys are generated afresh inside each disposable test. No operational keys, active endpoints or machine instructions are distributed.

The software trial exercises role and deployment binding, a fresh challenge, separate owner and transport keys, registrar approval, predecessor and successor rotation signatures, revocation and replay from a separately retained checkpoint. Profiles reserve fields for independently supplied network, authority and peer configuration. No physical deployment is attempted. Strict enrollment always refuses because the independent appraiser, peer transport authority and operators remain unqualified. The code measurement covers the gate file alone. The local Secure Enclave probe uses the existing factory Swift fixture and a disposable challenge. A separate Python verifier checks the P-256 receipt and rejects a modified challenge. This establishes a limited custody test, without establishing remote attestation or the custody of enterprise keys.

## Reproduction

Use Python 3.12 with PyNaCl and ecdsa, the local workspace environment, and an offline run directory. On macOS the custody probe also requires Swift and CryptoKit. From the enterprise source directory, with `R` set to the run directory and `PY` set to the interpreter, run

```sh
"$PY" -B goods_test.py
"$PY" -B operators.py
"$PY" -B goods_projection.py --verify
```

In a fresh study, omit `--verify` once after all signed deployments are finished to create the projection index. After sealing, every command above treats retained results as read-only. The operator reports and the offline artifact packs contain public verification records only. Preserve the private lab run as a whole under its existing local access restrictions.
