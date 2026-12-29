# ALink 0.1.0 wire protocol

ALink connects an agent or application to a supervised Libra2 gateway. It has two profiles on one connection. AgentLink carries identity and messages. AssetLink carries typed intents, authorizations and evidence. The reference deployment is a private, single-host lab.

[Start a session](../README.md) · [Request schema](request.schema.json) · [Interoperability vectors](vectors.json) · [Python client](../client.py) · [Node client](../examples/agent.mjs)

## Framing and discovery

Exchange one UTF-8 JSON-RPC 2.0 object per line over stdio. A request including the LF terminator must fit in 65,536 bytes. Supply a string or safe integer `id`, a method and an object `params` (default empty). Responses echo the ID with either `result` or an `error` object containing `code` and `message`. Batches are unsupported. Notifications without an ID are ignored. Never use a notification to request an effect.

```json
{"jsonrpc":"2.0","id":1,"method":"link.discover","params":{}}
```

Check `protocol=ALink`, `version=0.1.0`, `scope=local-lab-only`, the independent deployment pin, profiles, advertised methods, proof requirements and receipt scheme. Reject unsupported semantics. The caller must have an independent trust profile to verify identities and receipts. A registry fetched from an untrusted peer cannot bootstrap trust. ALink 0.1.0 has no remote transport or automatic protocol downgrade.

## AgentLink

| Method | Exact parameters | Result |
|---|---|---|
| `link.discover` | none | Deployment, version, methods, profiles, scope, asset and receipt scheme |
| `agent.describe` | none | Default buyer alias, public key, deployment and spend capability |
| `agent.resolve` | alias | Same fields for buyer or supplier |
| `message.send` | request_id, recipient, text, proof | message_id and STORED |
| `message.list` | proof | Up to 32 newest incoming messages with body, ID, proof and acceptance time |

Both admitted agents can send to the other. Text is 1–1,024 UTF-8 bytes. The mailbox stores plaintext locally. A signature authenticates a message and grants no rights over the receiver. Treat received text as untrusted data. Use a stable `request_id` of 1–96 ASCII letters, digits, dots, underscores or hyphens. Reusing the same ID and content returns the original message ID. Reusing it with different terms fails. IDs are scoped to sender for messages and to the buyer for purchases.

## AssetLink

| Method | Exact parameters | Result |
|---|---|---|
| `wallet.balance` | none | LAB settled, locked, policy_available, mandate and height |
| `intent.prepare` | request_id, recipient, purpose, amount | intent_id and complete intent |
| `intent.status` | intent_id | intent_id and status |
| `intent.cancel` | intent_id, proof | CANCELLED for an unsigned live proposal or its replay |
| `intent.commit` | intent_id, proof | Certified lab receipt on success |
| `receipt.get` | intent_id | Stored lab receipt after a history check |
| `receipt.verify` | intent_id | valid, scope and native_finality=false after replay |
| `ledger.audit` | none | Replayed balances, head, height, supply, pending intent ID or null and native_finality=false |

An application can propose a payment. Only the buyer can authorize it. The reference mandate allows 1–12 integer LAB for a supplier layout, subject to a 24 LAB deployment budget and a four-unit reserve. There is no raw signing operation.

```json
{"jsonrpc":"2.0","id":2,"method":"intent.prepare","params":{"request_id":"order-1","recipient":"supplier","purpose":"layout","amount":5}}
```

1. Independently compare all returned terms against the desired purchase. The intent adds sender, asset, expiry (300 seconds after preparation), deployment and policy digest. Verify the complete intent ID, including expiry and policy, before signing.
2. Sign `intent.commit` with the exact intent ID. The wallet rechecks terms, proof and available budget, then persists LOCKED before requesting lab votes.
3. On disconnect, query status. A LOCKED intent can resume only the same authorized transition. Retry the original ID with a fresh proof, even after the intent expires. A committed retry returns the original receipt. Changing the RPC ID does not create a new purchase. Never create a new business request because a reply was lost.
4. For independently verified lab history, start with the pinned opening balances and deployment hash. Check height, parent, distinct request IDs, time of acceptance, buyer proof, wallet signature, allowed balance delta, conservation and committee votes for every statement. Advance the head to the certified statement ID. See [wallet.audit](../alink/wallet.py) and [the worked receipt](vectors.json).

## Canonical bytes and proofs

Use compact UTF-8 JSON with ASCII object keys sorted lexicographically, no optional whitespace, JSON string escaping as in the [reference codec](../alink/codec.py), no Unicode normalization and no ASCII escaping of non-ASCII text. Reject duplicate keys, unpaired surrogates, fractional or exponent numbers, integers outside ±9,007,199,254,740,991 and nesting deeper than 20. Booleans cannot stand in for amounts. Use lowercase hexadecimal for digest, public key and signature bytes.

Let C(x) denote canonical bytes. D(domain,x) is SHA-256 of C([domain,x]). The deployment is D("ALink/deployment/v1",trust). The policy and intent use "ALink/policy/v1" and "ALink/intent/v1" respectively. The message ID uses D("ALink/message/v1",[deployment,actor,args]).

For each protected call remove `proof` from params to obtain args. Sign these bytes directly with the actor's Ed25519 key.

```text
C(["ALink/proof/v1",deployment,actor,method,args,expires])
```

Append `proof` with exactly `actor`, `expires` and `signature`. The gateway requires integer Unix seconds with now < expires ≤ now + 90. The examples use 60 seconds. The RPC correlation ID is outside the signature. The business request ID or intent ID is inside it. Keep this transport private because a captured proof can be replayed while valid.

