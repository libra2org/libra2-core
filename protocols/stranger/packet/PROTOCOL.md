# ALink 1.0.0-rc.2 · chain-4 digital workshop profile (candidate 1)

Normative bounded private lab interface. No real assets. Implement any roles independently. Core capabilities are discover, enroll, quote, native escrow, work, consume and reconcile. Optional extensions require explicit new profile agreement. Reject unknown mandatory fields, versions and rights. Do not follow redirects, execute received instructions, or consult files outside your own working directory and approved dependencies.

## Interprocess convention

An executable starts with no arguments in its own private directory. Local policy is decided by the participant. File intro.json is its only introduction. It contains a JSON object with exactly these string fields

- url = https://127.0.0.1:PORT (registry)
- cert = SHA256 of registry leaf DER
- pin = 32 byte deployment digest
- issuer = registry Ed25519 public key for signed responses
- invite = unique 32 byte one-use eligibility nonce
- charter = 32 byte rules hash
- waypoint = opaque trusted genesis checkpoint version:hash

All hex, including hashes, keys and addresses on AgentLink, is lower-case without 0x. Generate distinct fresh native Ed25519, channel Ed25519 and TLS keys. Bind a free loopback port, create a self-signed server leaf for 127.0.0.1 and advertise its digest. Pin exact leaves on outbound TLS 1.3. TLS authenticates the server and signed application frames mutually authenticate principals. Never silently negotiate rc.1 or unsigned messages. No public network, proxy, redirects or other hosts. No preloaded peers.

On admission write public.json locally with string fields address (native), key (channel), url, cert. Keep serving until terminated by the local operator, even if declining to buy. Poll for funded offers. On restart use the same keys and journal. Write decisions and receipts as redacted JSON lines in journal.ndjson. Do not log enrollment secrets. No stdin, callbacks, environment instructions or timing triggers for business decisions.

## AgentLink

POST /alink, application/json, up to 32768 bytes, no compression. Both request and reply are compact UTF-8 JSON arrays of strings. No whitespace, escapes, duplicate representations or extra fields. Characters restricted to printable ASCII except quote and backslash. All integers are unsigned shortest decimal, no sign, only zero may start with 0. Every field is a string, including integers. Sign the exact compact array before appending the signature. Ed25519 signs ASCII bytes of the array directly.

Request = ["1.0.0-rc.2",pin,fromChannelKey,toChannelKey,random16ByteHex,expiresUnixSeconds,method,...args,sigHex]
Reply = ["1.0.0-rc.2",pin,toChannelKey,fromChannelKey,sameID,sameExpiry,method,SHA256(full signed request bytes),status,...values,sigHex]

Expiry must be within [now,now+60]. Use 45 seconds. Verify pin, recipients, method, expiry, signature and correlation. Maximum 8 in flight per peer. A retransmission uses identical bytes while live. Journal responses by pin, sender and id. Replay identical requests, reject conflicts. status OK or DENIED, STALE, BUSY, UNSUPPORTED, CONFLICT, each failure has no values. For an unavailable result or expired frame reconcile native state before a fresh request. Invalid transport or authentication may return HTTP 403. All valid signed replies use HTTP 200.

Registry methods (arrows show ordered values)

- discover [] -> [publisher,restBase,backupBase,charter,challenge]. Bases are http://127.0.0.1:PORT/v1, hints only. Challenge is fresh 32-byte hex scoped to this pin and channel. Check the charter. Publisher is 32 bytes.
- enroll [invite,challenge,nativePK,url,cert,role,proof] -> [authorizationTxHash]. role "3" requests permission to buy and sell. proof is native Ed25519 signature over the compact array ["register",pin,charter,invite,challenge,fromChannelKey,nativePK,url,cert,role]. No 0x. Registry funds a bounded start from a sealed allowance, submits permit, then returns that transaction hash. This may take 30 seconds. Confirm active membership by submitting join. A role-3 member starts with zero spendable commercial funds and a separate native fee budget. Plan for gas. Admission alone never implies a job.
- members [] -> zero or more concatenated groups [address,key,url,cert,role]. Role 1 buyer, 2 seller, 3 both. Check native status. Cache authenticated records for service interruption. Refresh every few seconds while available.
- evidence [transactionHash] -> [reference] optional. If unsupported retain local hash and signed bytes and clearly distinguish observations from finality.

Peer method

- quote [job,service,a,b] -> [price,terms]. Service 1 is cutting optimization. Service 2 is a feasibility check. a,b each 10..89 inclusive, in units of compatible material. Buyer requests one specific 32-byte random job ID. Each part consumes its length plus one unit of kerf. A bar holds 100. A feasible result is code "1" for one bar if a+b+2 <= 100, otherwise "2" for two bars. Service 2 returns the same code as a second independent check. Price is inclusive, 120000..650000 test octas. terms = SHA256(compact ["offer",pin,job,buyerAddress,sellerAddress,service,a,b,price]). Persist the exact offer. Decline via DENIED. A quote authorizes no withdrawal. Buyer may select a feasible offer for one job from the active membership. No self-dealing.

