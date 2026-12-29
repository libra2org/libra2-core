# AgentBFT V1 · certified scheduling and local polling

AgentBFT (ABFT) is the agent consensus architecture. V1 changes the eligible proposer inside the native Libra2BFT round manager. Separately, it can reduce payload polling time. It retains the JolteonV2 agreement engine, quorum store, order votes, decoupled execution, Safety Rules and executed ledger proofs. No neural inference, allocation ranking or wallet credential signs votes.

## Activation and upgrade

The [configuration](../../types/src/on_chain_config/consensus_config.rs) appends AgentBftV1 to ProposerElectionType. Legacy BCS discriminants 0 through 3 keep their meanings. The inner modes encode in the order below. The normal genesis default remains LeaderReputation. No consensus state or existing chain is migrated by installing this release.

The [X builder](../../crates/libra2-genesis/src/bin/support/agent_market.rs) uses evolution setup-x DIR MODE, seven equal-power validators, chain 4 and a 45-second epoch. The genesis consensus payload is V4, JolteonV2, Quorum Store on and order votes on. The signed genesis waypoint commits to the chosen mode. Each local node also requires the agent-bft-lab build feature and a matching LIBRA2_AGENTBFT_LAB_WAYPOINT. A missing feature, wrong activation, unexpected membership or power or missing proof stops participation on this lab profile. There is no per-validator election fallback. Use the original chain data or a verified restore with its complete closed epoch. An old reader cannot interpret an appended enum variant. All participants must support the mode before deployment. Retire a lab by settling or quarantining outstanding work, stopping the nodes, preserving proofs and creating a new deployment for changed assumptions.

| Mode | Election | Local model |
|---|---|---|
| native | Stock genesis reputation | Off |
| reputation | Same stock reputation | Idle poller |
| rotation | Existing rotation, one round per proposer | Off |
| fixed | Epoch-shifted permutation | Off |
| adaptive | Ranked permutation with two bonus slots | Idle poller |
| explore | As adaptive, rotating the second bonus among the other ranks | Idle poller |
| inverted | Low score first, degraded-policy stress test | Idle poller |

## A common input and a bounded decision

[EpochManager](../../consensus/src/epoch_manager.rs) installs a single [schedule](../../consensus/src/liveness/agent_election.rs) for each active epoch. The roster is the validator verifier's ordered addresses. Its total power is 70 and the threshold is 47. The admissible set stays seven seats of ten. Four seats have 40, five have 50. Membership, stake and epoch changes still come from native state. A second alias, additional money or faster hardware confers no new seat in this profile.

At epochs 1 and 2 the specified sample is empty. Starting at epoch e greater than 2, read the epoch-ending ledger infos for e−2 and e−1 from locally authenticated synchronized storage. Verify the e−1 close against the prior validator set, require the next epoch state to match e and check the accumulator root. From that checkpoint walk at most 64 consecutive committed block intervals backwards, stopping at the prior boundary. For each block require a transaction proof at the first version against the checkpoint, the exact NewBlockEvent key and bytes in the authenticated event vector, consecutive heights and the correct epoch. A proposal counts once for its author. Translate reported failed proposer indices via the previous roster. Ignore departed validators. A malformed interval, missing votes for the checkpoint, malformed index or inaccessible proof fails the activation. The local verified DB, start roster and extent index remain trust anchors. Reported missed authors are bounded protocol observations, not a complete model of network faults.

For successes s and missed opportunities m, train the Beta(1,1) Bernoulli estimate by counting committed samples. Score with floor division of 65536 × (s+1) by s+m+2. With 64 events and at most 1024 misses per event the arithmetic fits u32. Higher scores lead except in the inverted stress mode. Order ties cyclically starting at epoch modulo seven. Round 1 starts each sequence. For the first seven slots of each nine, visit every rank in order. Select rank 0 in slot eight and rank 1 in slot nine. Exploration instead selects rank 2 plus the zero-based cycle number modulo five in slot nine. Across a fixed epoch this gives every member at least one and at most two opportunities per aligned nine rounds. Every eligible member has at most eight intervening unselected rounds within the epoch. Epoch boundaries can change ordering. This is an opportunity guarantee, not equal success, equal transaction inclusion or censorship resistance. The feedback loop can favor successful incumbents. Cold starts, short epochs and correlated faults can hurt performance.

## Local intelligence and native finality

The [poller](../../consensus/src/agent_bft.rs) learns the probability of empty pulls from the last eight successful full-budget idle samples. Seven empty observations permit shortening a supported 120–1000 ms poll by one quarter. At least one in four eligible probes retains the full budget. The [generator](../../consensus/src/liveness/proposal_generator.rs) disables shortening under backpressure, pending data or changed caps. Busy, expired or interrupted samples revert to regular polling. The model does no I/O and never waits on another service. Shortened observations are censored. It does not reorder batches. The older TinyMLP remains optional telemetry. The two estimators have no control over each other's outputs.

[RoundManager](../../consensus/src/round_manager.rs) uses the elected identity for proposal eligibility and vote routing. The equivocation guard, membership checks, quorum certificates, timeout processing, persistent [Safety Rules](../../consensus/safety-rules/) and locking conditions remain in the original implementation. Order votes can certify ordering before the executed ledger result is available. The [pipeline](../../consensus/src/pipeline/buffer_manager.rs) commits executed ledger information. The wallet checks the certified LedgerInfo, transaction and actual writes. A quorum certificate on a proposal, mempool acknowledgement and poll result each have weaker meanings.

The ABFT_V1 logs record inputs, rank and elapsed checkpoint processing time, including I/O. ABFT_ROUND records local proposer observations. ABFT_PULL records budget and occupancy. These logs are diagnostic only. Attribution of a payment to a block uses the verified event and version range in the offline audit. No claim is made that all wire votes were captured. The fault model assumes less than one third Byzantine voting power and eventual timely communication for progress. Seven simultaneously mistaken planners have no ability to reduce that threshold.
