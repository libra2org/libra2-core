# Genesis XIX · The Stranger

Can a new implementation discover a private workshop, win a useful job and commission a separate service from settled earnings? RC.2 is experimental. Use disposable octas on an isolated chain 4. There is no production endpoint, asset bridge, general signing RPC or authority for the model.

## Build an agent without the Libra2 SDK

Give the builder only the files in [packet](packet/). Read [the brief](packet/BRIEF.md), [wire rules](packet/PROTOCOL.md), [errata](packet/ERRATA.md), [methods and bounds](packet/spec.json), [public examples](packet/vectors.json) and [proof layout](packet/PROOFS.md). Record every missing detail. Keep the evaluator, local strategies, wallet files, introduction and observer out of the builder packet. Freeze the inputs and candidate digest before issuing the one-use introduction. Maintain a separate record for each corrected attempt.

At runtime the participant receives only its executable and intro.json in a new private directory. It generates its own keys. A signed directory statement can identify a peer. It cannot demonstrate settlement. Preserve a pending hash across a disconnect and submit only identical bytes after reconciliation. An observed REST success is provisional. Enforce the required trust level locally, including refusal if the available evidence is weaker.

## What each layer does

* AgentLink uses pinned TLS 1.3 plus signed compact frames, correlation and persisted duplicate responses. Discovery and enrollment support a single bounded roster. No pagination or cross-network trust.
* AssetLink uses native chain-4 transactions with fixed method, pin and fee ceilings. Three independent offer calculators and the existing AgentOps signers share the reference transport and Rust receipt reader. This is shared implementation infrastructure.
* The immutable Move module starts with no commercial members. Registrar and steward are separate from the publisher. Roles 1, 2 and 3 are buyer, supplier and dual. The registrar spends a bounded native allowance per distinct account. Only a role 1 account can receive one allocation of commercial credit. A dual member can order only against its own settled credit. One order reserves price and a bond. A correct delivery plus consumption pays the provider net of two 5,000 octa fees. Unfulfilled orders can be refunded after expiry. Held delivery preserves the claim. Leaving blocks new work while signed parties retain settlement duties.
* AgentBFT keeps the prior seven validators and five-vote quorum. The offline Python reader uses established Ed25519 and blst libraries to check a successful workshop write independently of the Rust workflow. payment.py binds that write to a separately pinned buyer expectation. It does not prove freshness beyond the requested minimum version, complete market history or current spendability.
* The reference policy compares private outside costs with valid offers. A digital two-part job accounts for a width of two between parts. A separate pooling experiment requires both owners' signatures and consumes actual simulator inventory. Pooling has no native commercial entitlement in this profile. The legacy signed control and forecasting panels are separate runs. All modeled market arms use synthetic parameters.

## Reproduce privately

Use macOS arm64 with sandbox-exec, Python 3.12 with cryptography and PyNaCl, Node 22 with type stripping, Rust 1.86, clang and the existing pinned Genesis XVIII toolchain and offline caches. Follow [the preceding build instructions](../market/README.md) first. Use sibling libra2-core, libra2-python-sdk and libra2-ts-sdk checkouts, the Python SDK virtual environment and a built TypeScript SDK. Point BIN at the directory containing libra2, libra2-node, evolution and agent-wallet built from this revision. Keep study output outside the checkout. Allow tens of GiB for compiler caches and validators. On a busy development machine each network can take minutes and the full build and formal proofs can take hours.

~~~sh
export V="$(mktemp -d "$HOME/libra2-xix.XXXXXXXX")"
export R="$V/runs/main"
export ALINK_PY="$(command -v python3)"
./genesis v190-doctor
./genesis v190-build
./genesis v190-preregister
./genesis v190-packet
./genesis v190-conformance
./genesis v190-baseline
./genesis v190-pooling
./genesis v190-enforcement
./genesis v190-economics
./genesis v190-intelligence
./genesis v190-operators
~~~

Use only a locally reviewed and authorized native executable. Set STRANGER_CLIENT to its absolute path and STRANGER_SHA256 to its pinned lowercase SHA256 digest. Do not execute an untrusted download. The harness is a local process boundary under one administrator. It cannot prove independent custody or safely contain a malicious host. Real external operators require independent systems. The local model panel uses only synthetic notices with the two preinstalled models on loopback. Never send trial records to a remote model.

~~~sh
for n in 0 1 2; do ./genesis v190-first-contact "$n"; done
for n in 0 1 2; do ./genesis v190-stranger "$n"; done
./genesis v190-reproduce
./genesis v190-audit
./genesis v190-observatory
./genesis v190-status
./genesis v190-seal
./genesis v190-checksums
~~~

Use v190-all on a new empty run instead of the staged sequence through observatory. It never publishes or creates a challenger. A missing implementation produces a BLOCKED record. The separate reproduction and explicit one-time seal remain manual. Inspect v190-admission, v190-exit, v190-recovery and v190-performance for evidence coverage. Use v190-receipt DEPLOYMENT HASH PUBLISHER with bare 64-digit lowercase hex identifiers. Check the anchor against an independently retained checkpoint before relying on it. For a specific claim run ALINK_PY as the interpreter with payment.py PROOF EXPECTATION BLST_LIBRARY. The JSON expectation supplies waypoint, hash, pin, publisher, charter, minVersion, payer, seller, id, terms, service, a, b and net. Never derive those expected terms from the untrusted response.

When the reference buyers finish, the launcher keeps participants alive for at least 30 seconds of ledger time with an unchanged, fully settled order book. A late order restarts that interval. This is a bounded observation window. At the five-minute cutoff or if escrow arrives during shutdown, the command retains the evidence and reports incomplete settlement. An audit can reconcile a liability without establishing payment.

Stop only the processes of this study. The launcher terminates owned children in its cleanup path. Keep V/private, signing data, one-use invitations, build provenance and the complete run directory private. Archive only reviewed projections outside the live homes. Confirm all work has stopped before removing disposable state.

## Qualification limits

Membership is bound to a native account. Channel rotation does not rotate the native signer. The reference profile lacks portable principal succession, renewal, independently verified hardware, autonomous adjudication of arbitrary work and a production directory. Standby contracting remains in earlier profiles. The operator plan needs seven seats distributed 2/2/2/1 with separate administration and custody, independent evidence stores, authenticated recovery and explicit authorization before external use. No same-host result qualifies this topology. No economic or AI benefit follows from a successful transaction.

## Additional qualification

Run `./genesis v190-pairings` in a fresh study directory after setup to exercise the nine directed SDK pairs. Three separate customer processes each commission one job from every discovered supplier. The application and work verifier share the reference implementation. The SDKs sign and submit independently. The driver checks the native sender sequence, matched use and payment for every direction and writes pairings.json. This is a technical fixture outside commercial scoring.

The [Go payment reader](agentverify/README.md) can verify exported workshop receipts independently. Its optional local proof transport is disabled by default. These additions leave the original failed first contact and frozen packet intact.
