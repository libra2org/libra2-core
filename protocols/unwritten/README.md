# The Unwritten Order · Genesis XV

Experimental chain 4, local only. All money is disposable native LBT measured in integer test octas. This is a new immutable deployment of the integrated institutional lot contract. Historical packages and unresolved obligations remain on their original deployments.

## Reproduce

Use macOS, the pinned Rust toolchain, Node 22.16 or newer with TypeScript stripping, Python 3.12 with PyNaCl and cryptography and an SDK Python environment with PyNaCl and ecdsa. Keep matching libra2-core, libra2-python-sdk and libra2-ts-sdk checkouts side by side. Follow the [previous lab setup](../lot/README.md) for Cargo dependencies, signing Python and the loopback sandbox. Use a fresh private path outside source. The model panel uses preinstalled qwen3:0.6b and gemma4:e2b on local Ollama. Failed requests remain failed observations.

~~~sh
export V="$(mktemp -d "$HOME/unwritten.XXXXXXXX")" ROOT="$(dirname "$PWD")"
export ALINK_PY="$(command -v python3)" LIBRA2_SIGNER_PY="$ROOT/libra2-python-sdk/.venv/bin/python"
export NODE="$(command -v node)"
./genesis v150-doctor
./genesis v150-build
./genesis v150-baseline
./genesis v150-unwritten-order
./genesis v150-unwritten-order
./genesis v150-unwritten-order
./genesis v150-audit
./genesis v150-intelligence
./genesis v150-economics
./genesis v150-observatory
./genesis v150-checksums
~~~

Use v150-all once on a fresh study for this sequence plus the projections. Baseline runs a new XIV network unless GENESIS_XIV points to an existing sealed XIV study directory. Each unwritten-order call starts a new network and records one adverse, favorable or exhausted-slate case in that order. Retain failed directories for diagnosis. A final manifest protects the study against accidental reruns. Preserve a trusted copy outside the lab. Shell checksums alone do not prove provenance.

The read-only chapter commands are v150-institution, v150-treasury, v150-memory, v150-succession, v150-driver-loss, v150-new-business, v150-challenge, v150-interoperability, v150-consensus, v150-continuity, v150-break-even and v150-dissolution. Interoperability also runs three SDKs in a disposable directory. Break-even requires the simulation. The audit replays each BCS certificate without RPC. For a second stopped-database extraction use institution/replay.py with the matching private database folder and compare its verified user stream. Never publish the private study.

## Constitutional boundary

The publisher sponsors a finite capital account. Each of the eighteen roles has a distinct native address. Founder, east, west, third and fourth are separate signers. A role's commercial channel cannot become a native signer. Move checks current manager address, generation, slate, two distinct approvals, reserve and cost bound. No change of charter, vote weight, signer delegation or privilege for accumulated profits is possible. A restored founder credential is retained solely to attempt an obsolete action. The publishing and funding identities have no recovery override. The laboratory trusts initial provisioning, operator code and the common machine administrator.

Formation → active → restricted after one vote → pending after two → recovering after the first eligible claim → active successor after charter confirmation. Repeat with fresh votes. When the eligible slate is exhausted, spending remains restricted. Suspension and winding down stop new procurement. The liability check precedes dissolution pending and final distribution. Damage and a separately frozen claim have no unilateral release path. A deadline covers start of production. Failure after irreversible work can leave capital locked indefinitely.

AgentWallet 6 uses the certified Market write set. Cash includes a protected floor of 3,200,000, with initial cash of 4,000,000. Available equals cash less the floor. Cash plus frozen claims, outstanding standby escrow, production commitments and realized expenditure equals opening cash plus settled revenue. Customer deposits stay separate until settlement. Inventory is tracked in physical units with no assumed cash value. Each piece uses 21, yielding 20 and one loss. Each gas payer has a separate sponsored account. Proofs include storage refunds. The audit reconciles every version against the initial seed and claims, then compares with closing balances. Utility and possible future orders are excluded from money.

## Participants and recovery

[ALink 0.7](spec.json) specifies an opt-in local durable mailbox. Pin the waypoint, package address, profile and charter through trusted configuration before use. A signed channel response covers deployment, role, operation, request ID, argument list, context digest and value. An ID maps to one immutable decision in the local journal. The channel packet is a proposal. The native entry call and independently checked receipt are authoritative. A bid with arguments [5,210,160000,1,1] yields 800000. Run v150-interoperability to reproduce signatures, wrong-domain refusals and independent decisions in all three languages. Earlier transports retain explicit opt-in versions. No MCP or model receives native keys.

Commercial discovery is bounded to the registered directory. A customer funds its maximum price. Suppliers quote based on remaining stock and digital capability. A buyer ranks offers and the manager quotes within the customer's signed ceiling. Reservation checks owner, stock revision, payment and limits. Delivery combines cutting with a shortest-processing-time schedule for the third order. The participant verifies exact durations and applies the resulting schedule in a private SQLite queue, keyed by request and task. The public record contains a signed consumer statement and native consumption. Physical manufacturing is outside the evidence boundary.

The gateway publishes availability. The driver releases initial requests and the coordinator confirms sourcing. The separate nontrading supervisor removes all three processes, founder and primary reviewer, starts candidates and injects network outages. Each candidate starts from its own credentials with no predecessor journal. Both verify the certified checkpoint and the store's signed statement. The successor confirms the storage service against the same digest. The original job may use a replacement reviewer at the published rate only if the extra fee fits. AgentVerify allows twelve seconds for a contradictory independent review. An objective Move check selects the correct verdict and redirects the contracted fee. Failure to verify or a missing required objection leaves payment unavailable. One relay deliberately exits without reading its settlement response. The store finds the committed transaction from a checkpoint, account and sequence and verifies the native proof. A read-only observer checks the entire public state sequence. Mailbox omissions can stall progress.

## Operator handoff

Run Python on topology.py with a deployment evidence directory to export public role assignments, addresses and trust information. Provision keys on each operator's own host using the existing [signed manifests](../independent/operators.py). Copy only authenticated public records over private authenticated links. Give each operator its own local validator endpoint, pinned trust root and read-only replica of the public archive. Allow each participant to append only its own mailbox. The auditor needs public proofs and the anchor. Never copy signer directories. The supervisor requires a separate out-of-band fault channel. Use the optional --claims file to check a role-indexed object with host, admin, custody and pin per role. Independent evidence of hardware custody, measured software, administrator identity, clocks and machine separation is still required. This is a topology and preflight tool. The executable transport binds to loopback.

## Evidence and limitations

Memory separates certified state, signed assertions and estimates. Records include provenance, revision, source, classification, scope and retention. Incomplete evidence fails closed. The policy in topology.py lists permitted actions for each evidence subset. No private reasoning is required. The role services use a common Python native transaction adapter and shared disk with separate signer directories. SDK decision functions are independent. This does not establish three separate full native wallet implementations, open Internet discovery or third-party qualification.

See [preregistration](register.md). Histories are counterfactual. Each has 100 periods, 36 matched arms and a management-failure-free shadow. Prices, survival hazards, reconstruction delay, standby benefits and comparative technology costs are assumptions. Native marginal costs use eight observed operations per sale. The replicated reference costs 15 thousand per agreement. Equal-price equivalence is asserted on every paired path. The signed method has credit exposure. Only earned money finances later purchases. The retrospective reference alone sees realized shocks. Model evaluation is advisory. Measurement excludes host opportunity costs, energy and staff time. No claim of production readiness, complete security or broad economic superiority follows.
