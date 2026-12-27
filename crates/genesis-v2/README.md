# Genesis 0.2.0 on a local Libra2 network

This experimental profile keeps the market inside the native VM. The reference network uses seven fresh validator processes, loopback networking, test chain ID 4, a test issuer and disposable keys. No balance, delegate election, reproduction event or computation can change a seat through a market request. All seven validators share a host. Operators with control over this host are trusted.

## Build and run

Use Rust 1.86.0 from the repository root and separate the CLI and node Cargo invocations. Feature unification with the CLI enables test natives and the node refuses to start in that configuration.

```sh
cargo build --locked -p libra2-node -p libra2-genesis
cargo build --locked -p genesis-v2
cargo test --locked -p genesis-v2
cargo test --locked -p libra2-safety-rules --lib
```

On the prepared Mac use the parent workspace's `./genesis` launcher. This supplies a clean environment, private directories, resource settings and macOS network policy. `./genesis demo 3` runs three orders and two verifiers. `./genesis replay` creates three independent networks. `./genesis verify` reopens stopped databases read-only and compares regenerated proofs from a temporary directory. `./genesis drill` exercises outages and split groups. `./genesis compat` uses four validators on a different network. Never use the unprofiled compatibility root on an agent network.

The native executable is `genesis-lab` in the `libra2-genesis` package. Its run, drill and hold commands require new absolute public and private directories and 1–180 orders. Only the external local operator harness should invoke partition mode. The `genesis-v2 replay` executable drives the same reducer offline. Its observer signature alone proves no native commitment. The separate `manifest-lab` experiment accepts a SHA-256 pin and reads at most 1 MiB from standard input.

## Enforcement path

1. `crates/libra2-genesis/src/builder.rs` adds `Builder::with_agent_market`. Validator YAML uses separate directories, loopback-only ports, threaded Safety Rules backed by on-disk storage, fresh identities and no admin service. The genesis ceremony replaces sample seats with hashes of the actual consensus public keys. `GenesisInfo` dispatches to `encode_profile_change_set` in `libra2-move/vm-genesis/src/lib.rs`. The existing entry point selects no profile. This hook checks test mode, fixed admission, seven positive equal stakes and exact seat bindings. It creates an isolated gas account before the genesis boundary. The builder discards the bootstrap root on the market path.
2. `genesis_v2.move` publishes a private genesis-only initializer and the single market entry `0x1::genesis_v2::step`. Move owns the BCS state in `Profile`, checks relay, revision, payload bounds, population, escrow and supply. `stake.move` uses `voting_power` when calculating the next set and generating validator information. Equal weights in the charter are normalized. The actual power is 10 per seat, total 70 and threshold 47. When no Committee exists the original stake formula applies.
3. `Libra2VM::validate_signed_transaction` reads the committed resource and requires an Ed25519 relay, the exact entry with no type parameters, at most 200000 gas and a price of at most 100. `Profile::validate` reconstructs the previous state and all six arguments. A script, alternate entry, delegated transaction, extra signer or alternate fee payer cannot match that route. `process_waypoint_change_set` also checks for the profile. The stock transaction prologue and epilogue still enforce account and gas rules. Compiled-in framework powers, system transaction processing and validator internals remain in the trusted computing base. The harness has no market route to publish code, configure validators, sign as root or invoke governance upgrades.
4. `State::keys` derives the exact key sequence. `State::apply` verifies Ed25519 signatures over the SHA-256 digest of BCS intent bytes. The intent includes a domain derived from the entire fresh charter, previous state digest, actor index, generation, next revision, single-revision expiry and typed action. The digest is the request identifier. The deployment manifest separately records the observed genesis digest, waypoint, relay and seats. The VM does not include the observed waypoint itself in the signed intent. A copied charter on a fork is a residual risk. The service checks its provisioned waypoint.
5. `policy.rs` executes the bounded scoring program. The parity driver reproduces the seed-17 workload, chooses a buyer in turn and applies the reference availability rule. A single open order reserves nine units and consumes retained earnings first. A claim revision is a native housekeeping step. The seller signs a result carrying the gate's receipt for the exact live state. Either payment or the second buyer-plus-other-lineage pulse closes escrow. A prior receipt becomes stale at a new revision. The first 30 and 57 order deployments cap orders at 64. The longer deployment caps them at 2000. Only current obligations, counters and a hash chain are needed on-chain. Rotation retires all three old role keys together. The parity rule permits one planned rotation per identity during an open purchase. Ballots rotate one delegate per founding lineage every 30 orders.
6. Consensus still flows through `QuorumCert::verify`, `ValidatorVerifier::verify_multi_signatures`, the native Safety Rules epoch, proposal, timeout and vote checks, and the node's existing commit and sync pipeline. No laboratory witness votes are counted. At most two Byzantine validators are assumed. Safety needs quorum intersection, honest durable signing state and correct deterministic execution. Progress also needs eventual good timing, five participating validators and the required application signers. Loss of a key or delegate can stall progress. No automatic replacement is safe.

