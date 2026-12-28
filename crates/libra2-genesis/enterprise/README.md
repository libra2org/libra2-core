# Genesis VIII · bounded autonomous enterprise

This opt-in chain-4 lab produces digital layout and scheduling artifacts. A treasury is a ledger entry. There is no private key for it. A planner is an advisory process with no economic credential. Its replacement starts in an empty directory and reads the pinned state. No real money, equipment or production endpoints are involved.

## Protocol and trust

The native [rules](../../genesis-v2/src/lab/enterprise.rs) bind a [fixed charter](../../genesis-v2/src/lab/enterprise.json) and the Rust transition source in the policy hash. Genesis and the VM select this profile explicitly. They retain the prior version paths. Like version 070, the client uses the existing Move step entry point to commit the recomputed profile, enforce revision and independently conserve supply. The new profile uses a separate hash domain, prefix and nonce. The installed admission vector commits six additional public keys. Signatures cover compact JSON arrays of deployment digest, deadline in microseconds, all seven generations, revision, operation, terms, data and genesis charter digest. The network digest includes the genesis, waypoint, founding charter, policy, chain and nonce. The founding signers check it against their own pinned configuration before enrollment. Every later request must match the established domain.

The roster is fixed for this edition. Enrollment unbundles 300 units across locked accounts in four revisions because the Move profile admits at most one extra balance per step. No operating order can use an intermediate allocation. At activation B, F and G transfer 8, 4 and 4 into the operating treasury. A retains 180, C and D 15 each, and E 10. Economic roles have no validator or governance privilege.

| Stage | Rule |
| --- | --- |
| Proposed and negotiating | A, B, C and D bind the roster. D and E agree on standby enrollment. A can select two competing layouts or local production. |
| Capitalizing | A, B, C, E, F and G ratify. B, F and G complete capitalization. Each member evaluates its outside option. |
| Active | A, B, the provider, E, F and G agree to each reservation. A combined authorization also issues an execution permit. A segregated treasury reserve of four is mandatory. |
| Restructuring | C and E consent at reservation to one pre-start substitution. A, B, D and both witnesses activate it. C and E generations advance. The static policy defines this conditional release. |
| Suspended | Any one founding member may stop new orders. Two observers mark uncertain work. A started order has no expiry refund. The board may resume only after ambiguity is resolved. |
| Winding down | All three board members must agree. Eligible existing work and late evidence remain valid. Cancellation returns unearned amounts. Four revision steps expire an unused option even when a supplier has left. |
| Dissolved | No outstanding claim, unanimous board, no further commands. Residual distribution follows the charter, including its integer remainder rule. |

The earned E premium is one at original reservation. D's quote for a new option is three. Transfer never buys that second option. D posts two to release C's two. A's price, treasury compensation and collateral stay segregated until valid settlement. F and G receive one each for a completed job. Unexecuted cancellation refunds customer funds, compensation and the bond. The vested premium stays paid. Failed negotiations change no principal balances. The study reports time, search and opportunity costs separately. Accounting stress inputs include a hypothetical insolvency case. Native orders always require full funding.

The driver provides demand and controlled fault injection. Signers verify state and authorize their own decisions. A signed permit must precede production. C or D creates a layout, A optimizes it, G schedules it and F checks it. The resource observer, custody observer and consumer independently validate the artifact. The consumer's SQLite transaction stores the actual simulated assembly and signed application keyed by deployment and order. Once the permit exists, replacement is forbidden. Delayed evidence can complete it during wind-down. The ordering protects irreversible use. It allows a permanent hold if trustworthy evidence never arrives.

See [production and assurance](GOODS.md), [economic design](SCIENCE.md) and [security limits](SECURITY.md).

## Reproduce locally

Use an isolated macOS account, the locked Rust toolchain and native Libra2 dependencies, a populated offline Cargo cache, Swift, sandbox-exec, and Python 3.12 with PyNaCl and ecdsa. Run from this repository's root. Keep the study path off version control. For a fresh experiment use a new directory and let the roles generate disposable keys. The supplied Mac workspace also exposes each command as `./genesis v80-<command>`.

```sh
export LIBRA2_STUDY_DIR="$(mktemp -d "$HOME/.libra2-080.XXXXXXXX")"
export LIBRA2_PYTHON="$(command -v python3)"
run=crates/libra2-genesis/enterprise/launch
bash "$run" build
bash "$run" regression
bash "$run" smoke
bash "$run" demo
bash "$run" form
bash "$run" production
bash "$run" treasury
bash "$run" security
bash "$run" hosts
bash "$run" market
bash "$run" performance
bash "$run" project
bash "$run" audit
bash "$run" observatory
bash "$run" stop
bash "$run" seal
bash "$run" checksums
```

The optional local language-model step occurs before market registration. See SCIENCE.md. No network model service is needed. The strict attestation option deliberately refuses new experiments. Prior sealed runs can be inspected in place. Fresh deployments have independent random pins, timings, balances and new evidence. Never mix output folders. Preserve interrupted trials before starting a separate deployment. Only the stop command targets live study markers. For interactive playback open the generated standalone HTML locally.

The operational study randomizes a legacy batch, its signed direct control, the enterprise, signed direct and replicated enterprise controls and an unbundled enterprise arm within each block. The unbundled arm separates reservation from start and delivery from settlement. This isolates the command optimization within VIII. The earlier workload uses simulated queue effects, while VIII commits real artifacts, changes roles and includes treasury closure. Treat cross-version numbers as descriptive. They do not demonstrate a causal effect of organization or native enforcement. Neither simulated benefits nor successful delivery can promote a policy by themselves.

## Interrupted performance runs

Keep every deployment and interruption record. A recorded transport failure
before any signed outbox allows one new deployment. Once a transaction was
signed, or the retry budget was exhausted, the cell stays failed on resume.
Run the performance command again to finish independent cells. A timeout is
never evidence of cancellation. Inspect the stopped databases separately.
Keep the signing directories private and do not restart a stopped network.

Analysis verifies completed cells even in partial blocks. It reports failed
cells and restricts paired summaries to blocks complete across all mechanisms.
Fewer than two complete blocks cannot produce a comparison. Any incomplete
campaign is descriptive only. No retry can confer economic authority.
