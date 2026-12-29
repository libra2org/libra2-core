# Asynchronous execution profile

This simulator models one irreversible finish per order. A prior cut is a separate material event. A worker opens its own SQLite store with full synchronization and provisions the queue while the deployment revision is zero. Restart reopens the existing queue. Missing metadata, missing rows, a mismatched history digest or a different deployment or role cause refusal. Losing the entire store requires isolation and investigation. Re-provisioning a live deployment would destroy the safety argument.

## Command and evidence path

The local key is the order and attempt within a deployment. The first admission fixes all ten terms and the permit's issuance revision, supplier generation, issue tick and supplier. The supplier comes from the finalized permit because an exchange can change the original reservation. The worker verifies the active permit, supplier, generation, business window and incident status from the finalized book. The queue checks the issuance window, generation floor, immutable command and preceding local events. It cannot issue permits.

| Committed action | Durable fact | Consequence |
| --- | --- | --- |
| `admit` | One queued command | No effect or delivery is implied. |
| `deliver` | The command reached the resource | It still needs a separate start. |
| `start` | Work is in flight | Absence is permanently unavailable for this attempt. |
| `effect` | One irreversible simulated effect | The worker records its business tick in the same transaction. |
| `complete` | The effect has finished | Completion can survive a delayed observation. |
| `observe` | The source can report completion | An acknowledgement may still be missing. |
| `ack` | The acknowledgement was retained | Repeated acknowledgement causes no additional work. |
| `fence` | An admitted, unstarted command was drained | Every later delivery or start for this attempt fails. |

Each worker action commits separately. A worker request may group several actions against one finalized snapshot. The lab serializes ledger advances against these groups. The simulator models delay by separating calls, withholding a command or observation, killing a worker or resending a step. A failed or lost reply can follow committed actions. Recovery consults the history, and retries of already committed steps do not repeat an effect. The simulator does not run an independent wall-clock machine while the driver is offline.

The log is the queue. There is one pending slot per order and attempt. A fence drains that slot and installs the permanent exclusion in one transaction. A delayed external copy must still cross that boundary. Once work has started, a fence always fails, including after rotation, expiration and restart. A rotation prevents admission, delivery, start and effect under retired generations. A retained effect can still progress through completion and observation. Ambiguity at the credential change tick can block settlement.

The plant is the simulated resource. Custody retains an independent observation of the same command in another store. The driver supplies simulated events to each role. Custody creates no second product. A local fence alone cannot authorize replacement. Both roles must sign the same complete denial over the exact permit chain, terms and interval. The native reducer verifies both receipts and current authority before issuing the next permit. Attempt two also needs the local primary fence. A signed completion names the original effect tick, so late arrival does not move the effect into a different window. A finished batch cannot be reused as an overlapping individual verdict. A clock event, silence or a planner's classification cannot supply a missing signature.

## Reproduction and coverage

From this directory on a POSIX host with Python 3.12 and SQLite, run the portable checks with

```sh
python3 -B plant_test.py
```

The command emits JSON and uses temporary synthetic databases. The independent reference uses sets of prerequisite facts. Breadth-first traversal keeps a shortest representative per reachable pair of local fact sets and two supplier retirement bits. Each role is checked separately for one order, two fixed permits and zero or one generation change per supplier. Every reached state is challenged with ten operations for either attempt, including status, duplicates, invalid orderings and rotation. This gives 112 states and 2,240 state/action comparisons per role. The longest shortest path is 12 commands. These counts describe the local simulator. They do not count native deployments or enumerate all possible inter-process schedules.

Further tests use eight real process kills from an uncommitted admission through acknowledgement. Independent SQLite connections race start against fence, compete for a replacement and submit six concurrent copies of an effect. Other checks exercise incomplete journals, caller rollback, identity binding, out-of-order observations, overlapping evidence and changed permits. Input fixtures for the receipt join are unsigned and test only structure.

The deployment auditor in `check.py` verifies the queue snapshots and receipt signatures, replays ledger commands and calls `audit_queue` on each independent history. After the native audit, give the execution projection one or more private chain-4 deployment directories containing `proof.json` and the matching worker archives.

```sh
python3 -B plant_test.py --archive "$deployment"
```

This additional comparison replays open attempts, dual closures, payments, consumer uses and unresolved work at every finalized revision. It requires seven audited replica records and compares the exact two journal signatures with those used for settlement. It trusts the preceding deployment audit for cryptographic verification. Keep these directories private.

## Remaining assumptions

The worker code, serialized driver, finalized snapshots, simulated physical events and local storage durability are trusted. The local digest detects partial journal loss. Complete storage rollback by a privileged host, dishonest reporting by both witnesses, independent physical sensing, real industrial command buffers, host independence and hardware attestation are outside this simulation. Native finality establishes ledger order and verifies authorizations. It cannot establish physical execution. A started operation without trustworthy evidence can remain unresolved indefinitely.
