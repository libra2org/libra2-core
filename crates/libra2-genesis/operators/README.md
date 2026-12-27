# Independent operators on disposable chain 4

This is an opt-in shared-host manufacturing experiment with synthetic stock and 300 nonredeemable units. See [the results](RESULTS.md), [native transition](../../genesis-v2/src/lab/operators.rs), [proof reader](../src/bin/support/operator_audit.rs) and [separate Python accounting](check.py). The 040 [atomic control](../production/README.md) remains available.

## Run in a clean checkout

Use a dedicated Mac user without production credentials. Install the repository's locked Rust toolchain and native prerequisites including Clang, Protobuf and RocksDB. Use Python 3.12 with PyNaCl and macOS sandbox-exec. Put the virtual environment and run directory in distinct private folders under the user's home outside Git. Use simple paths without shell metacharacters. Use absolute paths for overrides. The CLI must be built separately from the validator because of feature unification.

```sh
python3 -m venv "$HOME/.venv-l2-050"
export LIBRA2_PYTHON="$HOME/.venv-l2-050/bin/python"
"$LIBRA2_PYTHON" -m pip install PyNaCl==1.5.0
export CARGO_TARGET_DIR="$PWD/target"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0
export LIBRA2_STUDY_DIR="$HOME/.libra2-operators-050"
lab=crates/libra2-genesis/operators/launch
"$lab" smoke
"$lab" build
"$lab" demo
"$lab" fixtures
"$lab" faults
"$lab" regression
"$lab" hosts
"$lab" campaign
"$lab" audit
"$lab" observatory
"$lab" seal
"$lab" checksums
```

- `smoke` runs the hosted synthetic receipt test. A successful smoke test does not establish native execution.
- `demo` and `replacement` run the same cold takeover. In the live allocation A requests a single job. B and C sign offers in separate processes. A precommits to the optimizer's terms. After activation and cutting, the planner and B are killed. A cold reader discards a stale hint, reads the finalized book, and hands only open obligations to a separate recovery client. C submits exact transitions. B's late permit fails. The consumer applies once.
- `fixtures` verifies cached native receipts or executes six fixture paths. It exports observed rows to projection.json. Use a new study directory to start new deployments. `stress` runs the overlapping jobs and uncertain execution drill. `faults` includes stress, identity change under reservation, partitions and replicated escrow restart.
- `pilot` runs just the excluded pilot. `campaign` freezes a protocol after the pilot and resumes completed cells only against unchanged source hashes. It writes protocol.json, one directory per trial, individual .done and .failure files, economy.json, exploration.json and frontier.json under runs/main. To recover the original measured setup, use the trial files at commit 2c84eab275722f0a2dd7562a74ad387902ad424f and its matching native build. Never mix study directories across source revisions.
- `audit` reopens each completed deployment locally. Supply a single op-… directory name to restrict it. Retain the private replica databases, deployment manifest and original waypoint. Preserve a trusted copy of the pins separately. Offline verification cannot recreate trust from untrusted files alone.
- `observatory` writes a local read-only HTML file from the demo and optional completed study. It needs no network. `stop` signals active operator drivers in this lab. They terminate their own child groups. A failed trial is retained and must never be counted as a completion. `seal` covers exported run files, excluding private key stores. Preserve the resulting checksum manifest separately.
- `hosts` prepares the four offline [conformance packs](HOSTS.md). Set LIBRA2_STRICT_ATTESTATION=1 to require independent runtime appraisal. This release refuses strict enrollment. No external machine is contacted.

## Ownership and time

The clock starts at zero. A signed plant tick must reach finality to advance business time. The clock service and the simulated plant are trusted. The study also uses a separate monotonic delivery clock that never pauses during a release. A wall clock timeout, missing vote or missing observation cannot forfeit the bond.

Each compact row carries order, buyer, stock, stock version, lane, start, primary fee, performance bond, option premium and exercise price. An intent binds deployment, expiry, three credential generations, finalized tick, action, sorted rows and action-specific data. The charter fixes signers, recipient and windows. Key generation and job phase fence execution. A owns items 0–30, C owns 31 for the second-buyer drill. All scored work uses A's stock 0–29. A job consumes one item and at most one lane per provider. The stock version advances on reservation, including a later uncut cancellation. The same slot is never discounted by an early finish.

| Interval relative to activation | Permitted action |
| --- | --- |
| [0,2) | Cut once or, at tick 2 and later, release only with durable proof of no cut |
| [0,3) | B may finish after cut. A signed early exit transfers the bond and authorizes C after fencing |
| [3,∞) | Silence returns B's bond on an authoritative fence. Without backup the cut item stays unfinished |
| [handoff,5) | C may finish for the exercise fee. The price remainder returns to the buyer |
| [5,∞) | Refund unused reserve on evidence of no backup finish. Never restore a cut sheet |

A quarantine blocks blind replacement. A signed plant journal records each simulated effect once. A later confirmation reconciles the committed effect without repeating it. The release exports supplier permits for additional independent review. Receipt loss without authoritative evidence may leave escrow indefinitely encumbered. Only an accepted item with separate consumer evidence earns output credit. Unfinished material remains under plant custody with zero salvage value.

The closed-book supply begins at [300,0,0]. All three founders sign a one-time laboratory allocation of [100,100,100] for semantic drills or [240,30,30] for trials. Starting cash is unearned. Balances, retained earnings and inventory never reset within a trial. Performance transfers and premiums are owner cash flows. System welfare excludes transfers.

## Authority and limitations

Seven equal seats and native Safety Rules require five votes. The book reserves room for every remaining tick up to 512 and up to six further transitions per new order within 1,024 revisions. Admission also checks capital, slot versions, a 32-order cap, a 16-row batch cap and the bounded 16-change credential history. At 200,000 max gas and unit price 100 the full 1,024 calls cost at most 20.48 billion native subunits for one payer under this successful-call envelope. Retain at least one admitted payer. Failed transactions and hostile gas depletion outside the isolated lab are outside this bound. Intent lifetimes are at most 120 seconds. Long-lived rights are stored in the book. Rechecking a right cannot recreate a consumed item or authorize a new beneficiary. The last payer cannot be revoked. Monetary balance, identity rotation, training and aliases never add a vote. There is no emergency role.

Each principal has an exclusive process lock, private pipe, local SQLite journal, restricted filesystem view and no common economic signing endpoint. The driver transports proposed commands and public receipt hints. It also controls simulated arrivals, fault timing and process lifetime. The trusted bootstrap and Mac administrator could inspect process memory or files. The setup is software separation on one host. A compromised plant can lie about a simulated physical event. The downstream signature establishes use by a separate service under that trust assumption. No measured boot, isolated administrators, production custody or physical actuation is claimed.

The measured source used a shared stock index. A subsequent admission check partitioned it by buyer before the dual-buyer release drill. The historical digest is accepted only in the offline reader. New genesis and signers require the release digest. The measured policies, receipts and timings were retained separately.