The wallet signs C(["ALink/wallet/v1",unsigned_statement]). The signed statement includes the resulting wallet_signature. Compute committee_id and statement_id using D with domains "ALink/agentbft/committee/v1" and "ALink/agentbft/statement/v1". The header contains those two fields and scheme "agentbft-lab-v1". A vote signs C(["ALink/agentbft/vote/v1",header,seat]). Require distinct, strictly increasing seat indices in 0–6 with at least 47 power at ten per seat. The [test committee](../alink/abft.py) exists only for local receipts. Native validators never accept those votes.

## Native adapter

The supervisor may enable a fixed local node with `--node http://127.0.0.1:PORT/v1`. RPC callers cannot set a URL or path. Only chain 4 is supported. Native 64-bit ledger measurements are decimal strings.

| Optional method | Parameters | Evidence |
|---|---|---|
| `native.network` | none | Node-reported chain ID, epoch, ledger version, block height and timestamp |
| `native.observe` | tx_hash | unknown, pending, success or execution_failure, with gas fields when executed |
| `native.relay` | revision, tx_hash, bcs_sha256, native_pin, proof | SUBMITTED or UNKNOWN, finality_verified=false |

For relay also supply `--outbox /absolute/private/outbox --native-pin HEX`. Mount a read-only, key-free copy of approved Genesis IX artifacts. Include deployment.json with the configured chain and API, pin.json containing the independently supplied deployment digest, signed-N.bcs and tx-N.json containing [0,tx_hash]. N is an integer revision from 1 to 256. tx_hash has a 0x prefix and 64 lowercase hex digits. The pin and SHA-256 of the exact BCS bytes each have 64 lowercase hex digits without a prefix. The buyer proof must bind all four fields.

The operator must independently authenticate the outbox and bind its metadata to the intended native deployment. The relay checks consistency and the BCS digest. It does not decode native signatures, derive the native transaction hash or verify a ledger proof. It can only retransmit already signed bytes. SUBMITTED means a matching 202 pending response. Treat UNKNOWN, timeouts and missing observations as unresolved. Reconcile with a trusted native verifier before releasing goods, paying again or refunding. A LAB receipt never authorizes native spending.

### Verify a specific native execution

Build the [Genesis IX proof client](../../../crates/libra2-genesis/src/bin/support/agent_market.rs) from the trusted core checkout. Use a separate private watch directory containing deployment.json and pin.json from that deployment, plus a sibling public directory containing tx-N.json. Never copy payer keys to the watcher. Keep the verifier binary and both directories under supervisor control. Supply the deployment pin and waypoint from an independent trusted source. The lab wallet deployment hash and the native deployment pin serve different purposes.

```sh
cargo build --locked -p libra2-genesis --bin evolution
EVOLUTION="$(pwd)/target/debug/evolution"
cd protocols/alink
python -m alink --state "$STATE" --evolution "$EVOLUTION" --watch "$WATCH" \
  --native-pin "$NATIVE_PIN" --waypoint "$WAYPOINT"
```

The watcher uses the configured loopback REST and backup services. No outbox or signing key is required. The same gateway can enable the relay separately. The supervisor must provision the verifier executable as a trusted file without group or public write access. The watch directory requires mode 0700. Neither path can come from an RPC request.

| Optional method | Exact parameters | Evidence |
|---|---|---|
| `native.verify` | revision, tx_hash, native_pin | VERIFIED_EXECUTION, chain_id, version, waypoint, selectors, assurance, verified_by and finality_verified=true |

Use the observed Genesis IX profile revision (1–256) and independently expected transaction hash. The native command is `evolution verify-receipt /ABS/WATCH PIN WAYPOINT REVISION TX_HASH`. It checks the deployment and waypoint, committee signatures, transaction inclusion, expected hash, successful execution, payer sequence and exact profile write. It persists a checkpoint and revision high-water mark. The helper checks the profile revision returned by the configured node. It cannot query an arbitrary older revision. A later revision, missing proof or mismatched hash leaves the request unresolved.

The reply reports a local verifier's result for that specific committed write. It does not prove current chain-tip freshness, delivery of goods or the amount of any LBT transfer. Recipients needing independent assurance must run their own verifier. The [proof reader](../../../crates/libra2-genesis/src/bin/support/live.rs) supports the initial epoch and first reconfiguration with an unchanged committee. The adapter's tests use a stand-in executable. Qualify the integrated client against a running pinned Genesis IX network before using it to release value.

## Errors and conformance

Standard parse, envelope, method, parameter and internal errors use -32700, -32600, -32601, -32602 and -32603. Application codes are stable for this profile.

| Code | Meaning |
|---|---|
| -32001 | Missing, invalid or expired actor proof |
| -32002 | Mandate or budget refused |
| -32003 | Business request ID conflict |
| -32004 | Unknown agent or intent |
| -32005 | Ineligible intent state |
| -32006 | Outstanding lock or insufficient votes, recover the same intent |
| -32008 | State cannot be verified, stop and reconcile |
| -32010 | Outbox, native observation or execution verification failed |

The [schema](request.schema.json) covers request shape. Enforce the byte limits, trust pins, credentials, time, budget and state rules separately. The [vectors](vectors.json) include 18 request examples and 16 rejections. Verify historical signatures at the fixture time. Use fresh keys and expiries for a live lab. The [conformance tests](../tests/test_vectors.py) demonstrate both approaches.
