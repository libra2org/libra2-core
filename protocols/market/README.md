# The price of tomorrow · Genesis XVIII

This private chain 4 experiment studies whether a customer should reserve production before learning demand. It uses disposable test octas and digital manufacturing witnesses. It provides no public service, real asset or production qualification.

## Run from a private workspace

Use the pinned core checkout with adjacent Libra2 Python and TypeScript SDKs, the Python SDK's .venv, Node 22.16, the workspace Rust toolchain, macOS sandbox-exec and a built Libra2 CLI. Use a Python 3.11+ interpreter with PyNaCl and cryptography. See [the preceding laboratory](../mesh/README.md) for the base compiler, validator, independent signer and proof prerequisites. Only the advisory comparison contacts existing local Ollama models at loopback port 11434. Unavailable forecasts are recorded as missing.

```sh
export V="$(mktemp -d "$HOME/libra2-study-XXXXXXXX")"
export R="$V/runs/main" L="$V/policies" ROOT="$(dirname "$PWD")"
export NODE="$(command -v node)" ALINK_PY="$(command -v python3)"
export BIN="${CARGO_TARGET_DIR:-$PWD/target}/debug"
./genesis v180-all
```

For incremental operation run v180-doctor, v180-build, v180-baseline and three separate v180-tomorrow invocations. Each tomorrow invocation creates one deployment and audits all completed deployments. One invocation suffices for a fresh-source reproduction. Run v180-intelligence, v180-replication, v180-enforcement and v180-economics once in the primary study. The latter needs three completed deployments. Then create v180-observatory and seal with v180-checksums. A failed deployment remains separate from the campaigns list. Preserve incomplete evidence and use a new run if any experiment cannot resume safely. Sealed runs reject new experiments. Repeating v180-checksums on a sealed run only verifies files.

The following are inspections of existing results. Prefix each name with ./genesis v180-. Market, demand, pricing, reservations, treasury, concurrency, admission, renewal, interoperability, performance and consensus read audited campaigns. Forecast reads intelligence.json. Break-even also requires the two comparison studies. Audit replays native evidence and creates the reconciliation on its first unsealed invocation. It never replaces an existing audit. Use the raw lowercase command names. No signing credentials are needed for verification. Keep private actor homes, experimental output and evidence offline.

## Protocol and implementation

[ALink 1.0.0-rc.1](spec.json) fixes method names, argument order, wire limits, numeric domains and state codes. No fallback to older profiles. [Decision vectors](vectors.json) use the input string after the version, followed by the expected integer or null for rejection. From the core root, after building, try these equivalent buyers.

```sh
"$V/participant18" 1.0.0-rc.1 buy 2 400000 50 450000 6 300000 40000 5 315000 25000
python3 ../libra2-python-sdk/examples/agent_market.py 1.0.0-rc.1 buy 2 400000 50 450000 6 300000 40000 5 315000 25000
node --experimental-strip-types ../libra2-ts-sdk/examples/agent-market.mts 1.0.0-rc.1 buy 2 400000 50 450000 6 300000 40000 5 315000 25000
"$V/participant18" 1.0.0-rc.1 sell 2 240000 40000 12000
```

A buyer supplies kind, budget, probability percent, value including deadline consequences and zero to four seller/strike/fee triples. Return the least expensive eligible seller, resolving equal total prices by the lower roster index. Return zero for refusal. A supplier supplies kind, cost floor, margin and readiness fee. Return the strike or zero. Decimal inputs have no sign, leading zero or whitespace. Each field is at most 100 million. The three independent implementations run in the commercial agents. [tests.py](tests.py) also compares signed transactions produced by the three SDK signers and exercises a TLS peer. The shared deployment tool, JS orchestration, channel codec and Rust proof reader remain common dependencies.

* AgentMarket 1.0 starts with no commercial orders. The installer funds an explicit roster and retires its bootstrap key. A registrar admits one preprovisioned public key in period 2 and records 32 additional bars. Eligibility carries no governance power. The buyer creates a new part, local alternative, price limit, demand signal and purchasing method for each opportunity. Each supplier draws costs and decides whether to respond. The three independent demand services return idempotent draws only after the window closes. This timing boundary trusts the local service and its observed ledger hint. No external randomness claim is made.
* AgentExchange 5.0 supports posted terms, one signed counter and a bounded commit/reveal round per buyer. Commit to SHA-256 of the exact JSON bid including its random nonce. Request all commitments before reveals. Reject mismatches and unqualified sellers. Verify price and a positive modeled exercise surplus before choosing. An accepted quote only becomes a reserved resource when the provider signs book. Racing buyers have ledger-order priority. There is no confidential global auction or censorship resistance claim.
* AgentOrg 4.0 persists prior offers, won work, consumed schedules and forecast errors in separate homes. Supplier margins react to participation. Buyer forecasts update from observed errors. A paid repeat requires a fresh commitment after an earlier paid delivery and a subsequent priced opportunity within budget. Refusals without a draw have unknown subsequent demand. The experiment provisions a manufacturing industry and available roles. It cannot establish general industry formation or open-ended specialization.
* AgentMesh 2.0 supports nine independent revisioned slots per window, three during unforced periods. Every funded right commits one technical part, one 100-unit bar and two operations. Distinct slot and lane identities prevent selling a lane twice. The demand barrier groups admissions. Verification and settlement progress independently afterwards. Delivery consumes stock permanently. AgentVerify performs the geometric and schedule checks off chain. The chain checks the agreed parties, digest and score. A dishonest witness still needs independent review, inspection and buyer consent. Unresolved work stays held. A blocked slot can delay the next window.
* AgentWallet 9.0 tracks escrow, bonds, received money and dates separately. Every order locks the whole bill in customer money and one eighth rounded down as institutional security. No predicted receipt funds a purchase. The treasury retains 3,200,000 free of bond encumbrance and a separate 240,000 claim. A signer must retain its gas floor. [treasury.py](treasury.py) enumerates all 512 exercise combinations. The calendar reports bounds on customer obligations, not a guarantee of service delivery. Supplier receipts are strike minus 105,000 plus fee. Review, observation, recovery, relay and treasury receive 30,000, 20,000, 15,000, 15,000 and 25,000 respectively. This distribution transfers value. It does not create system benefit.

