# Collaborative strip production

This is an opt-in Mac experiment using simulated materials on disposable chain 4. The 040 domain and policy digest live in [the Rust reducer](../../genesis-v2/src/lab/production.rs). The original sort, manifest and sheet domains remain available. No operator has an economic signing RPC. Native gas is separate from the closed market.

## Reproduction

Use a clean checkout with the repository Rust toolchain, native build prerequisites including Protobuf and Clang, Python 3.11 or 3.12 with PyNaCl, and macOS sandbox-exec. Put the Python environment in a dedicated directory separate from the run directory. Use a local account without unrelated keys or production credentials. Use a private directory under the home folder for LIBRA2_STUDY_DIR. Never place it inside Git. The default is ~/.libra2-production-040. The sandbox profiles assume ordinary pathnames without quotes. Build with the workspace lock. The CLI and validator must be built separately because of Cargo feature unification.

```sh
python3 -m venv "$HOME/.venv-l2-production"
export LIBRA2_PYTHON="$HOME/.venv-l2-production/bin/python"
"$LIBRA2_PYTHON" -m pip install PyNaCl
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0
export CARGO_TARGET_DIR="$PWD/target"
lab=crates/libra2-genesis/production/launch
"$lab" build
"$lab" demo
"$lab" shocks
"$lab" campaign
"$lab" audit
"$lab" regression
"$lab" observatory
```

The lab starts seven equal validators and three economic workers. Use the stop subcommand in another terminal for operator shutdown. Use seal once at the end of a run and checksums to verify the resulting local files. Keep all directories private, including unsigned mail, transaction files, network proofs and inventories. The offline report contains no keys or signing actions. The relative proof links are for local review only. An operator with unrestricted host access is trusted for process and file isolation. Independent machines and measured runtimes require separate qualification.

## Charter

The three founders each have a buyer key, work key and separate gas account. The issuer controls credential status and coauthorizes replacement keys. A change of key preserves consumed resources and counters. All three governance lineages must endorse the same preference. There is no mint, seat creation, voting weight purchase or recursive creation action in this profile. Up to 512 revisions are allowed with 500 submitted calls per member. Expiry is checked against the committed ledger clock. This bounded experiment must finish within that lifetime.

The initial buyer holds 300 units. Two workers earn 100 each by separately computing the complete 100-entry sheet-count and waste lookup tables over widths and quantities 1 through 10. The first buyer and the performing worker must both sign. These are fixed laboratory service prices. They establish purchasing power and are excluded from measured surplus.

A part is a full-height strip. Each order contains a unique ordinal, buyer, width, release tick, completion deadline, compatible machine mask, budget and modeled value. A lot fixes a sheet and expected left edge, cutting slot and up to three allocations. The closed task types express a fixed acyclic graph. Reserve precedes the single shared cut. Finishing follows cutting. Inspection checks the part identity, width, machine, fee and precedence. The buyer consumes the accepted receipt exactly once. In the rolling case, the downstream assembler requires both accepted components. Arbitrary process graphs and continuous geometry are outside the charter.

The signed hold reserves stock, slots and one cut unit plus the agreed finishing fee per component. A single active team serializes conflicting requests. Changing a revision invalidates other offers for that revision. Sheet owner 0 and the affected buyer and machine owners consent. Work receipts require the corresponding service key. A consumed prefix retires its previous stock version. The next available suffix starts at the new width. The historical cut receipt retains the original coordinates. Before cutting, expiry releases the reserved resources. After cutting it preserves the cut payment, accepted goods and unfinished strips. Substitution preserves the buyer, shape, price, time lower bound and eligible machines. Any active credential can submit an expiry. The highest numbered active seat whose credential covers the remaining milestones acts as keeper. When both counterparties go silent in the loss drills, the third agent submits expiry. Every intermediate state must leave enough revisions for the remaining cut and finishes, plus enough calls for the keeper to cover its own duties and one expiry. An amendment that would exhaust all eligible keepers must wait for closure or the admission of a replacement. This assumes an available signer and sufficient native gas. The policy digest changes when the native reducer changes. Audit a saved chain using its original binary and pinned deployment.

## Study boundary

Study shifts use the separate, unanimous Shift action in the same native profile. Each proposal commits an independently reproducible schedule digest, every allocated lot and per-part terms. All six service and buyer endorsements are required. The VM runs reservation, consumption, acceptance and payment as one atomic transaction. Each shift has separately numbered simulated stock and an explicit equal-stake close, with the gross flows preserved. Study shifts cannot consume an open or previously started ordinary production order. They measure batched native settlement, not the cost of posting each intermediate hold or live bilateral negotiation. The functional and fault experiments use individual transactions. The direct peer control uses ephemeral software signers and local memory. Modeled failures are service outages at the cut tick. Setup, quotes, failed attempts, verification, policy and processing costs are included. Only complete held-out pairs enter the report. Native timing is separate from the planning clock. Hardware execution, factory operation and independent physical hosts are outside this experiment.

The public entry point uses only this repository and declared dependencies. The local SDK compatibility suite additionally uses the sister SDK checkouts. The attestation interface is fail-closed without an independently trusted root.
