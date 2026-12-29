# Genesis XII · AgentOrg

Can an organization pay an old obligation and win new work after losing its founder? This local experiment creates the organization **after** genesis, removes two validators and the founding planner, changes management, and reconciles signed sales against stopped databases. All assets are valueless test LBT octas. No production endpoint, permanent service, faucet or public endpoint is needed.

## Reproduce

Use a disposable macOS account with sandbox-exec, the Core build prerequisites and pinned Rust, Python 3.12, Node 22.16, and adjacent checkouts named libra2-python-sdk, libra2-ts-sdk and libra2-docs. Use their Genesis XII revisions. From the Core root in a fresh virtual environment install the Python SDK dependencies and `pip install -r protocols/sovereign/requirements.txt ecdsa`. The signer loads the sibling SDK. Use ALINK_PY and LIBRA2_SIGNER_PY for separate interpreters. Use pnpm with the Docs lockfile for the handbook. Keep the test root private. Use a new path for every independent repetition.

```sh
export LIBRA2_STUDY_DIR="$(mktemp -d "$HOME/agentorg.XXXXXXXX")"
./genesis v120-doctor
./genesis v120-build
./genesis v120-baseline
./genesis v120-founder-loss
./genesis v120-audit
./genesis v120-ai
./genesis v120-economics
./genesis v120-observatory
./genesis v120-docs
./genesis v120-checksums
./genesis v120-cleanup
```

The default study root is ~/.libra2-institution. Its private directory contains disposable secrets and databases. Never publish that directory. Store independent copies of pin.json and the waypoint before relying on the audit. The driver and OS administrator are trusted for provisioning. A process boundary is insufficient evidence of independent ownership.

All commands below have prefix `./genesis v120-`. A missing prerequisite, violation or incomplete proof returns a nonzero exit. The main output directory is runs/main under the study root. The file cooperative points to an experiment directory there. Preserve failed runs. Inspect process logs privately. Native work is loopback only.

| Command | Requirements and evidence |
| --- | --- |
| doctor, build | Check platform, peer sources and runtimes. Build native binaries and the independent Rust protocol tool. |
| baseline | After build, exercise XI quote interoperability, custody and founder loss in runs/baseline. |
| org, charter, membership, treasury, delegation, concurrency, wallet | After build, run the integrated experiment once or reconcile its existing history. Inspect charter, outstanding, treasury, final and reconciliation JSON. |
| alink, interoperability, market, earned-capital | Same chain. Inspect orders, their signed steps, layouts, consumers and supplier receipts. |
| abft, fairness, operators | Same chain. Read reconstruction, reconciliation.fairness and operators. Quorum Store authors are excluded from customer counts. |
| succession, founder-loss, new-customer, recovery, dissolution | Same chain. Inspect events, outcome, native and verified-users. A repeated command does not create an independent observation. |
| audit | Reopen all stopped databases, reproduce schedules, reconcile fees and signed effects, test tampering. Requires private local state. |
| ai | Exercise an existing local qwen3:0.6b endpoint at 127.0.0.1 port 11434. Unavailable models yield deterministic fallback in planner.json. Enable LIBRA2_LOCAL_AI=1 before the native run to request advice on a mandatory two-bid purchase. No downloads. |
| economics | Simulate matched demand histories using planner.json when present. See economics.json and the [register](registry.md). Utility is separate from LBT. |
| benchmark | Separately run the 28-deployment screen under runs/replication. Requires build and substantial resources. Inspect factorial.json and checked.json. Use --report to recheck retained cells. Any failed cell fails qualification. |
| observatory | After the integrated run, open observatory.html locally. No server is started. |
| docs | Run the handbook checks and compare pinned sources against Core. |
| checksums | After audit, seal the main result tree or verify its existing checksum file. Use a new study for changes. |
| cleanup | Request cooperative cancellation of this study's active experiments. Wait for active markers to clear. Retains evidence and keys. |

## Authority and accounting

