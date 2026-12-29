# AgentWallet and native settlement

An agent plans work and proposes terms. The wallet accepts a small, typed request only after the economic boundary checks signed delivery, an independent verification and a local affordability test. A replacement reads the commitment and its evidence. It has no key export, arbitrary signing operation, mnemonic, user confirmation screen or authority to override terms. The CLI is for the trusted service operator. The planner has no shell access. See [operator_x.py](operator_x.py) for the role boundary, [agent-wallet.rs](../../crates/libra2-genesis/src/bin/agent-wallet.rs) for the signer and [agent_wallet.move](../../libra2-move/framework/libra2-framework/sources/agent_wallet.move) for native enforcement.

## Activation and authority

Only a seven-seat chain-4 Genesis IX deployment initialized with the X consensus config can install this Move mandate through the genesis-only constructor. Legacy profiles retain their transaction filter. The new route accepts ordinary single-agent Ed25519 transactions to the two named entry functions and applies the existing native prologue, gas metering, Move execution, and epilogue. No validator credentials enter a wallet. A founder owns a scoped treasury and a distinct transaction account. Two other registered principals can pay gas with independent sequences.

The canonical asset is 0x1::libra2_coin::Libra2Coin (LBT, eight decimals). All amounts below are integer octas of disposable test LBT. Genesis funds three accounts with 100,000,000,000 each. The buyer deposits 10,000,000,000 of its funding into the Move vault. Verifier and coordinator start with one octa each. The five stores plus vault start at 300,000,000,002. The older 300-unit LAB ledger is a separate research profile. The vault is pre-funded pooled custody. Per-job reservations are durable local claims until payment or an authenticated expiration tombstone. An unspent expired claim releases its reservation without a fictitious on-chain transfer.

| Property | Native enforcement | Service enforcement |
|---|---|---|
| Domain | Chain 4 and genesis charter digest, including unique validator and participant keys | Explicit deployment digest and trusted waypoint |
| Payment | Two allowed providers, three categories, 1–10,000,000 to provider, 100,000 verification, 50,000 coordination | Exact signed terms and independently checked artifact |
| Budget | One-billion-octa permanent reserve, at most nine billion cumulative principal under every generation | 50 million pending principal, 512 intent IDs, 20 billion maximum reserved fee exposure |
| Fees | At most 200,000 gas units, unit price 100 | Reserve the full 20 million per buyer authorization or relay attempt. Count actual net fees separately. Sponsorship limited to sixteen envelopes per provider |
| Time | Ledger seconds before expiry and at most 240 seconds ahead for settlement | 1–240 seconds, existing signatures and reservations retained on uncertainty |
| Delegation | No delegate entry point | No prompt, model, MCP scope or recovery reader can increase authority |

The application uses a separately scoped Ed25519 approval over BCS of the Move Permit, with label Libra2/AgentWallet/LBT/4/1. Its ordered fields bind the charter, deployment, waypoint, buyer, service code, beneficiary, price, verifier, coordinator, fees, maximum gas cost, generation, expiry, 32-byte intent ID and 32-byte artifact commitment. Service codes 0, 1 and 2 select layout, data and audit. The label and charter commit to the policy and asset profile. The intent ID is the idempotency key. A Move table keyed by ID persists across rotation, relays, transaction hashes and sequences. A stale signature fails against the new version in ledger execution order. A committed payment survives revocation. A valid signature does not prove AI identity, human absence, physical delivery or hardware custody.

## Execution and recovery

Build with `cargo build --locked -p libra2-genesis --bin agent-wallet`. Run `wallet_drill.py` through the Genesis X lab launcher for a complete example. The operator can also use the following interface on an initialized, disposable X deployment. The trusted signer directory must be private, absolute and owned by its role.

