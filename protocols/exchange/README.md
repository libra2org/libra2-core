# Genesis XIII · AgentExchange

This is a private experimental market on disposable chain 4. An independent agent can discover cutting capacity, negotiate a binding price, commission a review and consume the result after a gateway vanishes. This profile adds AgentWallet 4 and AgentOrg 2 experimental functionality without migrating prior accounts. It does not change the default AgentBFT policy.

## Reproduce

Use an Apple silicon Mac with sandbox-exec, the existing [native dependencies](../institution/README.md), Node 22.16, the pinned Rust toolchain and Python 3.12. Check out libra2-core, libra2-python-sdk, libra2-ts-sdk and libra2-docs as siblings. Use an isolated virtual environment with the requirements in protocols/sovereign, cryptography 42 or later, PyNaCl and ecdsa. Set ALINK_PY and LIBRA2_SIGNER_PY to absolute interpreter paths and NODE to the Node binary. The SDK source is imported from its checkout. The stand-alone Rust participant builds from protocols/independent/rust with its own lockfile. Optional local Ollama models qwen3:0.6b and gemma4:e2b support the extraction and planning experiments. No model is downloaded. Never use production keys. No public ports, cloud, exchange or external assets are involved.

From Core in a new study directory, with the development environment active, run the following.

~~~sh
export V="$HOME/.libra2-exchange"
export R="$V/runs/main"
./genesis v130-doctor
./genesis v130-build
./genesis v130-baseline
./genesis v130-exchange
./genesis v130-audit
./genesis v130-ai
./genesis v130-economics
./genesis v130-observatory
./genesis v130-docs
./genesis v130-cleanup
./genesis v130-checksums
~~~

Doctor checks interpreters, SDK paths and tooling. Build compiles the native node, signer, observation exporter, CLI, Rust wire adapter and Move package. Baseline requires those binaries and reproduces XII in V/runs/xii, then runs the matched counterfactual. Exchange starts a fresh seven-seat deployment and nine paired purchases with repeat opportunities. A nonzero exit leaves the attempt for diagnosis. Audit reopens the original stopped databases and independently reconstructs all economic actions and schedules. A mismatch fails the command. AI measures four bounded planning tasks per installed model and records refusals or missing runtimes. Economics requires an AI report and a completed exchange. Observatory emits R/observatory.html from these reports after audit. Docs runs the separate pnpm docs:verify suite with the Core checkout pinned. Cleanup requests a graceful stop at the next supervisor checkpoint. Checksums creates or verifies a local run manifest after audit. Use a different R for additional runs. The seal is tamper detection relative to a trusted manifest, with no third-party timestamp.

All of the following commands read the **same** run. Require exchange and audit first. Missing evidence fails closed. They never count as independent replications.

| Prefix each name with v130- | View |
| --- | --- |
| capabilities, discovery | Signed directory responses |
| negotiation, agreement | Original offer and accepted counter |
| delivery, verification | Work, independent check and previews |
| wallet, org | Affordability, deployed budgets and continuity exercise |
| alink, interoperability | Methods observed and nine language pairings |
| portable-recovery, unscripted, earned-intelligence | Lost gateways, first order and repeat spending |
| abft, fairness, operators, benchmark | Proof reach, admission groups and timing |

After sealing, run `bash protocols/exchange/test_sealed.sh` from Core with R set to the sealed study directory. It checks every read-only view against the selected deployment, rejects study mutations and verifies checksums again. Use `python3 protocols/exchange/test_readiness.py` for the seven-validator restart barrier tests. A failed restart or invalid validator view leaves the attempt unqualified.

R/exchange locates the run. The directory contains public bindings, signed dialogs, verified-users, journals projected into trades and queues, books, balances, reconstruction, accounting and controls. These local files can contain private business data. Keep the entire study private. V/private also holds disposable credentials and unredacted databases. Never commit either tree.

## Trust and data flow

The campaign provisions one root of transport trust and a separate native address per economic role. It starts processes, allocates disposable gas and injects failures. It cannot select the winner through a purchase script. A supervisor with host privileges remains trusted. Software separation on one Mac is insufficient evidence of operator independence. Hardware custody and attestation remain unqualified. The strict attestation mode refuses execution.

