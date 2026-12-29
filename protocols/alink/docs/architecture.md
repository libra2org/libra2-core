# Libra2 architecture · AgentBFT and ALink

AgentBFT (ABFT) is the name of Libra2’s agent consensus architecture. It extends the existing Libra2BFT engine with bounded intelligence at the proposer. The first implementation retains the established voting protocol, commit rules and executed-ledger proofs. The native scheduling experiment requires explicit lab activation.

ALink is the external application interface. AgentLink carries identity and messages. AssetLink carries economic intents and receipts. An application does not need to become a validator to use either profile.

```mermaid
flowchart TD
  A[Agent runtime] -->|Signed request| L[ALink]
  B[Application or MCP tool] -->|Read or propose| L
  L --> I[AgentLink identity and mailbox]
  L --> W[AssetLink and AgentWallet]
  W -->|Synthetic purchase| Q[Local lab receipts]
  W -->|Authorized relay reference| R[Genesis IX signed outbox]
  R --> N[Local Libra2 API]
  N --> M[Mempool and Quorum Store]
  M --> P[AgentBFT proposer]
  X[Bounded polling policy] --> P
  P --> C[Libra2BFT ordering]
  C --> V[VM and Move execution]
  V --> F[Executed ledger proof]
  F --> O[Independent native verifier]
  L -->|native.verify| O
```

For the **Genesis X** path see the [current architecture](../../sovereign/architecture.md). ALink 0.2.0 adds authenticated marketplace requests. A scoped wallet service can bind a signed delivery to an on-chain native LBT permit. A distinct watch-only client proves the historical write. The following pilot and synthetic examples remain compatible.

### Which decision belongs where?

| Decision | Enforced by | What cannot substitute |
|---|---|---|
| Who can request an operation | Pinned identity and method-specific proof | A message, model output or an MCP prompt |
| What the buyer may buy | AgentWallet mandate, budget and durable outbox | A fee payer or application |
| Whether a native submitter can spend | Existing native authorizations, VM and Move | An ALink envelope |
| How long to poll on an idle branch | Opt-in AgentBFT validator-local estimator | No shared agreement on the estimate is required |
| Who can lead or vote | Existing epoch configuration, proposer election and Safety Rules | Model scores, wealth in the lab or alias count |
| Which native write is final | Authenticated ledger proof and execution verification | A 202 response, local receipt or model prediction |

### Native consensus path

The [genesis default](../../../types/src/on_chain_config/consensus_config.rs) enables JolteonV2, Quorum Store, order votes and decoupled execution. Inspect the actual epoch before interpreting a trace. [Epoch management](../../../consensus/src/epoch_manager.rs) selects the configured election. [ABFT V1](../../sovereign/abft.md) requires the V4 JolteonV2 lab profile, matching waypoint and a complete closed checkpoint after bootstrap. Missing inputs stop participation. The [proposal generator](../../../consensus/src/liveness/proposal_generator.rs) obtains the payload. [Round management](../../../consensus/src/round_manager.rs) and Safety Rules process votes. The [commit pipeline](../../../consensus/src/pipeline/buffer_manager.rs) signs the executed ledger information and persists the commit proof. Ordering and execution are separate events.

The Genesis lab pins seven equal seats of power ten with a threshold of 47. Five different seats suffice. Four do not. The ordinary framework retains its own stake rules. The lab’s equal voting power, local software identities and loopback processes establish neither permissionless Sybil resistance nor independent operators.

### Native pilot

Build with `cargo build --locked -p libra2-node --features agent-bft-lab`. Supply `LIBRA2_AGENTBFT_LAB_WAYPOINT` to each experimental validator at process startup with its exact genesis waypoint. The database chain ID must be 4. Legacy networks use stock polling without those conditions. An explicitly activated V1 network also requires those credentials for validator participation. No feature is enabled by default.

The [AgentBFT controller](../../../consensus/src/agent_bft.rs) tracks empty results among eight full-budget observations on an idle branch. Seven or eight empty results allow a 25% shorter poll, with a full-budget probe at least every fourth eligible pull. Short pulls do not provide training labels. Busy branches, stale history, unsupported budgets or an interrupted full probe reset or bypass the estimator. The controller has no file, network, voter, signature or treasury API. No model call blocks a vote. The estimator does not replace the historical leader election or depend on the older optional TinyMLP.

Run `cargo test --locked -p libra2-consensus --features agent-bft-lab --lib agent_bft`. A separate narrow test is `rustc --edition=2021 --test consensus/src/agent_bft.rs -o /tmp/abft-tests && /tmp/abft-tests`. Test the integrated binary on fresh local deployments before claiming a performance benefit. Compare matched workloads with and without the feature and record stock and selected budgets, empty polls, finality delay, fairness, failed rounds and resource costs. Check recovery and the five-versus-four partition. The standalone policy test cannot qualify native deployment.

### Receipts and recovery

```mermaid
sequenceDiagram
  participant App
  participant Agent
  participant Wallet
  participant Lab
  App->>Wallet: Prepare exact layout terms
  Wallet-->>App: Intent ID, scope and expiry
  Agent->>Agent: Check terms against its own mandate
  Agent->>Wallet: Sign commitment to intent ID
  Wallet->>Wallet: Verify principal and persist locked outbox
  Wallet->>Lab: Request signatures on one statement
  alt Sufficient distinct votes
    Lab-->>Wallet: Certificate
    Wallet-->>Agent: Persisted lab receipt
  else Missing evidence
    Wallet-->>Agent: Locked, recover same intent
  end
```

The Python lab runs seven local signing fixtures on a trusted host. Its certificate is a test object. The independent JavaScript verifier checks the signatures, while the Python ledger verifier also checks transitions and parent links. Unavailable or mismatched seat credentials are excluded without changing the threshold. The lab exercise removes three credentials, observes a lock, restores one and recovers the same receipt. No lab vote is submitted as a native validator vote. The [native observation and relay path](protocol.md#native-adapter) keeps these trust domains separate.

### Remaining qualification

Distributed mailbox transport, independent hardware-backed agent signers, unbiased learned proposer elections, general native LBT spending, remote attestation and live qualification of the native proof adapter require further work. Do not infer those properties from the local adapter. Preserve the original controls for comparison.
