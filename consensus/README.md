---
id: consensus
title: AgentBFT (ABFT) consensus
custom_edit_url: https://github.com/libra2org/libra2-core/edit/main/consensus/README.md
---


# AgentBFT (ABFT)

AgentBFT is Libra2's agent consensus architecture. It separates the decisions a validator can optimize locally from the decisions that all validators must verify. The [V1 profile](../protocols/sovereign/abft.md) adds a deterministic election from the last closed epoch and an optional local adaptive payload polling policy to the Libra2BFT engine. ABFT here means **AgentBFT**. The protocol retains its partial synchrony assumptions.

## Decisions that affect an asset

1. An agent authorizes a transaction within its wallet mandate. Admission and signatures are checked on the native path. Applications can connect through [ALink](../protocols/alink/README.md).
2. The elected proposer obtains a payload. The [AgentBFT controller](src/agent_bft.rs) can shorten an idle poll at the [proposal generator](src/liveness/proposal_generator.rs). Each validator uses its own observations. Its estimate never enters the wire format.
3. The [round manager](src/round_manager.rs) and Safety Rules apply the epoch's proposal and voting rules. Libra2BFT is a variant of [Jolteon](https://arxiv.org/abs/2106.10362). The [genesis configuration](../types/src/on_chain_config/consensus_config.rs) selects JolteonV2. Inspect the deployed epoch configuration for the active settings.
4. Execution applies the VM and Move rules to the ordered transactions. The [commit pipeline](src/pipeline/buffer_manager.rs) handles executed ledger commitments. Clients must verify authenticated ledger information against a trusted checkpoint, transaction inclusion and the execution outcome. A proposal, order vote, submission response or ALink lab receipt alone cannot establish an asset transfer.

## Authority and fault model

The native validator set and voting power come from epoch state. For 3f + 1 units of voting power the quorum is 2f + 1, assuming at most f Byzantine power. Liveness assumes eventual timely communication among honest validators. The seven equal-power Genesis lab uses 70 total power and a 47 threshold, so five seats can form a quorum and four cannot. ALink agents and wallet holders get no validator privileges from the protocol.

## Reproduce the proposer experiment

Use the [architecture and activation guide](../protocols/alink/docs/architecture.md#native-pilot) for build flags, deployment pinning and test commands. The feature is off by default. The estimator uses only full-budget polls and periodically returns to the original budget. It has no access to vote keys, account balances or policy configuration for the ledger. For a seven-node test with actual committed transactions see [the experimental setup](../protocols/sovereign/README.md). The native comparator uses the original reputation election with stock polling. No performance advantage is presumed.

## Implementation Details

The consensus component is mostly implemented in the [Actor](https://en.wikipedia.org/wiki/Actor_model) programming model &mdash; i.e., it uses message-passing to communicate between different subcomponents with the [tokio](https://tokio.rs/) framework used as the task runtime. The primary exception to the actor model (as it is accessed in parallel by several subcomponents) is the consensus data structure *BlockStore* which manages the blocks, execution, quorum certificates, and other shared data structures. The major subcomponents in the consensus component are:

* **PayloadClient** is the interface to the mempool component and supports the pulling of transactions as well as removing committed transactions. A proposer uses on-demand pull transactions from mempool to form a proposal block.
* **StateComputer** is the interface for accessing the execution component. It can execute blocks, commit blocks, and can synchronize state.
* **BlockStore** maintains the tree of proposal blocks, block execution, votes, quorum certificates, and persistent storage. It is responsible for maintaining the consistency of the combination of these data structures and can be concurrently accessed by other subcomponents.
* **RoundManager** is responsible for processing the individual events (e.g., process_new_round, process_proposal, process_vote). It exposes the async processing functions for each event type and drives the protocol.
* **RoundState** is responsible for the liveness of the consensus protocol. It changes rounds due to timeout certificates or quorum certificates and proposes blocks when it is the proposer for the current round.
* **SafetyRules** is responsible for the safety of the consensus protocol. It processes quorum certificates and LedgerInfo to learn about new commits and guarantees that the two voting rules are followed &mdash; even in the case of restart (since all safety data is persisted to local storage).

All consensus messages are signed by their creators and verified by their receivers. Message verification occurs closest to the network layer to avoid invalid or unnecessary data from entering the consensus protocol.

## How is this module organized?

    consensus
    ├── src
    │   ├── block_storage          # In-memory storage of blocks and related data structures
    │   ├── consensusdb            # Database interaction to persist consensus data for safety and liveness
    │   ├── liveness               # RoundState, proposer, and other liveness related code
    │   └── test_utils             # Mock implementations that are used for testing only
    ├── consensus-types            # Consensus data types (i.e. quorum certificates)
    └── safety-rules               # Safety (voting) rules
