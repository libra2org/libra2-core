# Genesis XIV · The Last Lot

Can a supplier collect after the customer, directory and initial verifier disappear? A successful payment, a valid artifact and a consumed result are three different observations. This experimental market runs on disposable chain 4. It has no production endpoint.

## Reproduce in a private workspace

Use the [XIII toolchain and sibling repositories](../exchange/README.md) on Apple silicon with sandbox-exec. Use Python 3.12 with PyNaCl, cryptography and ecdsa, Node 22.16 and the pinned Cargo toolchain. Activate a virtual environment and set ALINK_PY, LIBRA2_SIGNER_PY and NODE to absolute executable paths. Check out both current SDKs. Cargo must have access to the locked dependencies. Model trials use the two optional existing Ollama models named in XIII on localhost. An unavailable model records a failed proposal. Nothing provisions a model or remote service.

~~~sh
export V="$(mktemp -d "$HOME/lot.XXXXXXXX")"
export R="$V/runs/main"
./genesis v140-doctor
./genesis v140-build
./genesis v140-baseline
./genesis v140-last-lot
./genesis v140-last-lot
./genesis v140-last-lot
./genesis v140-audit
./genesis v140-intelligence
./genesis v140-economics
./genesis v140-break-even
./genesis v140-observatory
./genesis v140-checksums
~~~

The equivalent v140-all uses a fresh location. Inspect v140-inventory, v140-commitments, v140-wallet, v140-verification, v140-interoperability, v140-disappearance, v140-disputes and v140-consensus. Open observatory.html locally. Keep all study directories private. Only completed campaigns enter the campaigns file. Failed directories remain available for diagnosis. Stop a foreground run by interrupting the driver and check its child processes before retrying. Use a fresh location after sealing.

## Ownership and constraints

AgentExchange 2.0 is an immutable package deployed once by a disposable publisher. One shared Market resource intentionally serializes changes. The publisher can admit at most 16 supplier accounts with a finite issuance quota each. Registration spends quota. A supplier controls the source commitment, grade, ask, transformation and withdrawal of its own free stock. A transferred lot retains provenance through its certified history. A join assumes lossless compatible feedstock. There are 64 stock records, 32 wallets, 128 jobs, one busy slot per supplier and at most ten pieces per order. These bounds apply per deployment. The simulation certifies claims on digital material only. The issuer remains trusted for admission and real-world backing.

AgentWallet 5.0 holds customer capital separately from gas. The owner installs a limited purchasing agent and rotates it by current revision. Replacing a mandate invalidates stale new instructions and preserves outstanding rights. Supplier, verifier, treasury and consumer rights depend on the signed transaction and stored role. A quote, a model output, wealth, successful performance and additional identities cannot grant a validator seat or raise a spending limit. AgentOrg continuity in this profile uses the fixed enterprise beneficiary, organization principal and replacement mandates. The earlier council protocol remains separate.

A prospective order locks count × registered unit price + 60,000 for verification + 20,000 for administration, in test octas. Free exposure equals the lesser of liquid capital above reserve and remaining spending ceiling after realized and pending expenses. The planner checks its own gas balance against the maximum transaction fee. The Move contract rechecks principal, current authorization, ceiling, lot identity and availability atomically. A failed attempt can still incur gas. Even if all planners disappear, the settlement path remains callable. Principal tied to an unresolved claim cannot be reused or withdrawn. Losing the last owner key can strand free funds. No recovery key is inferred from possession of a transcript.

## Binding state machine

| Before | Actor and operation | Result |
| --- | --- | --- |
| Available | Current agent reserves a live listing and an exact stock revision | Funds, stock and capacity locked together. Competing submissions abort. |
| Reserved 1 | Supplier begins before expiry | Irreversible 2. Deduct 21 per unit. Each produces 20 and one kerf. |
| Reserved 1 | Any relay expires unused work | Returned 6. Release funds and stock, advance revision. |
| Irreversible 2 | Supplier submits the committed output | Delivered 3. An expired incomplete claim can enter restricted 8. |
| Delivered 3 | Designated primary or backup submits signed review commitment | Verified 4 or disputed 7. The Move checker rejects inconsistent awards. |
| Verified 4 | Other designated reviewer challenges during two chain seconds | Disputed 7. The ledger retains the conflicting evidence argument. |
| Disputed 7 | Any relay invokes deterministic resolution | Verified 4 or rejected 9 using the original artifact. |
| Verified 4 or rejected 9 | Any relay after the challenge boundary | Paid 5 or returned 6. Pay review on either outcome. Return unused escrow. |
| Paid 5 | Original named nonzero consumer claims matching artifact | Set one durable consumption flag. Apply to an idempotent local queue. |

At most one settlement succeeds per job. A valid partial job pays only completed pieces and the fixed fees. A rejected job pays the reviewer alone. An ambiguous irreversible job retains escrow, locks its lot and blocks dissolution. Unreviewed deliveries await review. The test implements no general arbitration or cross-system atomicity. An authorized consumer can be absent. A local unique queue key suppresses duplicates and does not guarantee an external physical action. Balances include ordinary accounts, wallet cash and held escrow exactly once, plus cumulative net gas. Inventory includes remaining stock, output, kerf and retired waste. Verify these identities at every certified state with audit14.py.