The immutable [Move package](coop/sources/agent_org.move) stores an Institution under the creator address. The address is stable. Possession of the founder key gives no direct access to either coin container. A separate publisher, unique for each chain, binds calls to the deployment. The charter digest binds the deployment, seven roles, duration, operating limit and approval policy. This profile fixes one asset, a 128-job history and seven slots. It does not interpret arbitrary legal text.

The controller proposes a single numbered, expiring motion. A different guardian ratifies after a ledger-time delay. An appointment, retirement, amendment, suspension, resumption, winding down or distribution advances the generation. A stale delegation cannot reserve. Previously authorized work survives. A controller cannot replace itself or the guardian. Both offices must remain available for succession. Lost control keys, expired management and quarantined obligations can permanently prevent distribution. This favors preserving exposure over releasing disputed funds.

The founder contributes 11, of which 10 are protected. All procurement must use verified sales income. A controller grants a named procurement agent one purpose, beneficiary, single and cumulative limit, generation and expiry. Reserves consume a single shared budget and available earnings atomically. Verification binds a result digest. Large payments require additional approval. A controller approves verifier compensation. Any relay can settle an authorized job once. Buyers pay only an exact verified order. Dissolution requires zero open obligations and returns the residual to the original contributor. A returning founder has no automatic control of management.

The disposable setup uses chain 4, seven equal seats and experimental E2P1C1. Only this profile disables validator fee distribution to prevent fee-driven changes to voting power. The test sponsor funds separate gas accounts. The reconciliation reports every charge, including setup and rejected calls, separately from commercial margins. Do not infer sustainable operation from gross sales.

## Protocol and trust boundaries

[ALink 0.4](spec.json) defines a bounded, ordered eight-method local profile. A private mailbox stores a key, an owner-installed grant and durable request or response digests. A client issues a signed request. A gateway verifies its grant and signs the complete response. The client checks the signature and prior cursor before accepting. Grants bind the peer pair, deployment, generation, order, expiry, terms, artifact and exact price. The raw transaction hash is persisted before the induced response loss. A replacement process reconciles using a second validator. The same gateway mailbox is required. No key is sent over ALink. MCP remains proposal-only.

For the full receipt-loss matrix, set `LIBRA2_RECOVERY_MATRIX=1` before the first `./genesis v120-founder-loss` in a fresh study. This keeps procurement on the first post-succession order and drops the payment response for all nine pairs. After six steps, a fresh process replays the signed journal. Python and Rust exchange gateway implementations with the same protected mailbox. TypeScript restarts with its own DER mailbox. The driver checks a different validator by the pre-recorded transaction hash. The original gateway must reproduce all eight responses. The audit binds a failed duplicate to the original payer, next sequence, method and identical arguments in the certified history. Routes and process failures are observations of the driver. This fault injection spends extra test gas.

Three language implementations handle both roles. The driver supplies the journal and coordinates an isolated Python economic signer for every language pair. This demonstrates signed conversations attached to native payments, not independent full-node clients in each SDK. No general remote transport, subscription protocol, arbitrary service catalog, hardware custody or independent operator attestation is qualified. The local market uses one cut-stock workload, synthetic bids and a scripted fault schedule. A solver proposes a layout. A separate checker checks the multiset, bounds and minimum bin count. The consumer installs it under a unique job ID in SQLite.

The Rust reader checks signed epoch transitions, transaction inclusion, block events, fee events and user signatures. A separate Python implementation reconstructs bounded training windows and proposer slots. The verifier also compares order digests, payloads, layout feasibility and consumer state. Local files still require a trusted anchor and protected storage. Replaying co-located evidence is not an external audit. Measured inclusion delays include polling. Missing demand, deliberate censorship and production congestion are outside the sample.

## Compatibility

XI commands, the default consensus policy, ALink 0.2 reference messages and 0.3 quote services keep their original semantics. No in-place migration of a live ledger or historical grant is supported. Use a new private deployment, new identities and an explicit 0.4 grant. An older signed envelope cannot be used to authorize a 0.4 payment. Keep earlier evidence roots read-only.