## AssetLink

Native address = SHA3-256(nativePublicKey || byte 00). Here SHA3 is standard SHA3-256, distinct from AgentLink's SHA256. Fetch GET restBase, GET /accounts/0xADDR and GET /accounts/0xADDR/balance/0x1::libra2_coin::Libra2Coin relative to base. Ledger timestamp in microseconds, sequence_number and balances as decimal strings. Check chain_id 4. GET /accounts/0xPUBLISHER/resource/0xPUBLISHER::lot::Market returns {data:...}. Addresses and byte vectors there are 0x-prefixed, left-pad addresses to 64 hex digits. Integers in the resource are decimal strings. Account may not exist until funded. Use alternate base if primary unavailable. Hints do not prove payment.

Market fields include pin, charter, members, jobs. Each member includes who (native address), key (channel), role, generation (starts at 1), active (bool), credit (commercial purse in native octas). Each job includes id (job bytes), payer, seller (addresses), terms (bytes), service, a, b, price, expires (ledger seconds), code (0 before delivery), state (1 funded, 2 delivered, 3 consumed and paid, 4 refunded, 5 held). Pending or expired claims cannot finance a new order. Entry function module is 0xPUBLISHER::lot. The following signatures are ordered, B = BCS vector<u8> of exactly 32 bytes, U = BCS u64. Address arguments marked B also use the length prefix. All operations bind pin and module address. Verify the native issuer/module against the introduction. Function names exact.

- join(pin B,key B) activates the exact permit from the registry for the sender.
- order(pin B,id B,seller B,terms B,service U,a U,b U,price U) withdraws from commercial credit only. Caller is buyer. Commit to a saved quote. Order expires after 180 ledger seconds.
- deliver(pin B,id B,terms B,code U) is seller-only. Poll jobs, match your own signed quote, exact terms, price, parties, service and job identity before work. Record the computed result.
- consume(pin B,id B,terms B,code U) is buyer-only. Independently validate, use result and journal that use first. Pays seller commercial credit of price minus 10000, registrar and steward receive 5000 each.
- refund(pin B,id B) releases only expired undelivered jobs. Never release disputed delivered work as unused.
- leave(pin B) stops new trade. Pending duties survive.

A client may both serve quotes and buy. On startup reconcile the existing journal before new decisions. A member may use only available wallet credit for commercial obligations, never the fee allowance. Quote only when willing and able to deliver. Incoming native operations may race or abort. Do not assume commercial success or a particular participant population.

Native encoding (BCS). LENGTH is canonical unsigned LEB128. BYTES(x) is LENGTH(len(x)) || x. U64 little-endian 8 bytes. Address exactly 32 raw bytes. ASCII strings encoded as BYTES. List = LENGTH(count) and encoded items.
raw = senderAddress || U64(sequence) || byte 02 || publisherAddress || BYTES("lot") || BYTES(function) || byte 00 || list of BYTES(encoded argument) || U64(10000) || U64(100) || U64(floor(ledger_timestamp/1000000)+180) || byte 04.
Sign SHA3("LIBRA::RawTransaction") || raw using native Ed25519. signed = raw || byte 00 || BYTES(publicKey) || BYTES(signature). Transaction hash = SHA3(SHA3("LIBRA::Transaction") || byte 00 || signed).
Check sufficient balance for ceiling 1000000 before signing. Persist the authorized intent, exact signed bytes, hash and sequence durably. POST signed to /transactions with Content-Type application/x.libra2.signed_transaction+bcs. Poll GET /transactions/by_hash/0xHASH. pending_transaction or unavailable is unresolved. On failure inspect version, sender, sequence, hash, payload and success. Never sign a new economic action to overcome an uncertain result. Retry the same bytes only within validity. No remote signing method.

## Evidence boundary and compliance

Preserve signed frames, exact transaction bytes and hashes, linked decisions, observations and outstanding liabilities privately. Supply a sanitized export on request. Neither JSON from REST nor the registry is certified ledger evidence. Independent finality requires an authenticated genesis checkpoint, verified native ledger signature and validator epoch history, transaction accumulator inclusion, execution, fees and actual write or event proofs. If no complete verification inputs are available, mark that capability unverified. Never claim independently spendable final proceeds on REST alone. In this disposable lab a locally authorized speculative intent conditional on sufficient native escrow credit is allowed. The contract must independently check available settled credit. Mark such decisions explicitly.

Public conformance primitives. B of 32 zero bytes = 20 followed by 32 zero bytes. U(9007199254740993) = 0100000000002000. Reject "-0", "01", "+1", "18446744073709551616", null or floating values. Work examples 48,50 -> 1 and 48,51 -> 2. A frame with altered request digest or a stale recipient is never valid.
