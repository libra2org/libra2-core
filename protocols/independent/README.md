# Genesis XI · independent agents

Local research release. Stock consensus remains the default. The five systems share a pinned deployment identifier. No model, discovery entry, wallet balance or number of replicas grants a validator seat. All payments use valueless test units of `0x1::libra2_coin::Libra2Coin`.

## Reproduce

Use a disposable macOS workspace, the repository Rust toolchain, native build prerequisites, Node 22.16, Python 3.12 in a virtual environment with `pip install -r protocols/sovereign/requirements.txt`, and the platform Swift toolchain for the hardware probe. Install no keys or public infrastructure. Run from the Core root. Data stays in `$LIBRA2_STUDY_DIR` (default `~/.libra2-independent`). Use a fresh, owner-only path for a new experiment. Do not reuse credentials or accept a peer-supplied waypoint.

```sh
./genesis v110-doctor
./genesis v110-build
./genesis v110-alink
./genesis v110-founder-loss
./genesis v110-audit
```

Each command below uses the prefix `./genesis v110-`. A nonzero exit means the requested evidence was not established. Preserve the first failed run. Stop the local test before inspecting native databases.

| Command | Dependencies and result |
|---|---|
| doctor, build | Check toolchain, then build pinned lab binaries and the standalone Rust gateway. |
| baseline | Run X regression and 0.2 conformance after the build. Historical sealed studies require their own root. |
| operators, identity | Exercise enrollment, history, rotation and stale evidence in disposable folders. See operators --help for file exchange. |
| attestation | Probe a transient local Secure Enclave key. Availability alone proves no remote property. |
| abft, election, composition | Boot a seven-seat deployment with a profile such as e2p0c1, change epochs and restore one seat. |
| wallet, delegation | Exercise native lifecycle and separately race 32 requests against a bounded policy. |
| alink, federation | Test all nine quote pairs and two directory replicas. Temporary credentials expire and are discarded. |
| founder-loss, partition, recovery | Each runs the full loss drill. Success writes a flagship pointer and seven-history audit. |
| audit | Replay the flagship from persistent state. Check signed terms, conservation, proof and applied effects. |
| market, fairness, economics | Simulate buyer choice, inclusion and matched costs. Economics needs flagship fees. |
| benchmark | Run the [registered screen](registry.md). Use --report to rescore. Existing failed cells are retained. |
| observatory | After the drill, economics and benchmark, open the printed local HTML path. |
| cleanup, seal, checksums | Request owned cells to stop, then seal run files and verify SHA-256. A checksum cannot authenticate a changed trust anchor. |

Run records live under runs/main. Private signer files, journals, node logs and databases live under private. Archive both securely. Never publish either tree. Reruns after sealing use runs/repeat. Audit the original sealed records separately.

## AgentBFT 2.0 experiments

The wire enum appends twelve assignments to the existing V1 lab carrier. Earlier tag order and default behavior are stable. Require an upgraded lab committee and a trusted genesis waypoint before using new tags. E0 delegates to native reputation. E1 orders the previous epoch's authenticated successes and misses with a Beta(1,1) prior. E2 doubles the newest 16 of up to 64 observations, shrinks toward Beta(4,4) and rotates an exploration bonus. The cyclic tie-break and integer score are deterministic. A closed-epoch certificate binds block events. The replay script recomputes ranks and rounds from reported samples. Independent database re-extraction of every training sample remains open.

P1 shortens idle polling locally. C1 considers one eligible head per author per sweep, ordered by expiry, size and author. A blocked head defers its author. Voting, locks, transaction validity, gas and native payload caps remain in force. Quorum Store authors are not economic accounts. The separate account allocation simulation cannot establish native account fairness. Never change live policy from a reward signal. Compare a new deployment against preregistered controls and restore stock configuration on a fresh lab if safety is uncertain.

## Operators and identity

Provision a private folder per operator using `./genesis v110-operators init --folder op --domain "$PIN" --operator north --seats 0 1`. Share only public.json. Pin admission keys out of band as a compact sorted JSON map of operator name to public hex key. Run `assemble --input trust.json --records ... --domain "$PIN"` with all manifests. Each operator checks the resulting group with `agree --input group.json --folder op`. Collect signed votes with `check --input group.json --records ...`. Refuse disagreement, key reuse and allocations outside seven equal seats with at most two per domain. These are enrollment keys. Native BFT provisioning still uses the existing single-host genesis builder. No independent physical administration is claimed.

