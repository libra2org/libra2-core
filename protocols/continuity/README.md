# Genesis XXII · The last invoice

**HOLD for continuous operation.** A factory can fund its last remedy before the customer disappears. The availability of a paid closer and the value of that insurance remain economic questions.

The chain-4 experiment extends the [industry study](../industry/README.md) in a separately published immutable package. It keeps seven equal AgentBFT seats, five signatures for finality, test balances only, two-office admission, consent and a single ratified succession. It does not confer membership, votes, access to a buyer key or a larger budget on a keeper. See the [ALink candidate](ALINK.md), [operator instructions](OPERATORS.md) and [local results](RESULTS.md).

## Follow one claim

~~~mermaid
sequenceDiagram
    participant K as Keeper wallet
    participant W as Customer worker
    participant M as Move market
    participant P as Prime
    participant V as Offline reader
    K->>M: bid with expiry
    W->>M: backed with commercial price and call ceiling
    M-->>W: escrow plus full contingent liability, gross consumed
    P->>M: deliver two blanks
    Note over W,P: Customer and prime disappear
    K->>M: read proof and wait for ledger maturity
    K->>M: resolve
    M-->>P: credit less office fee
    M-->>K: unique pull claim
    K->>M: collect to original address
    V->>V: check deployment, inclusion, geometry, balances and timing
~~~

AgentMarket discovers signed offers. AgentWallet displays all-in exposure and submits a specific operation through a pinned SDK. AgentMesh uses the invoice ancestry to enforce unique input consumption. AgentOrg carries root credit and spending counters over succession. AgentOps stops intake on exhaustion. AgentVerify checks native receipts with Rust and independently replays the workshop state with Python and the retained committee anchor. Go reconstructs completed rails. The second proof implementation shares the blst library with the trust environment. Every participant runs under one host administrator.

~~~mermaid
stateDiagram-v2
    [*] --> Quoted
    Quoted --> Declined
    Quoted --> Reserved: wallet binds one route and lot
    Reserved --> Uncertain: lost response
    Uncertain --> Reserved: same signed transaction confirmed
    Uncertain --> Closed: terminal proof
    Reserved --> Delivered
    Reserved --> Refunded: objective timeout
    Delivered --> Closed: verified or damaged
    Refunded --> Quoted: only unused material with fresh authority
    Closed --> Exit
    Declined --> Exit
~~~

No bridge links the bilateral books to native lots. The alternative wallet has its own lifetime budget and refuses conflicting reservations. A returned payment does not restore an already transformed bar. Bounded operation can end with an outstanding right. The unpaid control deliberately does so.

## Run on a prepared private Mac

Use the [existing private laboratory toolchain](../industry/README.md) and SDK checkouts. Set ROOT to their common parent, BIN to the native debug tools, ALINK_PY to the environment with cryptography and PyNaCl, and NODE to Node 22. Use the chain-4 AgentOps binary and blst library under V as in the preceding study. Rebuild agent-wallet here. Allow several hours for the full suite.

~~~sh
export V="$HOME/.genesis-v0.22.0"
export R="$V/runs/main"
./genesis v220-help
./genesis v220-build
./genesis v220-doctor
./genesis v220-baseline
./genesis v220-model
./genesis v220-packet
./genesis v220-operators
./genesis v220-freeze
./genesis v220-last-invoice
./genesis v220-stranger
./genesis v220-market
./genesis v220-faults
./genesis v220-interruptions
./genesis v220-quorum
./genesis v220-choice
./genesis v220-soak
./genesis v220-export
./genesis v220-transfer "$R/transfer" "$R/retained-anchor.json"
./genesis v220-rebuild
./genesis v220-audit
./genesis v220-compare
./genesis v220-economics
./genesis v220-observatory
./genesis v220-seal
./genesis v220-checksums
~~~

Use v220-all once instead of the individual steps for a fresh local run. It never publishes. Use a private root and a single fresh named child of V/runs. The launcher refuses prior version paths, symlinks and sealed writes. Keep TMPDIR and build caches outside the run. Use the STOP file under R between deployments or service/STOP to end the bounded local claims desk. Inspect a stopped run. Do not replay its execution command or substitute a fresh intent for an uncertain one.

The native cases may be selected by exact name from [the plan](plan.json). Each starts once and records its output. The audit writes missing reports only in an unsealed run. After sealing, repeat the checksums, audit and rebuild commands read-only. The observatory writes private HTML into review/index.html. Keep the complete run, home directories, endpoint records, workload seeds and any operator material out of version control.