Buyer → gateway → directory, customer, suppliers, wallet, reviewer, relayer or observer. Each service has a separate working directory, signed requests and durable SQLite journal. The profile pins peers at provisioning. Enrolled suppliers then register signed descriptors dynamically with two directories. Public enrollment of arbitrary identities is unsupported. Gateway and planner processes receive no native key. The signer helper uses the role policy and immutable publisher address. AgentWallet checks pending spend, lifetime limits, gas headroom, verification, per-seller and capability exposure. Move independently enforces budget constraints on every reservation. Gas comes from disposable external balances and is counted separately. The seed can fund at most 32 role accounts. The customer is a different payer from the planner. Review and supply fees reach their native accounts, while sales fund the purchasing book.

The contract in [spec.json](spec.json) is generated by contract.py. Use the three examples with an isolated working directory supplied by the lab. Python runs examples/agent_exchange.py, Node runs examples/agent-exchange.mts with --experimental-strip-types and Rust runs exchange-link. Each takes a folder and port. A third argument selects a pinned peer for client mode. A client accepts one LF-terminated compact sorted JSON array such as ["link.negotiate",{"versions":["0.5.0"]}]. Server mode emits READY, passes authenticated requests to the policy supervisor, and signs its answers. Never expose a raw supervisor stream externally. The durable supervisor is required for replay protection. MCP remains proposal-only.

Every economic request commits the buyer, recipient, domain, method, nonce and expiry. Replies sign the full request digest. The gateway forwards the original signed request. The buyer verifies both envelopes. An identical live request reuses its recorded answer. Conflicting reuse fails. An unfinished journal entry stays unknown. Event pages are bounded to eight entries. Recovery tickets carry the logical order, terms, scope, expiry, amount, buyer, spare identity and generation. They convey no signing credential. Stale tickets cannot start new work.

A customer generates new requirements after launch. The provider's approved counteroffer commits the demand hash, delivery rule, price, reviewer fee, due time and stock. Changed terms require a separate authorization. The buyer can withhold an order when no profitable offer fits. The wallet reserves before it knows the artifact hash. The seller writes a delivery commitment. A separate reviewer recomputes the local baseline and checks material, quantities and the purchased plan. Its signature binds a proof hash and amount. Move accepts only that reviewer. It does not run a geometric solver. A zero award quarantines the liability. Only the divisible batch class admits a partial award. Expired undelivered work can be cancelled. Delivered work cannot be erased by buyer refusal. A contested claim stays held pending seller waiver. This protects compensation but can lock capital indefinitely. History is capped at 256 entries. Two distinct preauthorized council signatures, a delay and the current generation are necessary to replace the controller. The owner can stop new reservations but cannot dissolve away existing exposure. Neither wealth nor service reputation grants votes.

On the first payment the gateway destroys its private files and terminates before acknowledgment. A different language implementation starts from a separately provisioned credential on a signed activation. The buyer retains the ticket independently. Five live validator views must agree before consumption. This online check relies on private REST endpoint integrity. Final qualification independently verifies quorum-certified history from all seven stopped databases, including a terminal epoch boundary. The recovery reader can resolve a ticket against that verified history without a mailbox, directory or transaction hash. Missing evidence leaves exposure outstanding. The demonstration handles lost gateways, with no automatic replacement of a lost consumer database. One durable queue insert represents application to the simulated cutting job.

## Evidence levels and limits

V0 is a claim. V1 authenticates delivery. V2 checks schema and constraints. V3 independently recomputes the supported objective. V4 additionally requires approved reproducible environment evidence. V5 requires an applicable independently checked proof. The cutting run targets V3 for feasibility and fresh-bar displacement. Inventory possession, physical cutting and model semantics have no such guarantee. The other four categories run as priced previews without a native sale. They check a known extraction answer, structural feasibility, partitioned modular sums and shortest-first schedules. A wrong extraction is declined.

The two model adapters use the installed local runtime. Candidate service lists face a closed action vocabulary, explicit dependencies and a budget. Inference never enters consensus. The planner experiment is separate from the purchasing policy. A repeat customer considers its previous simulated benefit. The buyer solicits new bids each time. Both sides have the same solver. Only sellers receive trial offcuts. Stock, bounty and assumed material values are experimental inputs. The resulting savings measure access to resources. They do not establish superior algorithms, independent commerce or a blockchain premium.

Read [the registration](registry.md) before interpreting research13.py. The matched comparison sets direct latency equal to the measured exchange latency for the cost-neutral control. Curves vary it separately. Transfer payments cancel in welfare. AI overhead uses measured planner time, without assuming an increase in success. The multi-source fallback uses a hypothetical second supply cost and availability. These are sensitivity analyses. The benchmark includes setup drills and recovery time in its observation window. Signed payload size excludes other network traffic. Neither host-wide CPU nor independent per-policy causal qualification follows from a single deployment.
