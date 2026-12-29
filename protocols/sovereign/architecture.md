# Libra2 Genesis X architecture

An intelligence may change its plan. Only a validated mandate can change who may spend. Native agreement decides the recorded order, execution determines asset effects and the consumer checks whether the delivered work has value. Increased wealth, intelligence and copies of a process cannot increase a Genesis X validator's voting weight.

## Seven layers

| Layer | Authority, interface and failure behavior | Version boundary |
|---|---|---|
| Identity and admission | Pinned Ed25519 transport principals, a separate economic signer, separate transaction accounts and seven distinct consensus credentials. Unknown aliases, changed rosters and duplicate identities fail admission | Re-enroll a new deployment. Native mandate rotation preserves the vault and occupied intent IDs |
| [AgentBFT](abft.md) | Epoch configuration and authenticated closed history determine proposer eligibility. Local pulls may adapt. Insufficient quorum halts progress | V4 JolteonV2 carries AgentBftV1. Rotate policies only through agreed state |
| [Native assets](../../libra2-move/framework/libra2-framework/sources/agent_wallet.move) | Transaction validation, Move permits, replay protection, bounded LBT vault, fees and deposits. A failed transaction may still consume gas | Explicit chain-4 laboratory genesis with a mandate. Historic synthetic profiles retain their own rules |
| [AgentWallet](wallet.md) | Service validates exact typed work and signatures. Rust persists reservations and signed envelopes before submission. Unknown settlement keeps funds encumbered | Signed permit label, charter, generation and expiry. No raw signing tool |
| [ALink](../alink/docs/v2.md) | AgentLink authenticates requests, quotes and deliveries. AssetLink exposes only installed, allowed operations. A lost response carries no settlement information | 0.2.0 has its own state and envelope. 0.1.0 remains separately callable |
| [Services](services.py) | Buyer, competing providers, verifier, coordinator, successor and recovery reader perform signed work. The [allocation experiment](allocation.md) selects among valid submissions | Service and artifact digests pin semantics. New capabilities need admission |
| [Independent verification](audit.py) | The Rust evidence reader authenticates ledger writes. A separate replay binds signed service inputs, proofs and unique consumer rows. A mismatch blocks acceptance | Pinned origin and verifier. Proofs remain meaningful after later transfers |

```mermaid
flowchart LR
  A[Planner A] --> E[ALink gateway E]
  E --> B[Providers B and C]
  B --> D[Result verifier D]
  D --> W[Isolated AgentWallet]
  A --> W
  W --> O[Durable signed outbox]
  O --> Q[Mempool and Quorum Store]
  Q --> V[ABFT proposer and Libra2BFT ordering]
  V --> M[Native Move execution]
  M --> L[Certified executed ledger]
  L --> G[Independent proof reader G]
  E --> F[Successor F]
  O --> F
  G --> F
  F --> U[Idempotent consumer]
```

## One intent from work request to finality

[Operator roles](operator_x.py) connect to private authenticated loopback HTTP endpoints. Each service request is a distinct JSON-RPC envelope with a short expiry, nonce and signature. The public roster and authorization boundaries are provisioned by a trusted launcher. The buyer requests quotes from competing providers, compares an explicit local opportunity cost, accepts one quote and checks the delivered artifact. A full-height strip plan must conserve stock and include every strip exactly once. A data processor counts a histogram and a separate verifier recomputes each count. An audit provider identifies invalid arithmetic claims and the verifier checks the inverse relation. Verification is priced separately from consensus.

The six-order recovery fixture uses a fixed test tariff and scoped job indices. One spare-capacity request runs locally. Provider B is cheaper for layout and data processing. C is cheaper for auditing. Discovery, comparison, computation, acceptance and signature verification run in separate processes. The fixture does not demonstrate an open market, an autonomous change of mandate or AI-only identity attestation. The [allocation study](allocation.md) separately tests competing strategies, a fixed cutoff, a learned score, scarce slots and deterministic fallback.