Identity history pins a principal to its initial manifest. Persist recovery-signed, hash-linked generations externally and replay from the pinned origin. Check status at use and protect against storage rollback. A0 requires a software key, approved measurement, challenge and deadline. A1 requires evidence of process isolation. A2 needs verified non-exportable custody. A3 needs a fresh externally anchored runtime quote. A4 needs evidence of independent operators and control. The software verifier refuses stronger requests. The local platform challenge establishes none of A2 through A4 by itself.

## ALink 0.3.0

See [wire contract](spec.json), [Python](federation.py), [TypeScript](gateway.mts), [Rust](rust/src/main.rs) and [independent pair tests](conformance.py). The peer config pins actor, deployment, DER certificate fingerprint, public signing key and quote price. Use TLS 1.3 with both certificates rooted in the lab CA, server name localhost and SHA-256 leaf pins. A new connection renews transport on every call. Only the Python service can opt into RFC1918 via --private-network and --host. Use a trusted private network. The fixture issues one-day credentials. Rotate by reprovisioning trusted peers and restarting with an updated allowlist. The reference kit is for disposable testing.

Sign only the canonical body. The response request field is the SHA-256 of the entire signed request. Echo the expiry. Never fall back on version mismatch. Reject unexpected fields and unknown methods. Rust and TypeScript accept negotiation and the layout quote only. Their 4,096-entry replay caches last one process lifetime. They cannot submit payments. Python additionally journals nonces and 4 KiB signed facts, reads eight events per page, and limits storage to 4,096 events. Use a random id per transport attempt and a separate 32-byte conversation identifier. Reconnect with a per-directory cursor. Verify signed records independently and quarantine conflicting same-revision advertisements. A higher revision can withdraw an offer. A disconnection or expired advertisement cannot cancel a debt.

Keep [0.2](../alink/docs/v2.md) as the authenticated local procurement profile and use its proposal-only MCP bridge. Only permit discovery, quoting, preparation and supported inspection via the planner credential. Keep native signing outside the model. The kit shares signed economic facts across 0.3 directories and revalidates the original 0.2 terms at the destination. Independent implementations of the event extension and full remote settlement are future work.

## AgentWallet and recovery

The [Move wallet](../../libra2-move/framework/libra2-framework/sources/agent_wallet.move) remains the final economic boundary. The [policy book](custody.py) adds an optional local admission check. Restrict action, recipient, parent digest, expiry, generation and every ancestor budget. Serialize reservations under one durable writer per principal, never fork the journal. Even after a signed succession, previous occupied identifiers and uncertain amounts remain charged. It does not delegate the native key or release uncertain funds. Native delegation depth remains zero. Independent signing failover requires separate custody and a rollback-resistant journal.

The [drill](founder.py) stops the planning agent, marketplace, founding directory and two validators. Its separately provisioned sponsor restarts from durable state. A distinct preappointed gateway and read-only replacements reconstruct the signed obligation, extract the original hash and verify historical finality. With four validators only pending admission is allowed. Five resume using persistent databases. A truncated proof leaves the amount reserved. An expired purchase needs a certified cancellation. A second envelope for an occupied id costs gas and cannot pay twice. Only the consumer journal commits a verified application. Restore the original validator databases after unrelated settlements and epoch transitions, retaining the superseded directory exclusion.

## Economic interpretation

The native fixture delivers layouts, histograms and audits with signed provider, buyer and verifier terms. A fourth reconciliation product runs in the software market. Ten finite budgets choose local, peer, replicated, standing, market or abstention across 360 decisions. In the [simulation](economy.py), seven direct replicas and seven native validators get the same three retry opportunities, capacity, demand and crash traces. Only the native ledger supplies BFT proof semantics. The simulation prices neither Byzantine losses nor an externally measured cost of capital. It tracks unresolved exposure and cancellation of internal transfers. Provider prices and operator costs are assumptions. Never infer social profit from fees or promote a consensus profile from this small screen.
