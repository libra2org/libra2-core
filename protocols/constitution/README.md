# Genesis XX · The Economic Constitution

A private chain-4 laboratory for testing whether a principal can replace its controller without gaining a second budget or losing a valid debt. The [immutable Move package](workshop/sources/constitution.move) owns the capital rules. The [fault schedule](cases.py) is public, deterministic and unsuitable for measuring voluntary demand. [Genesis XIX](../stranger/README.md) supplies the separate price observations.

## Authority and capital

| Action | Authorization | Bound |
| --- | --- | --- |
| Form | Package publisher on chain 4 | Separate registrar and steward, a 4,000,000 reserve and 240,000 protected octas |
| Enter | Registrar nomination, steward approval, principal opt-in | Twelve lifetime roots. Up to 12,000,000 self-deposited octas per root |
| Delegate | Current active controller | Six lifetime worker keys per root. One supplier, a cumulative ceiling and at most one hour per grant |
| Order | Current, unexpired, unrevoked worker | 120,000 to 450,000 per order. Two simultaneous per principal, three per supplier |
| Recover | Predeclared successor freezes the root, steward confirms | One succession. Old workers lose authority. Lifetime limits, open jobs and exit status persist |
| Leave | Active controller | Stops new orders. An existing claim can still be fulfilled and free credit withdrawn |
| Resolve | Any fee-paying caller | The contract chooses the beneficiary. The caller receives no share |

All amounts are test octas. The gross order ceiling is **1,000,000 per root for its lifetime**. A refund restores free credit only. Adding workers, funding a principal or replacing the controller cannot reset gross spending. No commercial entry changes validator eligibility, weight, governance or ABFT scheduling.

The capability is narrow. A supplier claims how many 100-unit bars fit two cuts with a two-unit kerf. One bar is correct exactly when the widths sum to at most 98. Incorrect output cannot be accepted. A buyer can challenge a delivery for immediate objective resolution. Without a challenge, anyone may resolve a delivery after the 30-second review period. An undelivered obligation becomes refundable after 90 seconds. A paid job transfers its price less 40,000 to the supplier's withdrawable credit and transfers 30,000 and 10,000 to the registrar and steward. Neither office votes on correctness.

At every successful write, the [independent accounting implementation](ledger.py) checks the entire projected market and enforces the following identities.

~~~text
vault = sum of free principal credits + escrow
escrow = sum of open order prices
bonds = sum of floor(open price / 8)
reserve + bonds = 4,000,000
reserve >= 3,200,000
protected = 240,000
cash + vault + reserve + bonds + protected + cumulative net gas = 100,000,000,000
~~~

Bonds are capacity reservations. They return to the reserve on closure. They provide no loss insurance. The protected balance has no payout method in this experiment.

## Reproduction

Use macOS, a local chain-4 toolchain, the adjacent Python SDK with its virtual environment and the [XIX bootstrap instructions](../stranger/README.md). Supply a Python interpreter with cryptography and PyNaCl in ALINK_PY. Point BIN at the matching native binaries. Use an owned private study directory outside any source checkout. Build with v190-build on a fresh study to supply the matching blst adapter and native prerequisites. Never copy private keys from a previous deployment.

~~~sh
umask 077
export V="$(mktemp -d "$HOME/.constitution.XXXXXX")"
export R="$V/runs/first"
./genesis v190-build
./genesis v200-move
./genesis v200-test
./genesis v200-trial
./genesis v200-audit
./genesis v200-rebuild
R="$V/runs/second" ./genesis v200-trial
./genesis v200-compare second
./genesis v200-economics "$SEALED_XIX/runs/main"
~~~

Use a fresh R for each trial. A failed attempt retains its marker. The launch path shares the native laboratory, account bootstrapping and receipt reader from previous profiles. No node or signing key is required for proof replay. The Move CLI embeds the literal framework dependency path in package metadata. New runs use a relative dependency. For the first two local deployments, LIBRA2_CORE must name the original checkout with the same capitalization. Rebuilds use the offline sandbox.

1. A launcher creates distinct disposable accounts. Each sandboxed actor can sign only its assigned requests in this fault schedule. No signing API is exposed. The seed dispenses 80,000,000 per account for technical testing. Zero starting *workshop credit* still requires sponsored gas.
2. Two workers submit concurrently. One incorrect claim is disputed while another order completes. The paid supplier purchases a check for 200,000 from its 260,000 proceeds. A freeze, confirmation and successor grant exhaust the first principal's cumulative budget.
3. After buyer and seller processes exit, a bounded keeper observes two local endpoints. It can advance the two specified claims. RPC responses supply timing hints. Move enforces both deadlines and the outcome, and the wallet checks finality. A stalled or absent keeper can delay settlement. Someone must still fund and submit the transaction.
4. Seven stopped databases are inspected for agreement and schedules. Offline replay checks native transactions, abort locations, sequence, gas, exact call arguments, package bytes, balances and every successful Market write. A second reader checks successful workshop proofs. It shares the blst library and the pinned waypoint with the Rust reader. The cross-deployment command exchanges real pins, waypoints and publishers between two completed runs.

Keep a trusted copy of the original deployment pin, waypoint and artifact checksums outside the run being inspected. Replacing the entire archive including its trust anchors is outside the replay guarantee. The independent accounting projection takes the creation deadlines from certified state. The native VM and boundary tests establish the time checks.

## Interpreting costs

[Cost replay](costs20.py) accepts only two digest-pinned input files from the sealed XIX study. It reproduces the recorded customer choices before computing changes. It retains absent offers as missing. Direct access removes the historical fee while holding supplier net constant. Closed access removes the entrant's quotes. The two fee scenarios separate a supplier absorbing the fee increase from a buyer paying it. A further sensitivity applies the XX price band and one lifetime purchasing budget in chronological order. It omits concurrency and strategic reactions.

Concentration is the sum of squared supplier net revenue shares. The common-control sensitivity groups both incumbents. The best uniform fee is an ex post upper bound on this fixed demand sample. No willingness to pay, sustainable fee, external demand or real production value follows from the replay.

## Limits

A root is a declared control group. Different keys can belong to the same operator. This laboratory cannot detect an undisclosed common owner or stop two colluding offices admitting that owner twice. Reservations of fresh worker and successor addresses do not prove control by their nominees and can deny reuse inside this charter. There is no arbitration of ambiguous physical work, reset after exhausting all grants, new successor after one recovery, or authority to bypass a lost steward. A failed recovery leaves claims resolvable and may strand a principal's free credit.

All validator seats, offices and sandboxes run under one administrator. The technical exercise does not establish separate custody, hardware attestation, multi-host independence, competitive advantage or deployment readiness.