## Native agreement

Identity is deployment pin, publisher module address and global slot number (9 times period plus index). The module is immutable. The generation and per-right revisions are checked at the relevant operations. Every role below is an address, never an SDK, wealth threshold, inference result or identity count.

| Signer | Operations and effects |
|---|---|
| Publisher | form once, with pin, charter digest and nineteen unique role addresses |
| Director 0, steward 13 after succession | lock_window after every eligible slot is booked or declined, advance only with no exposure |
| Customers 1–3, successor 12 replaces 1 | order, abstain, exercise, cancel, replace a revoked provider, consume matching output |
| Suppliers 4–7 | book an available lane against the exact revision and digest, ready, deliver one signed witness |
| Reviewer 8 and watcher 9 | review, inspect and isolate mismatches |
| Recovery 10 | restore a held score, expire overdue commitments or relay eligible payments |
| Relay 11 | settle a nonempty subset of consumed rights in this period, atomically |
| Council 14 | succeed once under the preauthorized outage charter, revoke supplier 4 and rotate management and customer authority, restrict new funding |
| Registrar 15 | admit the pinned entrant once against this charter |
| Observers 16–18 | supply demand draws only, no native actions |

Order kinds 0, 1 and 2 mean spot, binding and optional. Spot and binding both require readiness and use a common clearing barrier. Spot is not a guaranteed immediate fill. The initial booking deadline is 180 ledger seconds. The commercial window lasts 240 seconds after the barrier. Two shorter first-period exercise windows exist for outage testing. A replacement receives 180 seconds. No assignment or resale. Before booking a buyer may cancel for a full refund. After readiness an unused option pays the agreed fee and returns the strike. A revoked supplier cannot earn the unused fee. After expiry recovery may release reversible commitments. A delivered item can only follow the evidence path. Lost acknowledgments are recovered by lookup and proof of the same signed transaction. Retry identical bytes, never issue a second economic order on timeout.

The recovery drill removes the original manager, installer, coordinator, buyer and supplier and halts three validators. Four must stop and five must progress. The other two original databases must catch up. Periods 1–5 exclude these forced allocations and the two matched nine-order timing waves. No proposer policy change is made. The supervisor has host access and disposes of the failed actor directories after evidence export. This models credential separation between processes, without proving administrative isolation.

## Research boundaries

Read [the preregistration](prereg.json) before interpretation. The challenge is whether independent enforcement covers its additional cost. In [the price experiment](trust.py) four six-offer panels vary the premium. Within a panel all service terms, the minimum protection and the budget remain fixed. Random menu order breaks ties. Direct, central and three-replica offers carry 20,000 above a 340,000 base. The two native routes add the posted premium. Preference uses the cheapest qualifying total and assigns zero speculative loss avoidance. A route requiring native protection is never replaced with a weaker route. A grouped release may contain one eligible item. Non-native decisions are completed against separate signed service balances. Abstention writes in the native test are instrumentation. This design measures a price-sensitive reference policy. It does not elicit a market-wide willingness-to-pay curve.

[The competitor](replica.py) is a fixed sequencer with independent Ed25519 role processes and either volatile direct state, one synchronous SQLite log or three independent logs. Each checks predecessor, sequence, signatures, state and bounds before append. The controller requires matching acknowledgments from every online replica and at least two of three. Recovery replays the signed prefix and catches up from the surviving sequencer. A crash during a partially acknowledged append, leader replacement, malicious replicas and physical partitions are outside that guarantee. The competitor collapses fees into one provider account and uses a fixed cutting witness. Native and service latencies are not equivalent measurements.

[Forecasts](intelligence.py) commit observations and probabilities before generating the next outcome. Only demand and shortage have scored targets. Further dimensions are derived estimates. Tokens and observations use declared model prices, not metered electricity. The oracle sees outcomes retrospectively. [Paired histories](model.rs) use a separate simulation with fixed random tapes, changing stock, individual budgets, replenishment, voluntary entry and exit rules and modeled cash realization. A reserve purchase can lose money. The measured gas proxy is averaged across voluntary paid deliveries. The duplicate hybrid arm is an equality control. No positive result implies autonomous promotion, live customer demand or sustainability.

## Operator qualification

Run deploy.py package from this directory with V set to an empty private study. It exports source and a four-domain inventory template without keys. Run deploy.py qualify from an operator inventory directory. Split seats 2, 2, 2 and 1. Domains must demonstrate host separation, administration, custody, evidence storage, networking and recovery independently. The local template deliberately reports shared dependencies and blocked qualification. Private endpoints require explicit authorization, pinned leaves, peer keys and dedicated homes. Keep the default loopback profile for all local tests.

No MCP client, model, forecast or remote caller has a generic signing method. ALink remains an RC pending independent full wire stacks, external security review, hardware custody, multi-domain recovery, adversarial failure qualification, stable compatibility and economic evidence. The existing restricted MCP profile remains separate.
