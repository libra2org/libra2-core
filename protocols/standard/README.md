# Genesis XXIII · The second client

**Private research candidate. Network opening remains on hold.** A lost acknowledgment leaves a real liability. A fresh application can learn about a specific obligation from evidence without receiving the signer's secret. A verified historical snapshot cannot prove that every subsequent commitment has been discovered.

Start with [the packet](SPEC.md) and [the native effect](NATIVE.md). The bilateral negotiation and the chain-4 reservation have different trust models. A signed acceptance records a commercial claim. Only the Move path creates native escrow. No real assets or outside network are involved.

## Reproduce locally

From the Core root, use the private macOS laboratory described in [the continuity setup](../continuity/README.md). Provide an existing isolated Python environment with cryptography, Node 22, the pinned blst library in V, the three local SDK signers, the four native binaries and private loopback policies. V is an absolute owner-only experiment directory outside Core. R is a fresh direct child of V/runs for each independent trial. Use a new R for retries. The dispatcher rejects writes to sealed runs. Run the inspection commands first.

~~~sh
./genesis v230-doctor
./genesis v230-baseline
./genesis v230-build
./genesis v230-model
./genesis v230-conformance
./genesis v230-packet
./genesis v230-first-contact
./genesis v230-replicas
~~~

The last command uses the first bilateral rail transcript. The two processes negotiate one approved service, sign only their own role and check price and output. The voters replay the signed transcript under a crash-only assumption. Two voters must agree on a slot. The new reader obtains a common prefix after restart. Conflicting votes can stall progress. This is a persistence exercise without a native balance.

- In its own R, run `./genesis v230-switch last` and `./genesis v230-audit`. The observer forwards a signed reservation, drops the response and ends the buyer. A fresh directory receives trust data and the pre-submit intent without participant keys, client database or purchase receipt. A later independent keeper may close an eligible order. A successful trial requires actual settlement. The observer is a laboratory fault driver.
- In a separate R, run `./genesis v230-faults` and audit. A withheld transaction, a suspension before submission and a successful control exercise different outcomes. Never allow an expired or missing hint to authorize another transaction. The later authenticated booking time rules out a late success within this append-only workshop.
- Use `./genesis v230-market` in another R for three locally preregistered blocks of rail and scheduling opportunities. The cost ceiling and the customer surplus are model inputs. Time measurements are transcript parsing and verification costs. No claim about integration time, outside operation or commercial profitability follows.
- Use `./genesis v230-freeze` then `./genesis v230-endurance` together in a fresh R. The hour includes quiet periods, fresh application processes and late entry. Touch STOP in that R to stop between probes. Keep at least 40 GiB free. Separate head observations from verified service receipts. If reporting was interrupted after the snapshot, `./genesis v230-rebuild` reconstructs retained observations to a new sibling directory using stopped local validator stores. Audit that directory explicitly.
- `v230-effects` and `v230-vectors` run offline controls. `v230-export` packages the reference implementation. The source-free packet is produced separately. `v230-report` renders reviewed invoices.json into a static viewer. `v230-seal` records private digests and `v230-checksums` rechecks the directory. A seal establishes file identity, never economic qualification.
- `v230-independent` reports the external qualification block. No outside operator credentials, test endpoint or network are provisioned. For a new first encounter, supply only the packet, independently trusted introduction and agreed resource limits. Record unaided first results before offering corrections. Repeat with separately controlled custody and a different physical site before making an operational independence claim.

## Capability boundaries

| Component | Verified scope |
| --- | --- |
| Python and Node | Separate bilateral participants and effect calculators, opposite roles, scheduling and rails. Python and JavaScript independently decode the authenticated Market resource. |
| Rust | AgentWallet verifies chain-4 evidence. A separate Python and blst reader checks successful workshop effects. |
| Rust, Python and TypeScript SDKs | Inherited native lab signers. No new SDK-wide conformance claim. |
| Go | Previous bilateral sandbox only. No claim of support for the new signature domain. |
| AgentBFT | Seven equal seats, five for finality. No authority changes from earnings, replicas or model capability. |

The application cannot infer a clean exit from one inclusion proof. Outstanding obligations remain bound to the existing principal. The packet covers an independently implementable bilateral subset. Full discovery, externally governed custody, identity recovery, operating economics and a standards review require separate evidence.

## Additional probes

Use `./genesis v230-discovery` in a fresh run for the two signed seller offers and a live purchase by the selected pair. A changed service, expired quote, substituted guarantee or unapproved key must be refused. The buyer has separate authority to decline both offers.

Use `./genesis v230-comparison` in a dedicated run for three fresh native blocks, four operating alternatives and a separate comparison of the fixed, adaptive and optimizer policies. Observe the local control and full-rail agreements separately from the native multi-stage purchases. These contracts differ. Never infer a causal advantage for a route from their raw differences. Expect significant CPU and disk use. Avoid concurrent deployments.

## Restart policy

The native buyer records a typed, one-use authorization before the worker signs. A local SQLite transaction serializes the worker sequence and principal material right. The store is deliberately conservative. A crash before submission can leave a reservation for review. It does not create a general authority to release exposure. A fresh application can verify the transaction from portable evidence. A wallet backup or a second machine cannot override the Move contract's authoritative caps.

For a cross-deployment negative control run the offline proof_grid.py with two completed experiment directories, the switch and the refusal trial, under the same lab environment. The two readers refuse a valid foreign receipt, changed publisher, deployment, hash or waypoint, empty, truncated and extended bytes. Each successful workshop proof also has its Market bytes decoded independently in Node and Python. The refusal trial's failed transaction has only the Rust inclusion check plus the validator replay.

The new signature domain belongs to the bilateral candidate. The chain-4 experiment keeps the native workshop ABI and native transaction signatures. The candidate effect commitment is local. No stable cross-profile upgrade or automatic migration is supported.