| Command after agent-wallet | Meaning |
|---|---|
| init DIR, status DIR [ID] | Enroll the provisioned principal once, inspect budget and outstanding obligations |
| sign DIR | Read exactly one request from stdin, persist the reservation and exact signed outbox under ID.bcs before returning |
| submit DIR ID, relay WATCH FILE | Broadcast those bytes. An acknowledgement proves only admission |
| verify WATCH PIN WAYPOINT TX_HASH ID | Verify the exact executed transaction and save TX_HASH.proof without signer access |
| offline WATCH PIN WAYPOINT TX_HASH ID | Recheck an existing historical proof without a node |
| reconcile DIR ID, adopt DIR ID TX_HASH | Match all permit fields before recording one receipt. Adopt accepts an alternate sponsored envelope |
| offer DIR, sponsor PROVIDER FILE | Sign a detached permit, then let its intended provider authorize a bounded gas envelope under its own key. Initial registered generation only |
| clock DIR, cancel DIR ID | Obtain signed ledger time, then submit a zero-principal expiration tombstone. Reconcile before freeing capital |
| retry DIR ID, charge DIR TX_HASH | Controlled duplicate drill and accounting for proved failed execution |
| rotate DIR, revoke DIR, retire DIR | Administrative operations only. Advance the authorization version. Retirement requires no unresolved local claims and is irreversible |
| audit DIR PIN WAYPOINT | Read deployment, pin and seven stopped DBs. Verify historical balances, fees, committed signatures, ledger outputs and authorization changes |

A typed request example follows. The service supplies actual digests derived from verified terms.

```json
{"id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","provider":1,"service":"layout","amount":900000,"artifact":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","value":30000000,"ttl":120}
```

```mermaid
stateDiagram-v2
  [*] --> Proposed
  Proposed --> Rejected: invalid terms or poor value
  Proposed --> Reserved: approve and fsync
  Reserved --> Submitted: relay
  Submitted --> Uncertain: crash or missing evidence
  Uncertain --> Submitted: identical resubmission
  Uncertain --> Finalized: historical proof
  Submitted --> Finalized: historical proof
  Reserved --> Expired: proved tombstone
  Uncertain --> Expired: proved tombstone
  Finalized --> Applied: unique consumer insert
  Applied --> Reconciled: match signed terms and receipt
```

The wallet can reconcile settlement before consumption. The separate consumer journal remains necessary to establish application. A missing receipt, timeout, stale REST result or quorum halt never releases funds. After revocation, restore an active credential before canceling a stale reservation. If a signed administrative envelope expires before execution, this experimental CLI conservatively blocks new grants pending operator recovery. The local directory, process isolation, installed binaries and initial pins are trusted. Losing or rolling back signer storage is outside the demonstrated crash model. Identical genesis and credentials deliberately cloned onto another chain cannot be distinguished by deployment binding.

## Independent assurance

[wallet_proof.rs](../../crates/libra2-genesis/src/bin/support/wallet_proof.rs) authenticates ledger certificates from the pinned genesis waypoint across up to 512 unchanged-membership epochs. Seven equal seats have power 70 and quorum threshold 47, requiring five signatures. The verifier checks accumulator inclusion, transaction hash, signatures, success, exact Move arguments, state-change and event roots, receipt, vault and recipient primary LBT stores. It obtains net fees from authenticated FeeStatement events as gas used times price less storage refunds. Storage charges are already included. Per-transaction proof is historical, with no freshness claim about current obligations.

Full replay checks all seven independently authenticated output streams, initial sparse Merkle proofs, actual LBT primary stores, the complete mandate history, unique logical IDs, per-payer sequences, unsuccessful attempts, and conservation including paid gas. Native evidence proves the economic effect. Application signatures and independent predicates establish the separate service claim. Deployment is local software isolation on a single machine, without physical independence or hardware attestation.

### Rechecking a completed purchase

The offline audit compares the full execution receipt with the certified output. A later fetch can prove the same executed transaction at a newer checkpoint. The intent query reports the root and version of the checkpoint it actually verified. It checks expired claims against the cancellation proof in a temporary read-only verification context containing just the public deployment data and that proof. The verifier never receives a signer directory. Preserve the archived proof, pinned origin, agreement and consumer records separately from observational event logs. Times in those logs remain local observations.