## AgentVerify and ALink 0.6.0

The [profile](spec.json) declares the request and reply fields and native AssetLink argument types. Use the exact 0.6.0 profile in both participants' config.json. Missing configuration keeps the old 0.5.0 transport. Never retry a refused operation on an older profile. AgentLink uses loopback mutual TLS, pinned peer certificates, Ed25519 envelopes, a deployment domain and 120-second live requests. The reply commits to the canonical full request. A role-local SQLite journal keys replies by actor and request ID. A conflicting duplicate is invalid. A timeout requires checking committed state before resubmission. The original actor's policy must authorize every native signature. The Move ABI specifies on-chain admission, enrollment, revocation by rotation, reservation, evidence commitments, performance, challenge and release. Their sequence numbers, revision guards and terminal stages enforce replay boundaries.

Enrollment provisions DIR, PORT and PEER in the isolated campaign. From the directory containing the three sibling repositories, select one client for each live peer. Do not expose its signing directory.

~~~sh
request='["link.negotiate",{"version":"0.6.0"}]'
echo "$request" | python libra2-python-sdk/examples/agent_exchange.py "$DIR" "$PORT" "$PEER"
echo "$request" | node --experimental-strip-types libra2-ts-sdk/examples/agent-exchange.mts "$DIR" "$PORT" "$PEER"
echo "$request" | "$V/fed/debug/exchange-link" "$DIR" "$PORT" "$PEER"
~~~

Each language implements its own transport and signing codec. A common Python supervisor evaluates service policy. The MCP stdio adapter proposal.py accepts initialize, tools/list and tools/call for lot_proposal. It returns an unsigned proposal and has no ledger client or key. For a standalone check from Core use the following.

~~~sh
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python protocols/lot/proposal.py
~~~

The signed cut-v1 request includes original terms, buyer mandate, role addresses, source, quantity, dimensions, profile and delivery. The review binds agreement digest, method, revision 1, artifact, evidence digest, result and peer identity. Recompute SHA3-256 of the 32-byte terms digest followed by u64 little-endian units and output length. The reviewer checks the submitted pieces and loss. Move independently recomputes the artifact and enforces the payout schedule. The signature on the native review binds the receipt hash. Off-chain checks establish receipt content and the richer claims. Treat the peer-to-role manifest as a trust input. No proof establishes physical quality.

## Verification and operator handoff

Each run creates seven validator databases. AgentBFT requires five seats to advance. Fixed constitutional authority and the inherited proposer profile are unchanged. The driver compares pre/post versions across a 4+3 split, resumes with five and restores lagging seats. Stopped databases reconstruct certified transactions and proposer evidence. Rust agent-wallet lot-proof checks a pinned waypoint, committee transitions, transaction signature and inclusion, events, fees and state write hash. lot-replay repeats the checks offline. The auditor checks signed conversations, attempts, balances, materials, awards, final applications and controlled alterations. It uses no participant signing credentials. On a new host supply the sealed R directory, the same source and binaries and empty private storage. Authenticate pin.json, the deployment waypoint and checksum manifest by an independent channel. Run v140-checksums and v140-audit. A self-supplied checksum is insufficient protection against replacement of the entire evidence set. The stopped-database comparison remains a separate acquisition-time check.

For physical qualification split administrative admission, validator custody, agent signers, verifier custody, directory service and evidence retention across independent operators. Exchange only public pins and signed frames. Rehearse recovery with a disjoint evidence reader. Record administrator identity, device-bound key evidence, runtime measurements and independent endorsement validation separately. Require fresh enrollment, revocation, restart and partition evidence before claiming a physical result. This build uses test keys, a trusted common host and a fault driver that can access lab files. Do not treat process isolation, a staged disappearance or a role-specific signature as independent administration.

## Measuring value

[Study register](register.md) defines the comparisons. research.py persists the configuration before sampling, paired exogenous streams, terminal books, 18 example replays and simultaneous intervals. Money units in the model are thousands of test octas. Use the first deployment's gross gas for successful reserve, begin, deliver, review and settle divided by all funded jobs. This is a narrow marginal calibration. It excludes bootstrap, failed submissions and recovery. Review resource cost is an assumed 28 plus median observed milliseconds times 0.01. Inputs cost 38 per piece, external processing 20, local all-in production 167, communications 2 and administration 5. Shadow carry is 0.2% per period. All funded alternatives share the same outage recovery. The continuing organization adds an independent consumer. The sensitivity grid separately varies assumed recovery. An advantage in a hypothetical cell does not establish a deployed benefit.

The adaptive rule can refuse trade. Model proposals are evaluated separately under the same finite input and spend limits against exhaustive search. Token counts and elapsed time are local measurements. One test octa per millisecond is a valuation assumption. Neither the experiment nor the interface can promote a policy automatically.
