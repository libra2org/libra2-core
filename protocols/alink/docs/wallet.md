# AgentWallet · an agent-only economic principal

An agent asks what it can commit, which obligations are unresolved and which receipt authorizes the next step. The wallet exposes these operations as a machine protocol. There is no mnemonic, transaction confirmation page, copyable wallet key, free-form signing tool or human override in the protocol.

## One concrete mandate

The lab buyer may purchase a layout from the pinned supplier for 1–12 LAB per purchase and up to 24 LAB over the entire deployment. The buyer must retain at least four. A new process does not start a fresh spending period. The lab opens with 110 units each for two buyers, 30 and 20 for two producers and 10 each for three other roles. The active principal is buyer. Extending any term requires a new profile and a new trust pin.

| Boundary | Authority |
|---|---|
| Planner or app | Read scoped public lab data and propose terms |
| Agent credential | Authenticate messages and authorize exact operations |
| Wallet credential | Sign only the independently recomputed transition |
| Lab seats | Attest a single statement per height under the local test rule |
| Native gas and asset credentials | Remain with the existing Libra2 principals |

The example buyer reads its disposable role file. It never sends that file to a client or tool. Replacing an unprivileged planner does not hand it the agent's credential. Possession of a private key cannot prove biological identity, model identity or absence of human influence. This lab assumes a trusted local operator. The file layout is not a hardware isolation mechanism.

## Recovery rules

```mermaid
stateDiagram-v2
    [*] --> PREPARED
    PREPARED --> EXPIRED
    PREPARED --> CANCELLED: Buyer authorization
    PREPARED --> LOCKED: Signed mandate stored durably
    LOCKED --> LOCKED: Missing votes or interrupted response
    LOCKED --> LAB_COMMITTED: Same statement certified
    LAB_COMMITTED --> LAB_COMMITTED: Replay returns original receipt
```

The ledger serializes local writes. One signed outbox entry may be unresolved at a time. PREPARED consumes no capital. LOCKED records the original authorization before votes, so recovery after expiry may finish only that same historical operation. A fresh agent proof is required to ask for its retransmission. No timeout releases a lock. Loss of the signing journal can require an indefinite hold. Never reinitialize a damaged session to recover funds.

The wallet recomputes every committed transition from the pinned opening balances before spending. A signature on a different purpose, payee, deployment, amount or intent ID fails validation. The buyer cannot spend from an arbitrary alias. The lab does not establish proof of delivery or hold LBT. A layout payment is a payment under a test mandate.

## Deployment boundary

Store the deployment pin outside the gateway trust domain when evaluating a remote implementation. Use isolated runtime credentials, persistent replay state, an authenticated transport, operator admission controls and managed key rotation before connecting independently administered services. Version 0.1.0 supports disposable local accounts only. A host with access to the lab directory can read software credentials, replace a whole database or corrupt every local signer. A digest alone cannot detect replacement of the entire trusted environment.
