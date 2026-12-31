# Genesis XXI · The Autonomous Industry

See [a new controller taking over a paid cut](CONTINUITY.md) for the six-shift extension, independent replay, signer interruptions and negative results.

## Take over a half-finished order without the original planner

An east or west customer needs a rail with lengths a and b. A prime cuts one 100-unit bar. Its first invoice can finance the finisher. The customer orders assembly only after finishing. The simulated consumer reconstructs every cell, including the joint. The [contract](workshop/sources/industry.move) accepts only three ordered transformations.

| Stage | Witness | Who can commission it |
| --- | --- | --- |
| Cut | a + 2 and b + 4 | Customer worker with a prime-specific grant |
| Finish | a and b | Worker of the paid prime, for an eligible shop |
| Assembly | a and a + b | Original customer's worker for that prime |

The offcut is 92 − a − b. Kerf is 2 and finishing scrap is 6. Each component is at least 10. A lot belongs to one customer in one of six shifts. A parent can have only one consuming child. A refund for **undelivered** work releases the booking. A faulty delivered transformation consumes the input even when cash returns. No provision for selling offcuts or creating new material by refund exists.

In the recovery exercise the dispatcher stops a booked shop and its prime process. A fresh process under the **same** authorized principal reads the surviving cut, checks its payment and selects an eligible alternative after the booking expires. Inspect loss.json, the two order receipts, refund, final assembly and customer journal. The original controller and machine still exist. Key loss, a newly administered successor and disappearance of the dispatcher are separate questions.

## Native authority

With a chain-4 waypoint and a distinct deployment pin, publish the immutable package under a fresh address. The registrar nominates, the steward approves, and the firm opts in. Its signed admission fixes role, deposit and hourly tariff validity. A controller proposes an exact worker, supplier, limit and expiry. The worker accepts the same tuple. A nominee consents before requesting recovery. Steward ratification advances the controller generation once. Old workers cannot spend after rotation. Suspension and retirement restrict new purchases. Withdrawal pays the current controller. Existing claims remain enforceable.

Each of at most twelve principals has six lifetime accepted grants, 1,000,000 gross test octas and two concurrent purchases. Each supplier has three simultaneous bookings. The table holds 96 jobs. Orders cost 120,000 to 450,000. The contract escrows the full price and reserves one eighth against a 4,000,000 reserve with floor 3,200,000. Another 240,000 is protected. Delivery is inclusive through 40 seconds. A buyer can hold a claim for immediate objective resolution. Otherwise anyone can resolve after 18 seconds or refund undelivered work strictly after expiry. A correct claim pays price less 40,000. Registry and steward receive 30,000 and 10,000. Keeper payment is zero. Refunds never restore gross authority. Fresh deployments apply **one nonrenewable 3,000,000 gross ceiling to the whole market**. It is a parent limit across every admitted root, including retired principals. All affiliates consume the same budget even when the administrator does not know they are related. Authority is checked atomically against the worker, root and market before booking. The market represents a single controlling mandate. Commercial gross is distinct from test gas funding. This does not establish independent ownership or constrain a separate deployment.

The original registered experiment at c8aed2fd90 used per-root limits only. Its measurements provide no evidence for the new parent rule. Historical audit and rebuild require that original commit locally. The reader checks the exact earlier source bytes and registration before comparing the historic outputs. Fresh studies cannot elect an earlier source. Never treat the new package as an in-place upgrade of an immutable deployment.

## Reproduce on a private Mac

Use macOS arm64 with sandbox-exec, Go 1.25, Python 3.12 with cryptography and PyNaCl, Rust 1.86, clang, Node 22.16 and the cached [XIX build environment](../stranger/README.md). Check out the Python and TypeScript SDKs alongside Core, prepare the Python SDK .venv, build TypeScript and set ROOT to their parent. Point BIN to the matching debug directory with libra2, libra2-node, agent-wallet and evolution. Set NODE to the absolute Node binary. Use a private temporary directory with no whitespace, quotes or symlinks. Allow tens of GiB. Start in the Core root.

~~~sh
export V="$(mktemp -d "$HOME/libra2-xxi.XXXXXXXX")"
export R="$V/runs/main"
export ALINK_PY="$(command -v python3)"
export NODE="$(command -v node)"
./genesis v210-doctor
./genesis v210-build
./genesis v210-baseline
./genesis v210-conformance
./genesis v210-packet
./genesis v210-preregister
./genesis v210-industry
./genesis v210-recovery
./genesis v210-soak
./genesis v210-audit
./genesis v210-rebuild
./genesis v210-compare
./genesis v210-economics
./genesis v210-observatory
./genesis v210-operators
./genesis v210-seal
./genesis v210-checksums
~~~