A proof-carrying intent is a set of bound objects, not a bearer capability. The transport request, service terms, signed economic permit, transaction envelope and receipt have separate identities.

* The logical ID hashes the application domain, pinned deployment and job index. Buyer, supplier and verifier each sign the same canonical delivery record under a domain-separated identity. This binds the quote, job, price and artifact. The wallet verifies each against the roster and rechecks the objective predicate. The Rust permit contains the digest of these terms. [Canonical JSON](../alink/alink/codec.py) excludes floating-point amounts and ambiguous object keys.
* The [permit](../../crates/libra2-genesis/src/bin/agent-wallet.rs) uses BCS and a domain label. It binds charter, deployment, origin waypoint, parties, service, amount, fee ceiling, generation, expiry, ID and artifact. Chain 4 and LBT are fixed by this profile. The charter commits the distinct seats and principals. Recovery permits retransmission of the same signed economic instruction. It does not authorize new terms. Gas sponsorship can change an outer envelope without reopening a spent ID.
* The [VM filter](../../libra2-move/libra2-vm/src/libra2_vm.rs) checks the lab route and transaction form. Move verifies the live mandate and economic signature, applies native deposits and writes a receipt in one execution. A validator vote cannot change a valid Move output. A gas payer cannot substitute its own beneficiary. A receipt resource may be overwritten later. The historical transaction output and its authenticated write hash identify the original effect.
* [Independent evidence](../../crates/libra2-genesis/src/bin/support/wallet_proof.rs) starts from the trusted waypoint, verifies epoch transitions, the seven-seat roster, signed ledger, inclusion, status, event and state-change hashes, permit, replay counts and exact balances. One payment proof establishes that write. A complete scan reconciles uniqueness, administrative changes and all payer sequences. Off-chain signatures and the consumer row are checked separately.

## Recovery

```mermaid
sequenceDiagram
  participant A as Original planner
  participant W as Wallet
  participant E as ALink gateway
  participant N as Native committee
  participant F as Successor
  participant G as Proof reader
  A->>W: Signed verified job
  W->>W: Reserve funds and persist envelope
  W->>E: Recoverable terms and hash
  W->>N: Submit
  N--xW: Suppress acknowledgement
  Note over A,E: Original planner, gateway and wallet stop
  Note over N: 4 and 3 cannot each reach 47 power
  Note over N: Restoring 5 seats permits progress
  F->>E: Query commitment by intent ID
  G->>N: Obtain historical proof
  G->>F: Proof and claimed receipt
  F->>F: Verify against independent pins
  F->>W: Reconcile the exact commitment
  Note over F,G: Consumer applies once by unique intent ID
```

The [supervisor](vanish.py) controls process lifetimes and fault injection. It stops and restarts the same seven stores under network rules. An already committed prefix can still synchronize after a split. Measure a stable boundary after draining in-flight traffic. Compare each partition's progression and later prove all seven economic histories against their own signed tips. A five-second flat observation alone is insufficient evidence of safety. This is a single-host experiment.

Run `./genesis v100-intent` to recheck the completed drill and display the authorized principal, signed envelope, observed submission, certified block and economic effect. Add an intent ID to select one. [Projection rules](intent.py) name the evidence required for each transition. Signed terms allow preparation and authorization. Durable outbox creation establishes reservation. Admission, ordering and execution alone cannot release principal. A historical proof can establish finalized execution even when intermediate messages were lost. Missing proof leaves the reservation uncertain. A verified expiry tombstone ends an unpaid claim. This differs from a refund transfer. A later delivery dispute does not undo a transfer. Final consumer application and reconciled accounting require independent records. The query is an offline reconstruction, not a live permission to act.

The [drill](vanish.py) includes an unseen finalized payment, a signed but unsent request, a pending mempool entry during a cut that finalizes in recovery, corrupted evidence, a separate successful purchase while the affected claim remains held, an unpaid expiry and an attempted duplicate with a different transaction hash. These conditions can overlap. A local SQLite primary key is the application effect boundary. Physical machinery would need its own durable fencing and confirmation.
