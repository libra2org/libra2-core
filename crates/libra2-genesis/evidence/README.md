# Libra2 0.6.0 experimental execution profile

This opt-in profile runs synthetic orders on local chain 4. It gives the planner no money, keys, clock, vote or unilateral right to assert an effect. The previous operator domain, deployment anchors, Move ABI, validator threshold and historical verifier stay separate.

## Reproduce on a disposable Mac

Use a clean checkout with the repository Rust toolchain, native build prerequisites, sandbox-exec and a dedicated Python 3.12 environment with PyNaCl. Use a fresh private directory outside the source tree for every campaign. Use the same binaries for measurement and replay. Do not reuse validator databases or worker directories. All ports are loopback. No public peers, wallets or physical machinery are supported.

```sh
export LIBRA2_STUDY_DIR="$(mktemp -d)"
python3 -m venv "$LIBRA2_STUDY_DIR/venv"
export LIBRA2_PYTHON="$LIBRA2_STUDY_DIR/venv/bin/python"
"$LIBRA2_PYTHON" -m pip install PyNaCl==1.5.0
export CARGO_PROFILE_DEV_DEBUG=0
lab=crates/libra2-genesis/evidence/launch
"$lab" build
"$lab" smoke
"$lab" fixtures
"$lab" recovery
"$lab" faults
"$lab" hosts
"$lab" pilot
"$lab" campaign
"$lab" audit
"$lab" observatory
"$lab" regression
"$lab" stop
"$lab" seal
"$lab" checksums
```

The portable smoke and offline conformance checks also work on Linux with Python and PyNaCl. Run `cargo test --locked -p genesis-v2 --test evidence` for the native authorization tests. Build the CLI and streaming tools in a separate Cargo invocation. The launcher uses the existing Mac host sandbox and requires a real isolated Python installation whose libraries the worker may read. Set `LIBRA2_STRICT_ATTESTATION=1` to test refusal. No independent hardware runtime root is bundled.

The campaign writes a seed commitment, code and binary hashes, ordered registry, thresholds and stopping rule before any held-out deployment. Run the same command to resume an interrupted registry. Keep both failures and successful retries. The supplied run used two direct shards and a separate live shard under shared host load. The portable launcher executes those shards sequentially. Timing and independent keys necessarily vary. After stopping writers, retain the private evidence directory and the original executable files. Keep the checksum manifest separately authenticated. The observatory reads only public-safe summaries embedded at generation time.

## Authority and failure boundaries

| Role | Permitted operation | Residual trust |
| --- | --- | --- |
| Founders | A buys stock service, B issues primary permits, C owns standby and a fixture stock item. Only the three original roles participate in the existing vote. | Admission is local software custody. |
| D | Owns a separate budget, option calendar and work credential. No extra founding seat, gas relay or governance right. | Receives no unscheduled work authority. |
| Executor and custody observer | Distinct durable SQLite decisions per item and attempt. Both endorse a commitment to an identical effect or a drained interval. | Both model a synchronous simulated plant. At least one must be truthful and retain its journal. Neither is a physical sensor. |
| Clock | Advances business time by one to three ticks and marks unknown work. | Trusted scheduler for rate and timing. Changing time cannot attest completion or absence. |
| Consumer | Signs one use only after the accepted state is proved. | Local idempotent effect and subsequent on-chain acknowledgement can be separated by a crash. |
| Issuer | Rotates an owner with old and new consent or suspends it. | Cannot alter payments or sign evidence. |
| Planner | Chooses among typed offers, seeks evidence, waits and proposes settlement. | Evaluator controls availability and faults. A hostile host administrator remains outside process isolation. |
| Seven equal validators | Require at least five votes. Order transitions, secure state and prove finality. | Cannot infer factory events. No physical or administrative independence claim. |

## State and evidence

The pinned charter commits to the extra roles via its nonce. The deployment binds the charter, profile, chain, genesis and bootstrap waypoint. Economic signatures cover deployment, generations, business tick, expiry, exact operation and sorted terms. Each term includes order, buyer, stock version, lane, start, fee, bond, premium and alternate fee. Low lane bits select B's calendar, bit four selects the D standby calendar. The live initial balances are 240, 30, 15, 15. The recovery fixture has three balances of 100. Prices, deposits and refunds are transfers.

Cut issues a primary permit with revision, supplier generation and start tick. A backup requires a signed denial of prior effect, expiry of B's right and fresh standby authorization. It cannot start at tick five. Witness journals commit before replies, bind the exact permit chain and interval, and admit one outcome per item and attempt. The signed finished-part assertion represents the output in this binary plant model. A drained fence requires the original boundary, no pending work and coverage to the exact closing tick. Two independent signatures over the same statement are required on the VM validation path. A missing entry alone cannot release anything. There is no asynchronous external queue in this simulation. A lost journal, missing consent or a disagreement can leave capital unavailable indefinitely.

An effect can settle late with fresh witness consents and the old durable journal signatures. A generation change bars further issuance by the retired credential. The verifier accepts pre-change work strictly before the recorded cutoff and is conservative at same-tick or multiple-rotation ambiguity. A compromised clock plus both dishonest witnesses can lie. A signed contradiction with an executor completion and a custody fence can set an incident after payment. The item and future reservations on its lane remain blocked, with no reversal or emergency unlock. The fixture tests this direction in the native reducer. Automatic incident discovery for every possible batch grouping and compromise direction is outside the demonstrated scope.

The eight recovery cases share a semantic prefix and a bounded twelve-request policy. Each request costs 0.02 modeled units outside the monetary ledger. A direct receipt lookup and a repeated observation consult the same two independent journals. There is no third oracle. A fence requires both durable statements. The fault injector controls reachability and whether a simulated effect occurs. The planner cannot read the evaluator seed file. An observer with control of the lab host can read both. Never move these assumptions to a physical production line without a separately appraised mechanism.

## Study and audit

The learner updates a smoothed conditional rescue estimate from prior settled primary misses only. Unexercised options supply no rescue label. A bounded search proposes discounts and exploration rates on separate training worlds. The buyer verifies the proposed allocation independently of the planner. The owner calendars, four-option budgets, collateral and remaining cash constrain the actual chosen joint allocation. Waiting or abstaining yields zero incremental purchase value. There is no local finishing machine in this capability model. The evaluator computes perfect-information standby regret holding served primary reservations fixed. It does not infer causal unchosen outcomes from unsupported overlap. The historical announced-risk policy is a separate archived control.

The direct mechanism trusts the signing and ordering host. The replicated mechanism adds two of three signed durable acknowledgements and automatic catch-up of a restarted replica. It still trusts the ordering driver and availability of its history. Only native deployments have validator proofs. The independent database reader checks all seven replicas against the bootstrap. Python replays each command and evidence signature, reconstructs balances and use, checks the frozen registry and compares metrics with the original windows. Proposal consistency is also checked by replaying the frozen policy. Host timing, trial recording and restored seeds are trusted inputs. The verifier cannot establish that an administrator has not replaced the entire archive and its local manifest.

The historical objective charges time, recorded process CPU, planning, wait, lateness, material, scrap and opportunity costs. The additional objective includes observed end-to-end time, total waited-child CPU, storage, loopback octets, evidence attempts and capital integrated between observed finalized balances. Gas is reported in native units separately. No exchange rate into modeled units is assumed. Loopback counters include concurrent traffic. Electricity, physical equipment, off-host retention and CPU/network consumption in failed attempts are unmeasured. Failed attempts retain separate service and gas totals. Do not count repeated work in a new deployment as independent demand.

See [the measured results](RESULTS.md) and [host prerequisites](HOSTS.md).