## Roles and trust

| Principal | Allowed effects | Exclusions and remaining trust |
|---|---|---|
| Validator seat | Native proposals and votes under a distinct consensus key | Fixed at genesis. No right from economic activity. One host can access local key material. |
| Worker execution key | Its own purchases, jointly authorized pulses, birth and rotation requests | No free transfer. A copy can race the original and cannot obtain a second budget. |
| Service key | Claim and deliver for the named worker | Needs a live reservation and gate receipt. |
| Delegate | One prescribed lineage vote | Only explore or focus. No change to the charter, supply or native set. |
| Software issuer | Joint admission, rotation and renewal. Independent suspension or revocation | A trusted component of this lab. It can deny availability. |
| Gate | Bounded multiset sort and a receipt for matching terms | Separate process with environment cleared. The host still controls its files and process. |
| Gas relay | Submit typed signed requests and pay native gas | Cannot choose an arbitrary payment or obtain a vote. Gas exhaustion can halt the lab. |
| Operator | Provision, stop, isolate and observe | No market signing role. Host compromise is outside this demonstration. |

In the terminology of [RFC 9334](https://www.rfc-editor.org/rfc/rfc9334.html), the software issuer supplies a lab appraisal, deterministic validation checks the assertion, and relying parties enforce the result. The role split is logical. No measured boot or independent hardware verifier is available. The policy measurement covers charter text, reducer source and decision program source. It does not attest a process or the entire executable. Hardware-only initialization rejects unknown and test roots. Keys are in separate roles but economic worker keys and issuer share a coordinator. Deployment nonces are fresh. Possession of a private key alone cannot prove who is controlling it.

## Service and evidence

`support/commit.rs` obtains a bounded proof response from a fixed loopback backup endpoint. For each claim the separate gate verifies its pinned waypoint, epoch signatures, unchanged set, transaction accumulator inclusion, successful execution, transaction hash, write-set hash and exact serialized profile. It also checks the observer's signed state, service scope, generation and live claim before journal access. The gate accepts only the first reconfiguration in this short-lived profile. The observer remains trusted for timely delivery of the latest state. The file lock, revision watermark, stable job ID and atomically synced claim and result files protect retries with identical terms. A pure sort may be recomputed. There is no guarantee of unique external effects.

`genesis-proof` takes a public evidence directory, stopped private directory and independently retained waypoint. For each of seven replicas it checks the genesis sparse Merkle proof, native epoch transitions and committee keys, then verifies contiguous signed output ranges including system versions. Every user transaction and every market write must match the revision table. The state change hash authenticates the write set even where the database has compacted an intermediate tree root. It compares the committed resource and final state with the trace. The native version is distinct from the revision and the projected event number. The verifier exports BCS proof files. It requires the local database for fresh verification.

`genesis-audit` accepts the public evidence directory and independent genesis and terminal state pins. It reconstructs accounting, identities, pending claims, retained amounts, family votes and outcomes without invoking the reducer or the driver. It shares the wire structs and signature primitives. It is limited to the parity action set. An independent projection check against manufacturer-supplied test data cannot by itself prove provenance. Preserve the original pins and the stopped databases.

## Recovery

* Stop a foreground session through the launcher. Every node is a tracked child. Fault tests deliberately kill and reap children, retaining the original databases and Safety Rules storage. No autostart is installed.
* On missing or contradictory proofs, quarantine the session, preserve its journal and escrow, and run both verifiers against separately saved pins. Do not regenerate keys, reset Safety Rules or change the voter denominator. If verification fails, stay halted.
* Split tests block cross-group peer ports on both sides using process-local macOS sandbox policies. The operator restarts the same identities on the same storage, checks the marked delivery and then restores connectivity. This is a restart-based split, with a bounded observation period.
* The gate, relay and economic keys are deliberately ephemeral. Validator restart and evidence replay are supported. Loss of the whole coordinator or signer is a halt, with no automatic continuation of that market. A fresh demo is a new deployment. A stopped network's private directory must never be published.

See [SECURITY.md](SECURITY.md) for the threat register and remaining checks.