Alternatively run `./genesis v210-all` with a fresh empty R. No external publication occurs. The build includes the historical chain of builds. With previously verified compatible binaries, prepare V/fed/debug/agent-ops, V/blst.dylib and BIN from the same sources before omitting the build. The baseline runs XX unit tests. Conformance includes `v210-model`, envelope tests and native Move VM tests. The three execution commands accept one optional zero-based index, with bounds given in plan.json. Each attempt is exclusive. Inspect failures without rerolling. An uncertain submission requires reconciliation using the saved hash, payer sequence and finalized effect before authorizing any new order. The runner stops on unresolved errors. It does not implement unattended recovery for every crash window.

Each study uses three six-shift commercial campaigns, a one-shift forced interruption with raised outside costs and a six-shift soak. Clients decline costly quotes or value local work. Local decisions do not produce a native artifact. Seller-specific costs set standing tariffs. The miss penalty affects shortlist decisions. The late entrant receives no guaranteed order. Keys are distinct, generated locally and administered on one host. The bootstrap funds **every** account for gas. Only buyers deposit working capital. A technical funding account cannot stand in for an independent sponsor.

## ALink experimental profile

Select the exact [profile](spec.json) from at most eight versions or refuse. RC.2 stays available for XIX. The proof framing is shared. The industrial Market, two-argument consume and fee schedule require a new decoder. Never use a RC.2 amount or job parser here. Rust, Python and TypeScript sign native transactions for the same Python policy. The Go consumer verifies authenticated output records only. No unaffiliated implementation or stable profile is claimed.

Use [terms.py](terms.py) with [vectors.json](vectors.json) for a separate, optional quote, counter and acceptance check. Pin both Ed25519 keys, chain, package hash, profile, deployment, generation, lot, parent, job, dimensions, nonce and exclusive expiry. Use a maximum of one counter, refuse unsupported fields or amounts, record a nonce atomically and reject a changed scope. This verifier checks proposed terms. Scored actors use signed standing tariffs and worker orders. The native contract never settles an off-chain variation.

A client discovers approved offers in the publisher's Market resource. Check signer, role, supplier, outstanding slots, expiry and price before requesting a native order. Each job serial hashes ASCII industry/v1, the 32-byte pin, worker, parent and supplier, then little-endian u64 lot. Economic arguments are u64 or 32-byte BCS vectors. The zero parent identifies a fresh cut. Match paid parent, owner, lot, dimensions and supplier before advancing. Request a hold on incorrect output. Never infer delivery from a price or an RPC response.

The acquiring firm scans at most 32 pages of 100 ledger entries for the consume locator, then obtains a native proof with the Rust agent-wallet. The publish address, pin, original waypoint, signed job, payer and complete paid write must match before procurement. No shared receipt spool is required. A locator or unavailable proof grants no credit. Use the XIX PROOFS.md framing with [ledger21.py](ledger21.py) for the new resource layout. Replay checks the Rust and Python readers against each other on successful workshop calls. They share blst and the waypoint. Rust covers all user receipts and the published transaction. The portable path checks signatures, committee transitions, inclusion, writes and fees for successful workshop calls. Absolute deadline enforcement relies on Move execution. The readers do not independently reconstruct every block timestamp. No aborted campaign call is accepted by this replay.

## Inspect the study

Keep R private. The packet and operator directories are allowlisted exports. The packet includes source and examples for implementation, with the full Core checkout required to compile Move. Freeze each SHA256SUMS before inviting a participant. See [operator qualification](OPERATORS.md). Use the full private run, separately kept anchor digests and trusted binaries for offline verification without a live database or keys. Run audit, rebuild, compare and checksums again after sealing. The historical recovery reader correction only applies to one known source digest. Its initial failed audit remains alongside the corrected replay.

Open observatory.html offline. Its proof links follow each job's invoice, payment, input and outcome. Economics reports test octas, material use, per-role gas and commercial returns. Signed bilateral and replicated controls are post-study replays with synthetic keys and assumed service, while the central control picks the cheapest feasible current tariff. They have no measured equivalent network, delay or hardware costs. Run `python3 protocols/industry/routes.py` for a separate deterministic standby sensitivity analysis. These projections cannot qualify a comparative economic claim.
